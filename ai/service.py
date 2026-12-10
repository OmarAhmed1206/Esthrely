"""ai/service.py — the six public AI functions (contract P1.10) + looks_sensitive().

Golden rule: the model UNDERSTANDS, RANKS and EXPLAINS; Python DECIDES.
Every model answer is validated and then passed through a deterministic guard
before it is returned. No function here outputs a price, fee, stock status,
URL, total or order status as fact, and none touches a database or imports
``backend`` / ``database`` (shared rule P1.4).

All six functions are ``async`` and raise ``AIServiceError`` (re-exported from
``ai.client``) on provider, timeout or validation failure. The error text is
a short code and must never be shown to the user.

======================  BACKEND INTEGRATION INDEX  ======================
Search this file for ``BACKEND-HOOK`` to find every place that must be wired
into ``backend/agent.py`` (LangGraph). Summary:

  node                        calls                          on AIServiceError
  --------------------------  -----------------------------  ------------------
  parse_intent                parse_request                  request -> failed
  extract_memory_proposals    extract_memories               request -> failed
  apply_memory_defaults       apply_memories                 (never raises)
  rank_offers                 rank_offers (once per pass)    continue unranked
  decide_replan               propose_replan                 "no safe replan"
  explain_result              explain_result                 template explanation
  GET /health + result        ai.client.is_mock_mode()       -
=========================================================================
"""

from __future__ import annotations

import datetime as _dt
import json
import logging
import re
import uuid
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from pydantic import BaseModel, ValidationError

from ai import client as _client  # attribute access on purpose: tests patch ai.client.generate_structured
from ai import prompts
from ai.client import AIServiceError, allow_any_category, is_mock_mode  # noqa: F401  (AIServiceError is re-exported, contract P1.10)
from ai.schemas import (
    ATTRIBUTE_KEYS,
    CLARIFICATION_UNSUPPORTED,
    EXPLICIT_REMEMBER_RE,
    MAX_REPLAN_ATTEMPTS,
    MEMORY_ALLOWLIST_DESCRIPTION,
    SHOP_ASK_RE,
    SUPPORTED_CATEGORIES,
    SUPPORTED_PRODUCT_TYPES,
    MemoryCandidate,
    MemoryExtractionResponse,
    RankedOffer,
    RankingResponse,
    ReplanDecision,
    ShoppingExplanation,
    ShoppingIntent,
    build_summary,
    canonical_brand,
    detect_language,
    memory_label,
    merge_memories,
    normalise_digits,
    normalise_text,
    numbers_in,
    parse_money,
    usable_memory,
)

logger = logging.getLogger("shopwise.ai")

__all__ = [
    "AIServiceError",
    "apply_memories",
    "explain_result",
    "extract_memories",
    "looks_sensitive",
    "parse_request",
    "propose_replan",
    "rank_offers",
]

MAX_MESSAGE_CHARS = 2000  # contract: message is 1-2000 characters
MAX_RECENT_MESSAGES = 10  # short-term context = latest 10 messages (P1.3)


# ==========================================================================
# Small shared helpers
# ==========================================================================
def _jsonable(value: Any) -> Any:
    """Make Backend values (Decimal, UUID, datetime, Pydantic) JSON-safe."""
    if isinstance(value, BaseModel):
        return _jsonable(value.model_dump())
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (Decimal, uuid.UUID)):
        return str(value)
    if isinstance(value, (_dt.datetime, _dt.date)):
        return value.isoformat()
    return value


def _ci(value: Any) -> str:
    return str(value).strip().casefold()


def _clip(text: Any, limit: int) -> str:
    return " ".join(str(text or "").split())[:limit]


async def _generate(task: str, system: str, payload: dict[str, Any], schema: type[BaseModel], temperature: float = 0.1) -> Any:
    return await _client.generate_structured(task, system, _jsonable(payload), schema, temperature)


def _intent_for_model(intent: ShoppingIntent) -> dict[str, Any]:
    """Compact intent view sent to the model (never includes memory IDs)."""
    return {
        "intent_type": intent.intent_type,
        "language": intent.language,
        "summary": intent.summary,
        "product_type": intent.product_type,
        "required_attributes": dict(intent.required_attributes),
        "preferred_attributes": dict(intent.preferred_attributes),
        "excluded_attributes": {k: list(v) for k, v in intent.excluded_attributes.items()},
    }


# ==========================================================================
# looks_sensitive()  — defence in depth only; the allowlist is the real control
# ==========================================================================
_CARD_RE = re.compile(r"(?<![0-9])(?:[0-9][ \-]?){12,18}[0-9](?![0-9])")  # 13-19 digits, spaces/dashes allowed
_SENSITIVE_WORDS_RE = re.compile(
    r"\b(?:cvv|cvc|passwords?|passcodes?|pin\s+code|api[\s_\-]?keys?|secrets?|tokens?|iban|ssn|social\s+security|card\s+number)\b",
    re.IGNORECASE,
)
_SENSITIVE_ARABIC = ("كلمة المرور", "الرقم السري", "رقم البطاقة", "كلمة السر", "باسورد")


def looks_sensitive(text: str) -> bool:
    """True for card-like digit runs (13-19 digits) or secret-ish wording.
    A shoe size such as ``43`` never triggers it.

    BACKEND-HOOK: Backend re-checks proposals with this function before
    ``create_memory_proposals`` (contract P1.10: "Backend checks again").
    """
    if not text:
        return False
    cleaned = normalise_digits(str(text))
    if _CARD_RE.search(cleaned) or _SENSITIVE_WORDS_RE.search(cleaned):
        return True
    return any(phrase in cleaned for phrase in _SENSITIVE_ARABIC)


# ==========================================================================
# 1) parse_request
# ==========================================================================
def _clean_message(message: Any) -> str:
    return " ".join(str(message or "").split())[:MAX_MESSAGE_CHARS]


def _compact_recent(recent_messages: list[dict] | None) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for item in (recent_messages or [])[-MAX_RECENT_MESSAGES:]:
        if isinstance(item, dict):
            out.append({"role": str(item.get("role", "user")), "content": _clip(item.get("content", ""), 500)})
    return out


def _compact_budget(budget: dict | None) -> dict[str, str] | None:
    if not isinstance(budget, dict):
        return None
    keys = ("budget_type", "remaining_amount", "currency")
    return {k: str(budget[k]) for k in keys if budget.get(k) is not None} or None


def _clean_value(key: str, value: Any) -> str:
    text = " ".join(str(value).split())
    return canonical_brand(text) if key == "brand" else text.lower()


def _clean_attr_map(raw: dict[str, Any] | None, *, allow_extra_keys: bool = False) -> dict[str, str]:
    """Keep ATTRIBUTE_KEYS (or any clean key in dynamic mode); lower-case values except ``brand``."""
    out: dict[str, str] = {}
    for key, value in (raw or {}).items():
        clean_key = str(key).strip().lower()
        if not clean_key:
            continue
        if not allow_extra_keys and clean_key not in ATTRIBUTE_KEYS:
            continue
        clean = _clean_value(clean_key, value)
        if clean:
            out[clean_key] = clean
    return out


def _clean_excluded(raw: dict[str, Any] | None, *, allow_extra_keys: bool = False) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for key, values in (raw or {}).items():
        clean_key = str(key).strip().lower()
        if not clean_key:
            continue
        if not allow_extra_keys and clean_key not in ATTRIBUTE_KEYS:
            continue
        cleaned: list[str] = []
        for value in values if isinstance(values, (list, tuple)) else [values]:
            item = _clean_value(clean_key, value)
            if item and item.casefold() not in {x.casefold() for x in cleaned}:
                cleaned.append(item)
        if cleaned:
            out[clean_key] = cleaned
    return out


def _normalise_product_type(value: Any) -> str | None:
    if not value:
        return None
    text = re.sub(r"[\s\-]+", "_", str(value).strip().lower())
    return "running_shoe" if text in {"running_shoe", "running_shoes", "runningshoe", "runningshoes"} else text


def _grounded_budget(raw: Any, message: str) -> str | None:
    """``explicit_budget`` must be a positive amount (2 places) AND the number
    must literally appear in the CURRENT message. This stops the model from
    copying the remaining DB budget into an 'explicit' budget."""
    amount = parse_money(raw)
    stated = {n.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) for n in numbers_in(message)}
    if amount is None or amount not in stated:
        return None
    return f"{amount:.2f}"


def _final_language(message: str, model_language: str) -> str:
    detected = detect_language(message)
    if detected == "en" and model_language in {"fr", "de", "ja"}:
        return model_language
    return detected


_ADD_BUDGET_WORD_RE = re.compile(
    r"\b(?:add|on\s*top|increase|top\s+up|plus)\b|أضف|اضف|زود|زيادة",
    re.IGNORECASE,
)
_IGNORE_BUDGET_WORD_RE = re.compile(
    r"\b(?:without\s+(?:the\s+|a\s+)?budget|no\s+budget|ignore\s+(?:the\s+)?budget|any\s+price|all\s+prices|unbounded)\b|من\s+غير\s+ميزانية|بدون\s+ميزانية|بكل\s+ال[أا]سعار|اي\s+سعر|أي\s+سعر|مش\s+مهم\s+السعر",
    re.IGNORECASE,
)
_PRICE_RANGE_WORD_RE = re.compile(
    r"(?:\bbetween\b|\bfrom\b|من)\s*(?:egp|le|l\.e\.?|جنيه)?\s*([0-9][0-9,]*(?:\.[0-9]+)?(?:\s*(?:k|m|thousands?|millions?|ألف|الف|الاف|آلاف|مليون))?)\s*(?:\band\b|\bto\b|لـ?|إلى|الى|-)\s*(?:egp|le|l\.e\.?|جنيه)?\s*([0-9][0-9,]*(?:\.[0-9]+)?(?:\s*(?:k|m|thousands?|millions?|ألف|الف|الاف|آلاف|مليون))?)",
    re.IGNORECASE,
)
_PIN_RE = re.compile(
    r"(?:\bpin\b|البين|الرقم\s+السري|باسورد\s+العنوان)\s*(?:is|=|:|هو)?\s*([A-Za-z0-9]{4,20})",
    re.IGNORECASE,
)
_NON_NAME_WORDS = frozenset(
    {
        "looking",
        "shopping",
        "buying",
        "searching",
        "trying",
        "wanting",
        "needing",
        "asking",
        "here",
        "ready",
        "عايز",
        "عايزك",
        "عاوز",
        "عاوزك",
        "محتاج",
        "محتاجك",
        "بدور",
        "بشتري",
        "هشتري",
        "هاشتري",
        "بسأل",
        "عايزة",
        "عاوزة",
        "محتاجة",
    }
)


_NAME_RE = re.compile(
    r"(?:\b(?:my\s+name\s+is|i\s+am|i'm)\s+([A-Za-z]{2,25})|(?:اسمي|أنا|انا)\s+([\u0621-\u064A]{2,25}))",
    re.IGNORECASE,
)


def _merge_settings_action(raw_sa: Any, message: str) -> dict[str, Any] | None:
    sa = dict(raw_sa) if isinstance(raw_sa, dict) else {}
    low = message.lower()

    # Theme
    if any(k in low for k in ("dark mode", "dark theme", "الوضع الليلي", "الوضع الداكن", "خليه غامق", "دارك")):
        sa.setdefault("theme", "dark")
    elif any(k in low for k in ("light mode", "light theme", "الوضع النهاري", "الوضع الفاتح", "خليه فاتح", "لايت")):
        sa.setdefault("theme", "light")

    # Cursor glow
    if any(k in low for k in ("disable cursor", "turn off cursor", "hide cursor", "no cursor", "اقفل الماوس", "اقفل إضاءة الماوس", "الغي الماوس", "وقف المؤشر")):
        sa.setdefault("cursor_glow_enabled", False)
    elif any(k in low for k in ("enable cursor", "turn on cursor", "show cursor", "شغل الماوس", "شغل إضاءة الماوس", "افتح المؤشر")):
        sa.setdefault("cursor_glow_enabled", True)

    # Text size
    if any(k in low for k in ("larger text", "large text", "bigger text", "increase text", "كبر الخط", "خط كبير")):
        sa.setdefault("text_size", "large")
    elif any(k in low for k in ("normal text", "smaller text", "default text", "صغر الخط", "خط عادي")):
        sa.setdefault("text_size", "normal")

    # Language switch
    if any(k in low for k in ("switch to arabic", "change language to arabic", "speak arabic", "talk in arabic", "egyptian arabic", "بالعربي", "بالمصري", "خلي اللغة عربي", "خلي اللغة مصري", "غير اللغة للعربي")):
        sa.setdefault("preferred_language", "ar")
    elif any(k in low for k in ("switch to english", "change language to english", "speak english", "talk in english", "بالانجليزي", "بالإنجليزي", "خلي اللغة انجليزي")):
        sa.setdefault("preferred_language", "en")
    elif any(k in low for k in ("switch to french", "change language to french", "speak french", "بالفرنساوي", "فرنسي")):
        sa.setdefault("preferred_language", "fr")
    elif any(k in low for k in ("switch to german", "change language to german", "speak german", "بالألماني", "ألماني")):
        sa.setdefault("preferred_language", "de")
    elif any(k in low for k in ("switch to japanese", "change language to japanese", "speak japanese", "بالياباني", "ياباني")):
        sa.setdefault("preferred_language", "ja")

    # PIN extraction
    pin_m = _PIN_RE.search(message)
    if pin_m and not sa.get("address_pin"):
        sa["address_pin"] = pin_m.group(1).strip()

    # Name extraction (only if no shopping action verbs)
    has_shop_verb = any(
        w in low
        for w in (
            "buy",
            "find",
            "search",
            "shop",
            "get me",
            "show me",
            "تشتري",
            "اشتري",
            "هات",
            "دور",
            "ابحث",
            "عايزك",
            "عاوزك",
        )
    )
    name_m = _NAME_RE.search(message)
    if name_m and not has_shop_verb and not sa.get("full_name"):
        candidate_name = (name_m.group(1) or name_m.group(2) or "").strip()
        if candidate_name and candidate_name.lower() not in _NON_NAME_WORDS:
            sa["full_name"] = candidate_name
    elif sa.get("full_name") and (
        has_shop_verb or str(sa["full_name"]).strip().lower() in _NON_NAME_WORDS
    ):
        sa.pop("full_name", None)

    cleaned = {k: v for k, v in sa.items() if v is not None}
    return cleaned or None


def _finalise_intent(raw: ShoppingIntent, message: str) -> ShoppingIntent:
    dynamic = allow_any_category()
    data = raw.model_dump()
    data["required_attributes"] = _clean_attr_map(data["required_attributes"], allow_extra_keys=dynamic)
    data["preferred_attributes"] = {
        k: v
        for k, v in _clean_attr_map(data["preferred_attributes"], allow_extra_keys=dynamic).items()
        if k not in data["required_attributes"]
    }
    data["excluded_attributes"] = _clean_excluded(data["excluded_attributes"], allow_extra_keys=dynamic)
    data["explicit_budget"] = _grounded_budget(data.get("explicit_budget"), message)
    data["min_budget"] = _grounded_budget(data.get("min_budget"), message)
    range_match = _PRICE_RANGE_WORD_RE.search(message)
    if range_match:
        low = parse_money(range_match.group(1))
        high = parse_money(range_match.group(2))
        if low is not None and high is not None:
            if low > high:
                low, high = high, low
            data["min_budget"] = f"{low:.2f}"
            data["explicit_budget"] = f"{high:.2f}"
    data["ignore_budget"] = bool(data.get("ignore_budget")) or bool(
        _IGNORE_BUDGET_WORD_RE.search(message)
    )
    if data["ignore_budget"]:
        data["explicit_budget"] = None
        data["min_budget"] = None
    if data["explicit_budget"] and _ADD_BUDGET_WORD_RE.search(message):
        data["budget_action"] = "add"
    elif data.get("budget_action") not in ("set", "add"):
        data["budget_action"] = "set"
    data["applied_memory_ids"] = []  # empty on every fresh parse
    data["language"] = _final_language(message, data["language"])
    data["product_type"] = _normalise_product_type(data.get("product_type"))
    data["category"] = (str(data["category"]).strip().lower() or None) if data.get("category") else None
    data["clarification_question"] = _clip(data.get("clarification_question"), 300) or None
    data["summary"] = _clip(data.get("summary"), 300)
    data["settings_action"] = _merge_settings_action(data.get("settings_action"), message)

    asks_remember = data["intent_type"] == "remember" or bool(data["remember_request"])
    if asks_remember:
        # Decision A10: a message that asks to remember AND to shop is treated as
        # remember-only; the summary tells the user to send the search separately.
        data["intent_type"] = "remember"
        data["remember_request"] = True
        data["clarification_question"] = None
        summary = data["summary"] or build_summary(data)
        if SHOP_ASK_RE.search(message):
            summary = summary.rstrip(". ") + ". Please send the shopping request as a separate message."
        data["summary"] = summary
        return ShoppingIntent.model_validate(data)

    data["remember_request"] = False
    if dynamic:
        is_special_setup = data.get("product_type") in ("settings_update", "budget_setup") or data.get("category") in ("settings", "budget")
        has_product = bool((data["product_type"] or data["search_text"]) and not data["clarification_question"])
        if is_special_setup:
            data["summary"] = data["summary"] or ("Settings update" if data.get("product_type") == "settings_update" else "Budget setup")
        elif has_product:
            data["category"] = data["category"] or "general"
            data["product_type"] = data["product_type"] or "general_product"
            data["summary"] = build_summary(data)
        else:
            default_clarif = (
                "أهلاً بيك في اشتريلي! قولي تحب تدور على إيه، وإيه اسمك وتحب نتكلم بأي لغة؟ لو عايز تحدد ميزانية قولي، ولو مش حابب هجبلك كل الأسعار عادي."
                if data["language"] == "ar"
                else "Welcome to Eshtrely! Tell me any product you want to shop for, your name, or your preferred language. You can also set a budget if you'd like, or search all prices!"
            )
            data["clarification_question"] = data["clarification_question"] or default_clarif
            data["summary"] = data["summary"] or "Clarification requested"
        return ShoppingIntent.model_validate(data)

    supported = data["product_type"] in SUPPORTED_PRODUCT_TYPES and (
        data["category"] is None or data["category"] in SUPPORTED_CATEGORIES
    )
    if supported:
        data["category"] = data["category"] or SUPPORTED_CATEGORIES[0]
        data["summary"] = build_summary(data)
    else:
        data["clarification_question"] = data["clarification_question"] or CLARIFICATION_UNSUPPORTED
        data["summary"] = data["summary"] or "Unsupported product request"
    return ShoppingIntent.model_validate(data)


async def parse_request(message: str, recent_messages: list[dict], budget: dict | None, profile: dict) -> ShoppingIntent:
    """Parse the CURRENT message into a ``ShoppingIntent``.

    BACKEND-HOOK (``parse_intent`` node): pass
      recent_messages = ``list_messages(user_id, conversation_id, limit=10)`` of
          THIS conversation, EXCLUDING the message being processed, as
          ``[{"role","content"}]``;
      budget = the ``GET /budget`` dict (or ``None``);
      profile = ``{"preferred_language": ...}``.
    Route afterwards (P1.12): ``clarification_question`` set or unsupported
    ``product_type`` -> ``persist_result``; ``intent_type == "remember"`` ->
    ``extract_memory_proposals``; else ``load_approved_memories``.
    Attribute values are lower-case ("eu", "black") except ``brand``, so every
    comparison in Backend (``search_offers``, ``optimize_basket``) must be
    CASE-INSENSITIVE (contract P1.9). ``AIServiceError`` -> request ``failed``.
    """
    text = _clean_message(message)
    if not text:
        raise AIServiceError("empty_message")
    payload = {
        "message": text,
        "recent_messages": _compact_recent(recent_messages),
        "budget": _compact_budget(budget),
        "profile": {"preferred_language": str((profile or {}).get("preferred_language", "en"))},
    }
    system_prompt = prompts.PARSE_DYNAMIC_SYSTEM if allow_any_category() else prompts.PARSE_SYSTEM
    raw = await _generate("parse", system_prompt, payload, ShoppingIntent, 0.1)
    return _finalise_intent(raw, text)


# ==========================================================================
# 2) extract_memories
# ==========================================================================
_REASON_FALLBACK = {
    "footwear.size": "Keeps future footwear results in the correct size",
    "footwear.color": "Keeps future footwear results in the colour you asked for",
    "footwear.preferred_brand": "Prioritises the brand you prefer when the price allows",
}
_CANDIDATE_FIELDS = ("memory_key", "category", "value", "constraint_type", "evidence_text", "reason")


def _canonicalise_candidate(item: Any) -> dict[str, Any] | None:
    """Tolerate harmless case/whitespace differences from the model, but never
    invent values: anything outside the allowlist is rejected later by
    ``MemoryCandidate``."""
    if not isinstance(item, dict):
        return None
    data = {k: item.get(k) for k in _CANDIDATE_FIELDS if k in item}
    for field in ("memory_key", "category", "constraint_type"):
        if isinstance(data.get(field), str):
            data[field] = data[field].strip().lower()
    for field in ("evidence_text", "reason"):
        if isinstance(data.get(field), str):
            data[field] = " ".join(data[field].split())
    value = data.get("value")
    if isinstance(value, dict):
        value = dict(value)
        key = data.get("memory_key")
        if key == "footwear.size":
            if isinstance(value.get("system"), str):
                value["system"] = value["system"].strip().upper()
            if isinstance(value.get("value"), str):
                value["value"] = normalise_digits(value["value"]).strip()
        elif key == "footwear.color" and isinstance(value.get("value"), str):
            value["value"] = value["value"].strip().lower()
        elif key == "footwear.preferred_brand" and isinstance(value.get("value"), str):
            value["value"] = canonical_brand(value["value"])
        data["value"] = value
    if not data.get("reason") and data.get("memory_key") in _REASON_FALLBACK:
        data["reason"] = _REASON_FALLBACK[data["memory_key"]]
    return data


def _filter_candidates(raw_candidates: list[dict[str, Any]], message: str) -> list[MemoryCandidate]:
    """Post-filters of A.4: allowlist, grounding, no duplicates, no sensitive text."""
    message_norm = normalise_text(message)
    seen_keys: set[str] = set()
    accepted: list[MemoryCandidate] = []
    for item in raw_candidates:
        data = _canonicalise_candidate(item)
        if data is None:
            continue
        try:
            candidate = MemoryCandidate.model_validate(data)  # Literal allowlist + exact value shape
        except ValidationError:
            continue
        if candidate.memory_key in seen_keys:
            continue
        evidence = normalise_text(candidate.evidence_text)
        if len(evidence) < 3 or evidence not in message_norm:  # grounding: verbatim substring of the message
            continue
        if any(
            looks_sensitive(text)
            for text in (candidate.evidence_text, candidate.reason, json.dumps(candidate.value, ensure_ascii=False))
        ):
            continue
        seen_keys.add(candidate.memory_key)
        accepted.append(candidate)
    return accepted


async def extract_memories(message: str, intent: ShoppingIntent) -> list[MemoryCandidate]:
    """Propose memories ONLY after an explicit remember/save/store request.

    Returns ``[]`` WITHOUT calling the model unless ``intent.intent_type ==
    "remember"`` or ``intent.remember_request`` (and the message itself
    contains explicit remember wording — a second, deterministic gate). A
    message that looks sensitive (card number, password...) is never even sent
    to the model.

    BACKEND-HOOK (``extract_memory_proposals`` node): store each returned
    candidate with ``create_memory_proposals(user_id, conversation_id,
    [c.model_dump() for c in candidates])`` (status ``pending``). The AI never
    activates a memory — only the user's Accept click does. Re-validate the
    allowlist and call ``looks_sensitive`` again before inserting. The
    "{n} memory proposals ready" event message uses ``len(candidates)``.
    ``AIServiceError`` -> request ``failed``.
    """
    text = _clean_message(message)
    if not text or not (intent.intent_type == "remember" or intent.remember_request):
        return []
    if not EXPLICIT_REMEMBER_RE.search(text):
        return []  # "I normally wear 43" is not consent
    if looks_sensitive(text):
        return []
    payload = {"message": text, "allowlist": MEMORY_ALLOWLIST_DESCRIPTION}
    raw = await _generate("extract_memory", prompts.EXTRACT_MEMORY_SYSTEM, payload, MemoryExtractionResponse, 0.1)
    return _filter_candidates(raw.candidates, text)


# ==========================================================================
# 3) apply_memories
# ==========================================================================
def _norm_attrs(attrs: dict[str, str]) -> dict[str, str]:
    return {k: _ci(v) for k, v in attrs.items()}


def _norm_excluded(attrs: dict[str, list[str]]) -> dict[str, list[str]]:
    return {k: sorted(_ci(v) for v in values) for k, values in attrs.items()}


def _merge_memories(intent: ShoppingIntent, memories: list[dict[str, Any]]) -> ShoppingIntent:
    """Private deterministic merge (A.4): fill only MISSING keys; the current
    message wins; only memories actually applied have their IDs returned."""
    merged, _applied = merge_memories(intent.model_dump(), memories)
    merged["summary"] = build_summary(merged) if not intent.clarification_question else intent.summary
    return ShoppingIntent.model_validate(merged)


def _verify_apply(original: ShoppingIntent, memories: list[dict[str, Any]], result: ShoppingIntent) -> ShoppingIntent | None:
    """The guard. Returns the verified intent, or ``None`` if the model's
    answer breaks any rule (caller then falls back to the deterministic merge).

    (1) returned IDs are a duplicate-free subset of the supplied IDs;
    (2) attributes explicit before the call are unchanged;
    (3) every memory-derived attribute equals its memory value and sits in the
        bucket of its constraint_type, and nothing else was added or dropped
        (so every applicable memory WAS applied, and an overridden one was NOT).
    Every field except the two attribute maps and the IDs is taken from the
    ORIGINAL intent, never from the model.
    """
    original_data = original.model_dump()
    expected, expected_ids = merge_memories(original_data, memories)

    supplied = {m["id"] for m in memories}
    ids = [str(i) for i in result.applied_memory_ids]
    if len(ids) != len(set(ids)) or not set(ids) <= supplied:  # (1)
        return None

    dynamic = allow_any_category()
    new_required = _clean_attr_map(result.required_attributes, allow_extra_keys=dynamic)
    new_preferred = _clean_attr_map(result.preferred_attributes, allow_extra_keys=dynamic)
    for bucket, new in (("required_attributes", new_required), ("preferred_attributes", new_preferred)):
        for key, value in original_data[bucket].items():  # (2)
            if _ci(new.get(key)) != _ci(value):
                return None
    if _norm_excluded(_clean_excluded(result.excluded_attributes, allow_extra_keys=dynamic)) != _norm_excluded(original_data["excluded_attributes"]):
        return None

    if set(ids) != set(expected_ids):  # (3) exactly the memories that should apply
        return None
    if _norm_attrs(new_required) != _norm_attrs(expected["required_attributes"]):
        return None
    if _norm_attrs(new_preferred) != _norm_attrs(expected["preferred_attributes"]):
        return None

    data = dict(original_data)
    data["required_attributes"] = new_required
    data["preferred_attributes"] = new_preferred
    data["applied_memory_ids"] = list(expected["applied_memory_ids"])
    if not original.clarification_question:
        data["summary"] = build_summary(data)
    return ShoppingIntent.model_validate(data)


async def apply_memories(intent: ShoppingIntent, approved_memories: list[dict]) -> ShoppingIntent:
    """Fill MISSING intent keys from approved memories (current message wins).

    No memories -> the intent is returned unchanged with no model call.
    Otherwise one model call + guard; if the call or the guard fails the
    deterministic ``_merge_memories`` is used and ``apply_memories fallback``
    is logged. This function therefore does not raise ``AIServiceError``.

    BACKEND-HOOK (``apply_memory_defaults`` node):
      * ``approved_memories`` = ACTIVE rows only, ``[{"id","memory_key",
        "category","value","constraint_type"}]`` (``list_active_memories``).
        Rejected / deleted memories must never be passed in.
      * Validate again: every ``intent.applied_memory_ids`` entry must be one
        of the supplied IDs (never trust the AI); then call
        ``mark_memories_used(user_id, ids)`` and set ``state.applied_memory_ids``.
      * ``ignored_memories`` (P1.7) = active memories whose ID is NOT in
        ``intent.applied_memory_ids`` (e.g. colour overridden by "white").
      * ``result.intent_summary`` = ``intent.summary`` AFTER this call
        (e.g. ``"Black EU 43 running shoes; Adidas preferred"``).
      * ``intent.preferred_attributes.get("brand")`` drives the pass-1 search;
        on replan Backend removes the relaxed key from ``preferred_attributes``.
    """
    if not approved_memories:
        return intent
    memories = [m for m in (usable_memory(x) for x in approved_memories) if m]
    if allow_any_category() and intent.category not in (None, "footwear") and intent.product_type not in (None, "running_shoe"):
        # Locked memories are currently footwear.*; never inject shoe size/color into non-footwear requests.
        memories = [m for m in memories if not m["memory_key"].startswith("footwear.")]
    if not memories:
        return intent

    verified: ShoppingIntent | None = None
    try:
        payload = {"intent": intent.model_dump(), "approved_memories": memories}
        raw = await _generate("apply_memory", prompts.APPLY_MEMORY_SYSTEM, payload, ShoppingIntent, 0.1)
        verified = _verify_apply(intent, memories, raw)
    except AIServiceError:
        verified = None
    if verified is None:
        logger.warning("apply_memories fallback")
        return _merge_memories(intent, memories)
    return verified


# ==========================================================================
# 4) rank_offers
# ==========================================================================
_OFFER_FIELDS = (
    "offer_id", "product_name", "brand", "store_name", "price", "delivery_fee",
    "total", "currency", "variant", "stock_status", "search_pass",
)


async def rank_offers(intent: ShoppingIntent, offers: list[dict]) -> list[RankedOffer]:
    """Rank supplied offers by RELEVANCE only (best first). Keeps only IDs that
    are present in the input, drops duplicates and clamps scores to 0..1.

    BACKEND-HOOK (``rank_offers`` node, called once per search pass, i.e. after
    ``search_preferred_brand`` and again after ``search_alternatives``):
      * pass the candidate offer dicts of P1.7 WITHOUT ``relevance_*`` fields;
        ``search_pass`` (1 or 2) is used by the mock to word its reason;
      * attach ``relevance_score`` / ``relevance_reason`` to ``candidate_offers``
        by ``offer_id`` ONLY; an offer that is missing from the returned list
        gets ``null`` (AI ranking never adds or removes an offer);
      * ``AIServiceError`` -> continue unranked (``relevance_* = null``).
    Ranking never changes which offer wins: the optimizer picks the cheapest
    valid total.
    """
    supplied = [o for o in (offers or []) if isinstance(o, dict) and o.get("offer_id")]
    ids = list(dict.fromkeys(str(o["offer_id"]) for o in supplied))
    if not ids:
        return []
    if len(ids) == 1:
        return [RankedOffer(offer_id=ids[0], relevance_score=1.0, reason="Only candidate")]

    compact = [{k: o[k] for k in _OFFER_FIELDS if k in o} for o in supplied]
    payload = {"intent": _intent_for_model(intent), "offers": compact}
    raw = await _generate("rank", prompts.RANK_SYSTEM, payload, RankingResponse, 0.1)

    valid = set(ids)
    allowed_nums = set(numbers_in(json.dumps(payload, ensure_ascii=False, default=str)))
    seen: set[str] = set()
    ranked: list[RankedOffer] = []
    for item in raw.rankings:
        if item.offer_id not in valid or item.offer_id in seen:
            continue
        seen.add(item.offer_id)
        reason = _clip(item.reason, 200)
        if not reason or any(n not in allowed_nums for n in numbers_in(reason)):
            reason = "Matches your required attributes"
        ranked.append(
            item.model_copy(
                update={
                    "reason": reason,
                    "matched_preferences": [_clip(x, 80) for x in item.matched_preferences[:10]],
                    "unmatched_preferences": [_clip(x, 80) for x in item.unmatched_preferences[:10]],
                }
            )
        )
    ranked.sort(key=lambda r: -r.relevance_score)  # stable: ties keep the model's order
    return ranked


# ==========================================================================
# 5) propose_replan
# ==========================================================================
def _relax_key(raw_key: Any) -> str:
    """Accept 'brand' as well as 'brand: Adidas' from the model."""
    return str(raw_key).split(":", 1)[0].strip().lower()


async def propose_replan(intent: ShoppingIntent, optimizer_result: dict, attempt: int) -> ReplanDecision:
    """Decide which SOFT preference (never a required one) to relax.

    * ``relaxable_preferences`` empty (or only required keys) -> ``should_replan
      = False`` without a model call;
    * any key not in ``relaxable_preferences`` is removed; if nothing survives,
      ``should_replan`` becomes False;
    * ``preserved_hard_constraints`` is OVERWRITTEN with
      ``intent.required_attributes`` (never trusted from the model).

    BACKEND-HOOK (``decide_replan`` node): call only when the optimizer result
    is infeasible AND ``relaxable_preferences`` is non-empty AND
    ``replan_count < 2``; pass ``attempt = replan_count + 1``. Python still
    owns the decision: validate ``soft_preferences_to_relax`` ⊆
    ``relaxable_preferences`` again, increment ``replan_count``, append to
    ``replan_log`` (``{"attempt": k, "relaxed_preferences": ["brand: Adidas"],
    "reason": decision.reason}`` — build the "brand: Adidas" text from
    ``intent.preferred_attributes``), delete the key from
    ``intent.preferred_attributes`` and route to ``search_alternatives``.
    ``AIServiceError`` -> treat as "no safe replan" (honest ``infeasible``).
    The ``replanning`` event message is built by Backend from the key/value.
    """
    optimizer_result = optimizer_result or {}
    preserved = dict(intent.required_attributes)

    def refuse(reason: str) -> ReplanDecision:
        return ReplanDecision(should_replan=False, reason=reason, preserved_hard_constraints=preserved)

    dynamic = allow_any_category()
    relaxable = [
        key
        for key in dict.fromkeys(_relax_key(k) for k in optimizer_result.get("relaxable_preferences") or [])
        if key and (dynamic or key in ATTRIBUTE_KEYS) and key not in intent.required_attributes  # a required key is never relaxable
    ]
    if not relaxable:
        return refuse("No soft preference can be relaxed.")
    if attempt > MAX_REPLAN_ATTEMPTS:
        return refuse("The replan limit has been reached.")

    payload = {
        "intent": _intent_for_model(intent),
        "optimizer_result": optimizer_result,
        "attempt": attempt,
        "relaxable": relaxable,
    }
    raw = await _generate("replan", prompts.REPLAN_SYSTEM, payload, ReplanDecision, 0.1)

    keys = [k for k in dict.fromkeys(_relax_key(x) for x in raw.soft_preferences_to_relax) if k in relaxable]
    should = bool(raw.should_replan and keys)
    allowed_nums = set(numbers_in(json.dumps(payload, ensure_ascii=False, default=str)))
    reason = _clip(raw.reason, 300)
    if not reason or any(n not in allowed_nums for n in numbers_in(reason)):
        reason = "A soft preference can be relaxed." if should else "No safe replan available."
    adjustment = _clip(raw.search_adjustment, 300) if should else ""
    if adjustment and any(n not in allowed_nums for n in numbers_in(adjustment)):
        adjustment = ""
    return ReplanDecision(
        should_replan=should,
        soft_preferences_to_relax=keys if should else [],
        search_adjustment=adjustment,
        reason=reason,
        preserved_hard_constraints=preserved,
    )


# ==========================================================================
# 6) explain_result
# ==========================================================================
_TOTAL_KEYS = ("item_subtotal", "delivery_total", "grand_total", "budget_limit", "shortfall", "is_feasible", "currency")
_OFFER_FACT_KEYS = (
    "product_name", "brand", "store_name", "price", "delivery_fee", "total",
    "currency", "stock_status", "variant", "is_simulated",
)


def _build_explain_facts(
    intent: ShoppingIntent,
    applied_memories: list[dict],
    selected_offer: dict | None,
    verified_totals: dict,
    replan_log: list[dict],
) -> dict[str, Any]:
    """Everything the model may rely on. IDs and URLs are left out on purpose:
    their digits must not widen the set of numbers the guard accepts."""
    offer = None
    if selected_offer:
        offer = {k: _jsonable(selected_offer[k]) for k in _OFFER_FACT_KEYS if k in selected_offer}
    return {
        "intent_summary": intent.summary,
        "required_attributes": dict(intent.required_attributes),
        "preferred_attributes": dict(intent.preferred_attributes),
        "excluded_attributes": {k: list(v) for k, v in intent.excluded_attributes.items()},
        "applied_memory_labels": [memory_label(m) for m in applied_memories or [] if isinstance(m, dict)],
        "selected_offer": offer,
        "verified_totals": {k: _jsonable(verified_totals[k]) for k in _TOTAL_KEYS if k in (verified_totals or {})},
        "replan_log": [
            {
                "attempt": e.get("attempt"),
                "relaxed_preferences": [str(r) for r in e.get("relaxed_preferences") or []],
                "reason": e.get("reason"),
            }
            for e in replan_log or []
            if isinstance(e, dict)
        ],
    }


async def explain_result(
    intent: ShoppingIntent,
    applied_memories: list[dict],
    selected_offer: dict | None,
    verified_totals: dict,
    replan_log: list[dict],
    preferred_language: str | None = None,
) -> ShoppingExplanation:
    """Explain the VERIFIED result (Arabic when ``intent.language == "ar"``,
    else English). One call at temperature 0.3, then the numeric guard: every
    number in ``summary`` / ``selected_offer_reason`` must appear in the facts
    JSON, otherwise regenerate once, then raise ``AIServiceError``.
    ``memory_used`` and ``relaxed_preferences`` are always copied from the
    supplied facts, never from the model.

    BACKEND-HOOK (``explain_result`` node):
      * ``selected_offer`` must be the FULL offer dict resolved from
        ``candidate_offers`` (P1.7 shape), because ``result.selected_offer`` only
        stores ``{"offer_id"}``; ``None`` when no valid offer exists;
      * ``applied_memories`` = the ``applied_memories`` result items
        (``{"id","memory_key","label","constraint_type"}``): the ``label`` is
        what ends up in ``explanation.memory_used``;
      * ``verified_totals`` = ``{"item_subtotal","delivery_total","grand_total",
        "budget_limit","shortfall","is_feasible","currency"}`` as strings;
      * ``replan_log`` = the list built by ``decide_replan``;
      * store the returned object as ``result.explanation`` (no prices in it);
      * ``AIServiceError`` -> Backend writes its template explanation and sets
        ``uncertainty = "AI explanation unavailable; facts below are verified
        by the system."``.
    """
    facts = _build_explain_facts(intent, applied_memories, selected_offer, verified_totals, replan_log)
    lang_choice = preferred_language or intent.language
    language = lang_choice if lang_choice in {"en", "ar", "fr", "de", "ja"} else "en"
    allowed = set(numbers_in(json.dumps(facts, ensure_ascii=False)))
    payload: dict[str, Any] = {"language": language, "facts": facts}
    problem_numbers: list[str] = []

    for attempt in (1, 2):
        if attempt == 2:
            payload["previous_error"] = (
                "Your previous text was rejected: "
                + ("it was empty" if not problem_numbers else "it contained numbers that are not in facts: " + ", ".join(problem_numbers))
                + ". Rewrite it using ONLY numbers copied from facts, or no numbers at all."
            )
        raw = await _generate("explain", prompts.EXPLAIN_SYSTEM, payload, ShoppingExplanation, 0.3)
        text = f"{raw.summary} {raw.selected_offer_reason}"
        problem_numbers = [str(n) for n in numbers_in(text) if n not in allowed]
        if raw.summary.strip() and not problem_numbers:
            return ShoppingExplanation(
                summary=_clip(raw.summary, 600),
                selected_offer_reason=_clip(raw.selected_offer_reason, 400),
                memory_used=list(facts["applied_memory_labels"]),
                relaxed_preferences=[r for e in facts["replan_log"] for r in e["relaxed_preferences"]],
                uncertainty=_clip(raw.uncertainty, 300) or None,
            )
    raise AIServiceError("explanation_not_grounded")
