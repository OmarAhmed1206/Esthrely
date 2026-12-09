"""ai/client.py — provider layer: Gemini (live) and a deterministic mock.

Public surface (used by service.py and by Backend):
    AIServiceError        sanitised error for provider/timeout/schema failures
    is_mock_mode()        True when AI_MOCK_MODE is truthy (read at call time)
    generate_structured() the single entry point service.py uses for the model

Design rules (contract A.3 / A.4)
---------------------------------
* ``python-dotenv`` loads the ROOT ``.env`` (never overrides variables that
  are already set in the shell). This module does NOT import backend.config.
* The Gemini SDK is imported and the client is created LAZILY on the first
  live call, so mock mode and ``pytest ai/tests`` need neither the SDK nor
  GEMINI_API_KEY.
* Structured output = JSON mode + the schema text in the prompt +
  ``model_validate_json``. Pydantic classes are NOT passed as
  ``response_schema`` (``extra="forbid"`` produces ``additionalProperties``,
  which the Gemini response-schema subset has rejected).
* One schema-repair retry. Transport errors are NEVER retried; 401/403/429
  map to ``AIServiceError("invalid_credentials" / "rate_limited")``.
* Logs contain only provider, model, task, duration and error class — never
  API keys, prompts, user messages or memory contents.

BACKEND-HOOK: Backend should ``from ai.client import is_mock_mode`` for
``GET /health`` (``{"status":"ok","ai_mode":"mock"|"live"}``) and for the
``ai_mode`` field of every persisted result (contract P1.6 / P1.7).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from typing import Any

from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

from ai.schemas import (
    EXPLICIT_REMEMBER_RE,
    canonical_brand,
    detect_language,
    merge_memories,
    normalise_digits,
    parse_money,
    usable_memory,
)

load_dotenv()  # reads <repo root>/.env if present; never overrides the shell

logger = logging.getLogger("shopwise.ai")

DEFAULT_MODEL = "gemini-3.5-flash-lite"  # flagged in P1.5 (A2); change ONLY GEMINI_MODEL if rejected
DEFAULT_TIMEOUT_SECONDS = 20.0


class AIServiceError(RuntimeError):
    """Sanitised error. The message is a short machine code such as
    ``missing_api_key``, ``timeout``, ``rate_limited`` or
    ``invalid_model_output`` — never provider text. Backend must NOT show it
    to users (contract P1.10 failure policy)."""


def is_mock_mode() -> bool:
    """Read at call time so tests can flip it with ``monkeypatch.setenv``."""
    return os.environ.get("AI_MOCK_MODE", "false").strip().lower() in {"1", "true", "yes", "on"}


def allow_any_category() -> bool:
    """True when multi-category shopping is enabled via ALLOW_ANY_CATEGORY or a live CATALOG_PROVIDER."""
    if os.environ.get("ALLOW_ANY_CATEGORY", "false").strip().lower() in {"1", "true", "yes", "on"}:
        return True
    return os.environ.get("CATALOG_PROVIDER", "seed").strip().lower() in {"web", "serpapi", "rapidapi"}


# ==========================================================================
# Live provider (Gemini)
# ==========================================================================
_client: Any = None


def _get_client() -> Any:
    """Create the Gemini client on first use. Raises ``AIServiceError`` if the
    key is missing or the SDK is not installed — before anything else."""
    global _client
    if _client is None:
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise AIServiceError("missing_api_key")
        try:
            from google import genai  # lazy: mock mode must not need the SDK
        except ImportError:
            raise AIServiceError("sdk_not_installed") from None
        _client = genai.Client(api_key=api_key)
    return _client


def _timeout_seconds() -> float:
    try:
        value = float(os.environ.get("GEMINI_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS)))
        return value if value > 0 else DEFAULT_TIMEOUT_SECONDS
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS


def _map_provider_error(exc: Exception) -> AIServiceError:
    """Convert any SDK/network exception into a sanitised ``AIServiceError``.
    Duck-typed on ``exc.code`` (``google.genai.errors.APIError.code``) so this
    works across SDK versions. The original message is dropped on purpose."""
    code = getattr(exc, "code", None)
    if code in (401, 403):
        return AIServiceError("invalid_credentials")
    if code == 429:
        return AIServiceError("rate_limited")
    if code == 400 and "api key" in str(exc).lower():
        return AIServiceError("invalid_credentials")  # Gemini answers 400 for a malformed key
    if isinstance(code, int) and code >= 500:
        return AIServiceError("provider_unavailable")
    return AIServiceError("provider_error")


async def _call_model(system: str, prompt: str, temperature: float) -> str:
    """One Gemini call in JSON mode. Returns the raw text of the reply."""
    client = _get_client()  # raises AIServiceError first if the key is missing
    try:
        from google.genai import types
    except ImportError:
        raise AIServiceError("sdk_not_installed") from None

    model = os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
    config = types.GenerateContentConfig(
        system_instruction=system,
        temperature=temperature,
        response_mime_type="application/json",
    )
    # Do NOT set thinking_config / thinking_budget / thinking_level: rely on the
    # model default to avoid SDK/model-specific incompatibilities (A.3).
    for attempt in (1, 2):
        try:
            response = await asyncio.wait_for(
                client.aio.models.generate_content(model=model, contents=prompt, config=config),
                timeout=_timeout_seconds(),
            )
            break
        except asyncio.TimeoutError:
            raise AIServiceError("timeout") from None
        except AIServiceError:
            raise
        except Exception as exc:  # noqa: BLE001 - every provider failure is sanitised
            code = getattr(exc, "code", None)
            if attempt == 1 and isinstance(code, int) and not isinstance(code, bool) and code >= 500:
                await asyncio.sleep(0.5)
                continue
            raise _map_provider_error(exc) from None

    text = getattr(response, "text", None)
    if not text:
        raise AIServiceError("empty_response")
    return text


_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL | re.IGNORECASE)


def _strip_code_fences(text: str) -> str:
    """JSON mode normally returns bare JSON; tolerate a ```json fence anyway."""
    match = _FENCE_RE.match(text)
    return match.group(1) if match else text


def _describe_validation_error(exc: ValidationError) -> str:
    """Short, content-free description used in the repair prompt and nowhere
    else (``include_input=False`` keeps user text out of it)."""
    parts: list[str] = []
    for err in exc.errors(include_url=False, include_context=False, include_input=False)[:5]:
        location = ".".join(str(p) for p in err.get("loc", ())) or "response"
        parts.append(f"{location}: {err.get('msg', 'invalid')}")
    return "; ".join(parts)[:500] or "invalid JSON"


def _log_call(provider: str, task: str, started: float, outcome: str) -> None:
    logger.info(
        "ai_call provider=%s model=%s task=%s duration_ms=%d outcome=%s",
        provider,
        "mock" if provider == "mock" else os.environ.get("GEMINI_MODEL", DEFAULT_MODEL),
        task,
        int((time.monotonic() - started) * 1000),
        outcome,
    )


async def generate_structured(
    task: str,
    system: str,
    payload: dict[str, Any],
    schema: type[BaseModel],
    temperature: float = 0.1,
) -> BaseModel:
    """Return a validated ``schema`` instance for ``payload``.

    * mock mode  -> ``_mock_generate`` (no Gemini client, no API key needed);
    * live mode  -> one call, validate, ONE schema-repair retry (the
      validation error is appended to the prompt), then ``AIServiceError``.
    """
    started = time.monotonic()

    if is_mock_mode():
        result = _mock_generate(task, payload, schema)
        _log_call("mock", task, started, "ok")
        return result

    schema_json = json.dumps(schema.model_json_schema(), ensure_ascii=False)
    prompt = (
        "Return only JSON matching this schema:\n"
        + schema_json
        + "\n\nInput:\n"
        + json.dumps(payload, ensure_ascii=False, default=str)
    )

    problem = ""
    try:
        for attempt in (1, 2):
            attempt_prompt = prompt
            if attempt == 2:
                attempt_prompt += (
                    "\n\nYour previous reply was rejected by validation: "
                    + problem
                    + "\nReturn corrected JSON only, matching the schema exactly."
                )
            text = await _call_model(system, attempt_prompt, temperature)
            try:
                result = schema.model_validate_json(_strip_code_fences(text))
            except ValidationError as exc:
                problem = _describe_validation_error(exc)
                continue
            _log_call("gemini", task, started, "ok" if attempt == 1 else "ok_after_repair")
            return result
    except AIServiceError as exc:
        _log_call("gemini", task, started, f"error:{exc}")
        raise

    _log_call("gemini", task, started, "error:invalid_model_output")
    raise AIServiceError("invalid_model_output")


# ==========================================================================
# Deterministic mock provider (AI_MOCK_MODE=true)
# ==========================================================================
# Regular expressions only — never random, never a network call. It answers
# the demo scenario (P1.13) and the unit-test messages. Mock output must never
# be presented as a live model result: Backend reports "ai_mode":"mock".

_SHOE_RE = re.compile(
    r"running\s+shoes?|\bshoes?\b|\bsneakers?\b|\btrainers?\b|\bchaussures?\b|\blaufschuhe?\b|\bschuhe?\b"
    r"|جزمة|جزم|حذاء|أحذية|احذية|كوتشي|كوتشى|شوز|ランニングシューズ|靴",
    re.IGNORECASE,
)
_COLOUR_RES = {
    "black": re.compile(r"(?<![a-z])(?:black|sooda|eswed|aswad|aswed)(?![a-z])|أسود|اسود|سودا|سوداء", re.IGNORECASE),
    "white": re.compile(r"(?<![a-z])(?:white|abyad|abiad|bayda|beda)(?![a-z])|أبيض|ابيض|بيضا|بيضاء", re.IGNORECASE),
}
_SIZE_RE = re.compile(
    r"(?:\bsize|مقاس\w*|\bmaqas\w*|\bma2as\w*)\s*(?:is\s*|=\s*|:\s*)?(?:(eu|us|uk)\s*)?([0-9]{1,3})(?![0-9])(?:\s*(eu|us|uk)\b)?",
    re.IGNORECASE,
)
_BUDGET_RES = (
    re.compile(
        r"(?:\b(?:under|below|less\s+than|max(?:imum)?(?:\s+of)?|up\s+to|within|budget\s+(?:of|is|to|as|=|by)?|to|by|for|add|increase|top\s+up)|أقل\s+من|اقل\s+من|تحت|لحد|حتى|ميزانية)"
        r"(?:\s+(?:on\s*top(?:\s+of(?:\s+my)?(?:\s+amount(?:\s+displayed)?)?)?|my\s+budget))?"
        r"[\s,]*(?:egp|le|l\.e\.?|egyptian\s+pounds?|pounds?|جنيه)?\s*([0-9][0-9,]*(?:\.[0-9]+)?(?:\s*(?:k|m|thousands?|millions?|ألف|الف|الاف|آلاف|مليون)(?![a-zA-Z\u0621-\u064A]))?)",
        re.IGNORECASE,
    ),
    re.compile(
        r"([0-9][0-9,]*(?:\.[0-9]+)?(?:\s*(?:k|m|thousands?|millions?|ألف|الف|الاف|آلاف|مليون)(?![a-zA-Z\u0621-\u064A]))?)"
        r"\s*(?:egp|l\.e\.?|le\b|egyptian\s+pounds?|pounds?|جنيه|(?:to|for|into)\s+(?:my\s+)?(?:budget|ميزانية))",
        re.IGNORECASE,
    ),
)
_BRAND_RE = re.compile(r"\b(adidas|puma|new\s+balance|nike)\b", re.IGNORECASE)
_NEG_BEFORE_RE = re.compile(r"(?:\b(?:no|not|without|except|exclude|avoid)|مش\s+عايز|بدون)\s+$", re.IGNORECASE)
_PREFER_RE = re.compile(
    r"prefer\w*|favou?rite|first\s+choice|ideally|if\s+possible|if\s+the\s+price\s+allows|أفضل|افضل|يفضل|أحب|احب",
    re.IGNORECASE,
)
_ONLY_RE = re.compile(r"\bonly\b|\bmust\b|فقط|بس|لازم", re.IGNORECASE)
_CLAUSE_SPLIT_RE = re.compile(r"[.,;!?،؛\n]")


def _clause(text: str, start: int, end: int) -> str:
    """The comma/period-delimited clause that contains text[start:end]."""
    left, right = 0, len(text)
    for match in _CLAUSE_SPLIT_RE.finditer(text):
        if match.end() <= start:
            left = match.end()
        elif match.start() >= end:
            right = match.start()
            break
    return text[left:right]


def _kind(text: str, match: re.Match[str], default: str = "required") -> str:
    """'required' / 'preferred' from the wording around an attribute mention."""
    clause = _clause(text, match.start(), match.end())
    if _ONLY_RE.search(clause):
        return "required"
    if _PREFER_RE.search(clause):
        return "preferred"
    return default


_GREETING_RE = re.compile(
    r"^\s*(?:hi|hello|hey|help|what\s+can\s+you\s+do|good\s+(?:morning|evening)|أهلا|اهلا|سلام|السلام\s+عليكم|ازيك|عامل\s+ايه|مساء\s+الخير|صباح\s+الخير)\b[?.!، ]*$",
    re.IGNORECASE,
)
_ADD_BUDGET_RE = re.compile(
    r"\b(?:add|on\s*top|increase|top\s+up|plus)\b|أضف|اضف|زود|زيادة",
    re.IGNORECASE,
)
_BUDGET_SETUP_RE = re.compile(
    r"\b(?:budget|ميزانية)\b",
    re.IGNORECASE,
)
_IGNORE_BUDGET_RE = re.compile(
    r"\b(?:without\s+(?:the\s+|a\s+)?budget|no\s+budget|ignore\s+(?:the\s+)?budget|any\s+price|all\s+prices|unbounded)\b|من\s+غير\s+ميزانية|بدون\s+ميزانية|بكل\s+ال[أا]سعار|اي\s+سعر|أي\s+سعر|مش\s+مهم\s+السعر",
    re.IGNORECASE,
)
_PRICE_RANGE_RE = re.compile(
    r"(?:\bbetween\b|\bfrom\b|من)\s*(?:egp|le|l\.e\.?|جنيه)?\s*([0-9][0-9,]*(?:\.[0-9]+)?(?:\s*(?:k|m|thousands?|millions?|ألف|الف|الاف|آلاف|مليون))?)\s*(?:\band\b|\bto\b|لـ?|إلى|الى|-)\s*(?:egp|le|l\.e\.?|جنيه)?\s*([0-9][0-9,]*(?:\.[0-9]+)?(?:\s*(?:k|m|thousands?|millions?|ألف|الف|الاف|آلاف|مليون))?)",
    re.IGNORECASE,
)


def _mock_parse(payload: dict[str, Any]) -> dict[str, Any]:
    message = normalise_digits(str(payload.get("message", "")))
    remember = bool(EXPLICIT_REMEMBER_RE.search(message))
    shoe = bool(_SHOE_RE.search(message))
    dynamic = allow_any_category()

    required: dict[str, str] = {}
    preferred: dict[str, str] = {}
    excluded: dict[str, list[str]] = {}
    budget: str | None = None

    if not remember:  # remember intents carry no attributes (memory is extracted separately)
        buckets = {"required": required, "preferred": preferred}

        for colour, regex in _COLOUR_RES.items():  # a colour word => required colour
            found = regex.search(message)
            if found:
                buckets[_kind(message, found)]["color"] = colour
                break

        found = _SIZE_RE.search(message)  # "size <digits>" => required size; no system is inferred
        if found:
            target = buckets[_kind(message, found)]
            target["size"] = found.group(2)
            system = found.group(1) or found.group(3)
            if system:
                target["size_system"] = system.lower()

        for found in _BRAND_RE.finditer(message):
            brand = canonical_brand(found.group(1))
            if _NEG_BEFORE_RE.search(message[: found.start()]):
                excluded.setdefault("brand", []).append(brand)
            elif "brand" not in required and "brand" not in preferred:
                buckets[_kind(message, found)]["brand"] = brand

        for regex in _BUDGET_RES:
            found = regex.search(message)
            amount = parse_money(found.group(1)) if found else None
            if amount is not None:
                budget = f"{amount:.2f}"
                break

    category: str | None = "footwear" if shoe else None
    product_type: str | None = "running_shoe" if shoe else None
    search_text: str | None = "running shoes" if shoe else None
    clarification: str | None = None

    if not remember and not shoe and dynamic:
        if _GREETING_RE.match(message):
            prof_lang = str((payload.get("profile") or {}).get("preferred_language", "en"))
            if prof_lang == "ar" or any("\u0600" <= ch <= "\u06FF" for ch in message):
                clarification = "أهلاً بيك في اشتريلي! قولي اسمك إيه وتحب نتكلم بأي لغة؟ ولو حابب تحط ميزانية قولي، ولو مش حابب هجبلك كل الأسعار عادي."
            else:
                clarification = "Welcome to Eshtrely! What's your name, and which language do you prefer? You can also set a budget if you'd like, or just ask for any product across all prices."
        elif budget and _BUDGET_SETUP_RE.search(message) and not any(
            kw in message.lower()
            for kw in ("buy", "find", "search", "shop", "want", "need", "get me", "show me", "looking for")
        ):
            category = "budget"
            product_type = "budget_setup"
            search_text = "budget setup"
        else:
            category = "general"
            product_type = "general_product"
            search_text = message.strip()

    return {
        "intent_type": "remember" if remember else "shopping",
        "language": detect_language(message),
        "summary": "",  # service.py builds the deterministic summary
        "category": category,
        "product_type": product_type,
        "search_text": search_text,
        "required_attributes": required,
        "preferred_attributes": preferred,
        "excluded_attributes": excluded,
        "explicit_budget": budget,
        "budget_action": "add" if (budget and _ADD_BUDGET_RE.search(message)) else "set",
        "remember_request": remember,
        "applied_memory_ids": [],
        "clarification_question": clarification,
    }


# --- memory extraction -------------------------------------------------------
_MEM_SIZE_RES = (
    # (system, value): "my shoe size is EU 43"
    (re.compile(r"(?:\bmy\s+)?(?:\bshoe\s+)?\bsize\s*(?:is|=|:)?\s*(eu|us|uk)\s*([0-9]{1,3})(?![0-9])", re.IGNORECASE), ("system", "value")),
    # (value, system): "size 43 EU"
    (re.compile(r"(?:\bmy\s+)?(?:\bshoe\s+)?\bsize\s*(?:is|=|:)?\s*([0-9]{1,3})\s*(eu|us|uk)\b", re.IGNORECASE), ("value", "system")),
)
_MEM_COLOUR_ONLY_RE = re.compile(
    r"(?:\bi\s+)?\bonly\s+(?:want\s+|wear\s+|buy\s+|like\s+|need\s+)?(?:the\s+)?(black|white)\b(?:\s+(?:shoes?|ones?|colou?r))?",
    re.IGNORECASE,
)
_MEM_COLOUR_PREFER_RE = re.compile(
    r"(?:\bi\s+)?\bprefer\w*\s+(?:to\s+(?:wear|buy)\s+)?(?:the\s+)?(?:\w+\s+){0,2}?(black|white)\b(?:\s+(?:shoes?|ones?|colou?r))?",
    re.IGNORECASE,
)
_BRANDS = r"(adidas|puma|new\s+balance)"
_MEM_BRAND_ONLY_RE = re.compile(r"(?:\bi\s+)?\bonly\s+(?:want\s+|wear\s+|buy\s+)?" + _BRANDS + r"\b", re.IGNORECASE)
_MEM_BRAND_FIRST_RE = re.compile(
    r"\b" + _BRANDS + r"\b[^.,;!?\n]*?\b(?:first\s+choice|prefer\w*|favou?rite)\b[^.,;!?\n]*",
    re.IGNORECASE,
)
_MEM_BRAND_PREFER_RE = re.compile(r"(?:\bi\s+)?\bprefer\w*\s+(?:the\s+)?(?:brand\s+)?" + _BRANDS + r"\b", re.IGNORECASE)

_REASON_SIZE = "Keeps future footwear results in the correct size"
_REASON_COLOUR = "Keeps future footwear results in the colour you asked for"
_REASON_BRAND = "Prioritises the brand you prefer when the price allows"


def _mock_extract(payload: dict[str, Any]) -> dict[str, Any]:
    message = str(payload.get("message", ""))
    candidates: list[dict[str, Any]] = []

    for regex, order in _MEM_SIZE_RES:  # size => required; the system must be stated by the user
        found = regex.search(message)
        if found:
            parts = dict(zip(order, found.groups()))
            candidates.append(
                {
                    "memory_key": "footwear.size",
                    "category": "footwear",
                    "value": {"value": parts["value"], "system": parts["system"].upper()},
                    "constraint_type": "required",
                    "evidence_text": found.group(0).strip(),
                    "reason": _REASON_SIZE,
                }
            )
            break

    found, constraint = _MEM_COLOUR_ONLY_RE.search(message), "required"  # only ... <colour> => required
    if not found:
        found, constraint = _MEM_COLOUR_PREFER_RE.search(message), "preferred"  # prefer ... <colour> => preferred
    if found:
        candidates.append(
            {
                "memory_key": "footwear.color",
                "category": "footwear",
                "value": {"value": found.group(1).lower()},
                "constraint_type": constraint,
                "evidence_text": found.group(0).strip(),
                "reason": _REASON_COLOUR,
            }
        )

    found, constraint = _MEM_BRAND_ONLY_RE.search(message), "required"  # only <brand> => required
    if not found:
        found, constraint = _MEM_BRAND_FIRST_RE.search(message), "preferred"  # <brand> ... first choice|prefer|favourite
    if not found:
        found, constraint = _MEM_BRAND_PREFER_RE.search(message), "preferred"
    if found:
        candidates.append(
            {
                "memory_key": "footwear.preferred_brand",
                "category": "footwear",
                "value": {"value": canonical_brand(found.group(1))},
                "constraint_type": constraint,
                "evidence_text": found.group(0).strip(),
                "reason": _REASON_BRAND,
            }
        )
    return {"candidates": candidates}


# --- apply / rank / replan / explain -------------------------------------------
def _mock_apply(payload: dict[str, Any]) -> dict[str, Any]:
    memories = [m for m in (usable_memory(x) for x in payload.get("approved_memories") or []) if m]
    merged, _applied = merge_memories(payload.get("intent") or {}, memories)
    return merged


def _same(left: Any, right: Any) -> bool:
    return left is not None and right is not None and str(left).strip().casefold() == str(right).strip().casefold()


def _offer_value(offer: dict[str, Any], key: str) -> Any:
    return offer.get("brand") if key == "brand" else (offer.get("variant") or {}).get(key)


def _mock_rank(payload: dict[str, Any]) -> dict[str, Any]:
    intent = payload.get("intent") or {}
    required = intent.get("required_attributes") or {}
    preferred = intent.get("preferred_attributes") or {}
    base = "exact size and colour" if {"size", "color"} <= set(required) else "matches your required attributes"

    rankings = []
    for offer in payload.get("offers") or []:
        matched: list[str] = []
        unmatched: list[str] = []
        for key, wanted in {**required, **preferred}.items():
            (matched if _same(_offer_value(offer, key), wanted) else unmatched).append(f"{key}: {wanted}")
        required_ok = all(_same(_offer_value(offer, k), v) for k, v in required.items())
        brand_match = "brand" in preferred and _same(offer.get("brand"), preferred["brand"])

        if not required_ok:
            score, reason = 0.3, "Does not match every required attribute"
        elif brand_match:
            score, reason = 0.9, f"Preferred brand, {base}"  # mock rule: 0.9 for a preferred-brand match
        else:
            score = 0.6  # mock rule: else 0.6
            reason = f"{base.capitalize()}; brand relaxed" if offer.get("search_pass") == 2 else base.capitalize()
        rankings.append(
            {
                "offer_id": str(offer.get("offer_id")),
                "relevance_score": score,
                "reason": reason,
                "matched_preferences": matched,
                "unmatched_preferences": unmatched,
            }
        )
    rankings.sort(key=lambda item: -item["relevance_score"])
    return {"rankings": rankings}


def _mock_replan(payload: dict[str, Any]) -> dict[str, Any]:
    intent = payload.get("intent") or {}
    relaxable = [str(k) for k in payload.get("relaxable") or []]
    preserved = dict(intent.get("required_attributes") or {})
    if not relaxable:
        return {
            "should_replan": False,
            "soft_preferences_to_relax": [],
            "search_adjustment": "",
            "reason": "No soft preference can be relaxed.",
            "preserved_hard_constraints": preserved,
        }
    key = relaxable[0]  # mock rule: relax the first key of relaxable_preferences
    if key == "brand":
        adjustment = "Search all brands while keeping the required attributes unchanged."
        reason = "Preferred-brand offers exceed the budget after delivery."
    else:
        adjustment = f"Search without the preferred {key} while keeping the required attributes unchanged."
        reason = f"The preferred {key} does not fit the budget after delivery."
    return {
        "should_replan": True,
        "soft_preferences_to_relax": [key],
        "search_adjustment": adjustment,
        "reason": reason,
        "preserved_hard_constraints": preserved,
    }


def _truthy(value: Any) -> bool:
    return str(value).strip().lower() in {"true", "1", "yes"}


def _mock_explain(payload: dict[str, Any]) -> dict[str, Any]:
    """Fixed English template filled ONLY from the supplied facts (no new
    numbers). Always English, even for language 'ar' — mock mode only."""
    facts = payload.get("facts") or {}
    offer = facts.get("selected_offer")
    totals = facts.get("verified_totals") or {}
    required = facts.get("required_attributes") or {}
    labels = [str(x) for x in facts.get("applied_memory_labels") or []]
    relaxed = [str(r) for entry in facts.get("replan_log") or [] for r in (entry.get("relaxed_preferences") or [])]

    descriptor: list[str] = []
    if required.get("color"):
        descriptor.append(str(required["color"]))
    if required.get("size"):
        system = required.get("size_system")
        descriptor.append(f"{str(system).upper()} {required['size']}" if system else f"size {required['size']}")
    described = " ".join(descriptor)

    if offer is None:
        summary = "No valid offer was found for your request."
        reason = "No offer matched every required attribute and stock check."
    elif _truthy(totals.get("is_feasible")):
        if len(relaxed) == 1 and ":" in relaxed[0]:
            key, value = (part.strip() for part in relaxed[0].split(":", 1))
            summary = f"{value} was over budget after delivery, so I relaxed only the {key} preference."
        elif relaxed:
            keys = " and ".join(r.split(":", 1)[0].strip() for r in relaxed)
            summary = f"Some preferred options were over budget after delivery, so I relaxed only the {keys} preferences."
        else:
            summary = f"I found {offer.get('product_name')} at {offer.get('store_name')}, which fits your budget."
        reason = f"Cheapest valid {described} option within your budget." if described else "Cheapest valid option within your budget."
    else:
        shortfall = totals.get("shortfall")
        by = f" by EGP {shortfall}" if shortfall else ""
        summary = f"The cheapest valid option, {offer.get('product_name')} at {offer.get('store_name')}, is over your budget{by}."
        reason = f"Cheapest valid {described} option, but it is over your budget." if described else "Cheapest valid option, but it is over your budget."

    return {
        "summary": summary,
        "selected_offer_reason": reason,
        "memory_used": labels,
        "relaxed_preferences": relaxed,
        "uncertainty": None,
    }


_MOCK_HANDLERS = {
    "parse": _mock_parse,
    "extract_memory": _mock_extract,
    "apply_memory": _mock_apply,
    "rank": _mock_rank,
    "replan": _mock_replan,
    "explain": _mock_explain,
}


def _mock_generate(task: str, payload: dict[str, Any], schema: type[BaseModel]) -> BaseModel:
    """Deterministic stand-in for the model. Output is validated against the
    SAME schema the live path uses, so a mock bug cannot hide a schema bug."""
    handler = _MOCK_HANDLERS.get(task)
    if handler is None:
        raise AIServiceError("unknown_mock_task")
    try:
        return schema.model_validate(handler(payload))
    except ValidationError:
        raise AIServiceError("invalid_mock_output") from None
