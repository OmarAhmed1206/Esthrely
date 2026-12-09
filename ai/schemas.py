"""ai/schemas.py — Pydantic v2 schemas (contract P1.10), the strict memory
allowlist (P1.9) and a few PURE helpers shared by ``client.py`` (mock
provider) and ``service.py``.

Layering (lowest first):  schemas.py  <-  client.py  <-  service.py

Rules for this file
-------------------
* No I/O, no network, no environment access, no imports from ``backend`` or
  ``database`` (shared rule P1.4).
* Every schema is ``extra="forbid"`` with safe defaults (contract P1.10).
* The memory allowlist is the PRIMARY safety control; ``looks_sensitive()``
  in service.py is only defence-in-depth.

Nothing in this file needs wiring on the Backend side, except the constants
below which Backend may import (``from ai.schemas import ATTRIBUTE_KEYS``).
"""

from __future__ import annotations

import json
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# --------------------------------------------------------------------------
# Constants (names fixed by the contract, A.2)
# --------------------------------------------------------------------------
SUPPORTED_CATEGORIES = ("footwear",)
SUPPORTED_PRODUCT_TYPES = ("running_shoe",)
ATTRIBUTE_KEYS = ("size", "size_system", "color", "brand")

SUPPORTED_LANGUAGES = ("en", "ar", "fr", "de", "ja")
CONSTRAINT_TYPES = ("required", "preferred")
MAX_REPLAN_ATTEMPTS = 2

# Exact message required by P1.9 / A.4 for unsupported products.
CLARIFICATION_UNSUPPORTED = "In this demo I can only search running shoes."

# --- strict memory allowlist (P1.9) ---------------------------------------
MEMORY_CATEGORY = "footwear"
MEMORY_KEYS = ("footwear.size", "footwear.color", "footwear.preferred_brand")
ALLOWED_SIZE_SYSTEMS = ("EU", "US", "UK")
ALLOWED_COLORS = ("black", "white")
ALLOWED_BRANDS = ("Adidas", "Puma", "New Balance")
MEMORY_VALUE_MAX_JSON_CHARS = 500

# Human-readable description of the allowlist, sent to the model in the
# extraction payload (see service.extract_memories).
MEMORY_ALLOWLIST_DESCRIPTION: dict[str, Any] = {
    "footwear.size": {"value": "1-3 digits, e.g. '43'", "system": list(ALLOWED_SIZE_SYSTEMS)},
    "footwear.color": {"value": list(ALLOWED_COLORS)},
    "footwear.preferred_brand": {"value": list(ALLOWED_BRANDS)},
}

# Literal aliases used by the models below.
MemoryKey = Literal["footwear.size", "footwear.color", "footwear.preferred_brand"]
ConstraintType = Literal["required", "preferred"]


# ==========================================================================
# Pydantic schemas (P1.10)
# ==========================================================================
class SettingsAction(BaseModel):
    """Optional settings or profile updates requested in chat."""

    model_config = ConfigDict(extra="forbid", coerce_numbers_to_str=True)

    preferred_language: Literal["en", "ar", "fr", "de", "ja"] | None = None
    full_name: str | None = None
    phone_number: str | None = None
    address_line: str | None = None
    city: str | None = None
    governorate: str | None = None
    zip_code: str | None = None
    apartment_number: str | None = None
    door_number: str | None = None
    emergency_address: str | None = None
    address_pin: str | None = None
    payment_method: Literal["cash", "credit_card"] | None = None
    auto_complete_on_approval: bool | None = None
    theme: Literal["light", "dark", "system"] | None = None
    cursor_glow_enabled: bool | None = None
    text_size: Literal["normal", "large"] | None = None
    high_contrast: bool | None = None
    reduced_effects: bool | None = None
    reduced_motion: bool | None = None


class ShoppingIntent(BaseModel):
    """What the user wants, with hard (required/excluded) and soft (preferred)
    attributes kept apart.

    ``coerce_numbers_to_str`` lets ``{"size": 43}`` from the model become
    ``"43"`` instead of failing validation.
    """

    model_config = ConfigDict(extra="forbid", coerce_numbers_to_str=True)

    intent_type: Literal["shopping", "remember"] = "shopping"
    language: Literal["en", "ar", "fr", "de", "ja"] = "en"
    summary: str = ""
    category: str | None = None
    product_type: str | None = None
    search_text: str | None = None
    required_attributes: dict[str, str] = Field(default_factory=dict)
    preferred_attributes: dict[str, str] = Field(default_factory=dict)
    excluded_attributes: dict[str, list[str]] = Field(default_factory=dict)
    explicit_budget: str | None = None
    min_budget: str | None = None
    ignore_budget: bool = False
    budget_action: Literal["set", "add"] = "set"
    remember_request: bool = False
    applied_memory_ids: list[str] = Field(default_factory=list)
    clarification_question: str | None = None
    settings_action: SettingsAction | None = None


class MemoryCandidate(BaseModel):
    """One memory PROPOSAL. Never an active memory: only the user's Accept
    click (Backend/Database) activates it."""

    model_config = ConfigDict(extra="forbid")

    memory_key: MemoryKey
    category: Literal["footwear"]
    value: dict[str, str]
    constraint_type: ConstraintType
    evidence_text: str = Field(min_length=1, max_length=500)
    reason: str = Field(min_length=1, max_length=300)

    @model_validator(mode="after")
    def _check_value_shape(self) -> "MemoryCandidate":
        # Exact per-key keys / types / allowed values (P1.9). A regular
        # expression on the key alone is never sufficient.
        validate_memory_value(self.memory_key, self.value)
        return self


class RankedOffer(BaseModel):
    """AI relevance judgement for ONE supplied offer. No price/fee/stock
    fields exist on purpose: the AI never states product facts."""

    model_config = ConfigDict(extra="forbid")

    offer_id: str = Field(min_length=1)
    relevance_score: float = 0.0
    reason: str = ""
    matched_preferences: list[str] = Field(default_factory=list)
    unmatched_preferences: list[str] = Field(default_factory=list)

    @field_validator("relevance_score", mode="before")
    @classmethod
    def _clamp_score(cls, value: Any) -> float:
        # Contract: scores are clamped to 0..1 (A.4). Non-numbers are invalid.
        if isinstance(value, bool):
            raise ValueError("relevance_score must be a number")
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ValueError("relevance_score must be a number") from None
        if number != number:  # NaN
            raise ValueError("relevance_score must not be NaN")
        return min(1.0, max(0.0, number))


class ReplanDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", coerce_numbers_to_str=True)

    should_replan: bool = False
    soft_preferences_to_relax: list[str] = Field(default_factory=list)  # attribute KEYS, e.g. ["brand"]
    search_adjustment: str = ""
    reason: str = ""
    preserved_hard_constraints: dict[str, str] = Field(default_factory=dict)


class ShoppingExplanation(BaseModel):
    """Explanation text only — NO price/total fields (contract)."""

    model_config = ConfigDict(extra="forbid")

    summary: str
    selected_offer_reason: str = ""
    memory_used: list[str] = Field(default_factory=list)
    relaxed_preferences: list[str] = Field(default_factory=list)
    uncertainty: str | None = None


# --------------------------------------------------------------------------
# Internal envelope schemas (NOT part of the public contract).
# They only wrap list outputs, because JSON mode must return one object.
# --------------------------------------------------------------------------
class MemoryExtractionResponse(BaseModel):
    """Raw candidates as dicts on purpose: service.extract_memories validates
    each one separately so a single bad candidate is dropped instead of
    failing the whole response."""

    model_config = ConfigDict(extra="forbid")

    candidates: list[dict[str, Any]] = Field(default_factory=list)


class RankingResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rankings: list[RankedOffer] = Field(default_factory=list)


# ==========================================================================
# Memory allowlist helpers
# ==========================================================================
_DIGITS_1_3 = re.compile(r"[0-9]{1,3}")  # ASCII only: \d would accept Arabic-Indic digits


def validate_memory_value(memory_key: str, value: Any) -> None:
    """Raise ``ValueError`` unless ``value`` is EXACTLY a valid value object
    for ``memory_key`` under the P1.9 allowlist."""
    if not isinstance(value, dict):
        raise ValueError("memory value must be an object")
    try:
        encoded = json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        raise ValueError("memory value is not JSON serialisable") from None
    if len(encoded) > MEMORY_VALUE_MAX_JSON_CHARS:
        raise ValueError("memory value is too long")

    if memory_key == "footwear.size":
        if set(value) != {"value", "system"}:
            raise ValueError("footwear.size needs exactly the keys 'value' and 'system'")
        number, system = value["value"], value["system"]
        if not isinstance(number, str) or not _DIGITS_1_3.fullmatch(number):
            raise ValueError("footwear.size value must be a 1-3 digit string")
        if not isinstance(system, str) or system not in ALLOWED_SIZE_SYSTEMS:
            raise ValueError("footwear.size system must be one of EU, US, UK")
    elif memory_key == "footwear.color":
        if set(value) != {"value"}:
            raise ValueError("footwear.color needs exactly the key 'value'")
        if not isinstance(value["value"], str) or value["value"] not in ALLOWED_COLORS:
            raise ValueError("footwear.color value must be black or white")
    elif memory_key == "footwear.preferred_brand":
        if set(value) != {"value"}:
            raise ValueError("footwear.preferred_brand needs exactly the key 'value'")
        if not isinstance(value["value"], str) or value["value"] not in ALLOWED_BRANDS:
            raise ValueError("footwear.preferred_brand value must be Adidas, Puma or New Balance")
    else:
        raise ValueError("unsupported memory_key")


def canonical_brand(value: str) -> str:
    """Catalogue spelling for known brands; Title Case for an all-lower-case
    unknown brand (e.g. 'nike' -> 'Nike'); otherwise unchanged."""
    cleaned = " ".join(str(value).split())
    for brand in ALLOWED_BRANDS:
        if cleaned.casefold() == brand.casefold():
            return brand
    return cleaned.title() if cleaned.islower() else cleaned


def usable_memory(memory: Any) -> dict[str, Any] | None:
    """Normalised copy of an ACTIVE memory dict supplied by Backend, or
    ``None`` if it is not valid under the allowlist (so we never apply it)."""
    if not isinstance(memory, dict):
        return None
    try:
        key = str(memory.get("memory_key", ""))
        if memory.get("category") != MEMORY_CATEGORY:
            return None
        constraint = memory.get("constraint_type")
        if constraint not in CONSTRAINT_TYPES:
            return None
        value = memory.get("value")
        validate_memory_value(key, value)
        memory_id = memory.get("id")
        if memory_id is None or str(memory_id) == "":
            return None
        return {
            "id": str(memory_id),
            "memory_key": key,
            "category": MEMORY_CATEGORY,
            "value": dict(value),
            "constraint_type": constraint,
        }
    except (ValueError, TypeError, AttributeError):
        return None


def memory_attributes(memory_key: str, value: dict[str, str]) -> dict[str, str]:
    """Memory -> intent attribute mapping (P1.9). Values are lower-case
    except ``brand``."""
    if memory_key == "footwear.size":
        return {"size": value["value"], "size_system": value["system"].lower()}
    if memory_key == "footwear.color":
        return {"color": value["value"].lower()}
    if memory_key == "footwear.preferred_brand":
        return {"brand": value["value"]}
    return {}


def memory_label(memory: dict[str, Any]) -> str:
    """Display label per P1.9 (same rule as Backend's ``memory_label``).

    BACKEND-HOOK: Backend already owns ``memory_label``; pass dicts that
    contain a ready-made ``"label"`` into ``explain_result`` and this
    function is not used. It is only a fallback.
    """
    if memory.get("label"):
        return str(memory["label"])
    key = memory.get("memory_key")
    value = memory.get("value") or {}
    if key == "footwear.size":
        return f"{value.get('system', '')} {value.get('value', '')}".strip()
    raw = str(value.get("value", ""))
    if memory.get("constraint_type") == "preferred":
        return f"{raw} preferred"
    return raw[:1].upper() + raw[1:]


# ==========================================================================
# Intent helpers (used by the mock provider AND by service.py)
# ==========================================================================
def _ci(value: Any) -> str:
    return str(value).strip().casefold()


def merge_memories(intent: dict[str, Any], memories: list[dict[str, Any]]) -> tuple[dict[str, Any], list[str]]:
    """Deterministic "fill only what is missing" merge (A.4 / P1.10).

    * The CURRENT message wins: if the intent already states any key a
      memory would set (``size`` or ``size_system`` for the size memory), the
      WHOLE memory is ignored — and no size system is ever inferred.
    * A memory whose value is excluded in the current message is ignored.
    * required memories -> ``required_attributes``; preferred memories ->
      ``preferred_attributes``.
    * Only IDs of memories actually applied are returned.

    ``memories`` must already be normalised by :func:`usable_memory`.
    """
    required = dict(intent.get("required_attributes") or {})
    preferred = dict(intent.get("preferred_attributes") or {})
    excluded = {k: [str(v) for v in vals] for k, vals in (intent.get("excluded_attributes") or {}).items()}
    explicit_keys = set(required) | set(preferred)

    applied: list[str] = []
    for memory in memories:
        attrs = memory_attributes(memory["memory_key"], memory["value"])
        if not attrs or any(key in explicit_keys for key in attrs):
            continue  # current message already states this -> memory ignored
        if any(_ci(val) in {_ci(x) for x in excluded.get(key, [])} for key, val in attrs.items()):
            continue  # current message excludes this value -> memory ignored
        target = required if memory["constraint_type"] == "required" else preferred
        target.update(attrs)
        applied.append(memory["id"])

    merged = dict(intent)
    merged["required_attributes"] = required
    merged["preferred_attributes"] = preferred
    previous = [str(i) for i in (intent.get("applied_memory_ids") or [])]
    merged["applied_memory_ids"] = list(dict.fromkeys(previous + applied))
    return merged, applied


_PRODUCT_LABELS = {"running_shoe": "running shoes"}


def build_summary(intent: dict[str, Any]) -> str:
    """Deterministic one-line summary, e.g.
    ``Black EU 43 running shoes; Adidas preferred`` (shape of P1.7
    ``intent_summary``). Backend: use ``intent.summary`` after
    ``apply_memories`` as ``intent_summary``."""
    if intent.get("intent_type") == "remember":
        return "Remember shopping preferences"

    required = intent.get("required_attributes") or {}
    preferred = intent.get("preferred_attributes") or {}
    excluded = intent.get("excluded_attributes") or {}
    product = _PRODUCT_LABELS.get(intent.get("product_type") or "") or (intent.get("search_text") or "items")

    head: list[str] = []
    if required.get("color"):
        head.append(required["color"])
    size, system = required.get("size"), required.get("size_system")
    if size and system:
        head.append(f"{system.upper()} {size}")
    elif size:
        head.append(f"size {size}")
    elif system:
        head.append(system.upper())
    if required.get("brand"):
        head.append(required["brand"])
    head.append(product)
    text = " ".join(head)
    text = text[:1].upper() + text[1:]

    tail: list[str] = []
    for key, value in preferred.items():
        if key == "brand":
            tail.append(f"{value} preferred")
        elif key == "color":
            tail.append(f"{value.title()} preferred")
        elif key == "size":
            tail.append(f"size {value} preferred")
        elif key == "size_system":
            tail.append(f"{value.upper()} preferred")
        else:
            tail.append(f"{key}: {value} preferred")
    for key, values in excluded.items():
        for value in values:
            tail.append(f"no {value}" if key in ("brand", "color") else f"no {key} {value}")
    if intent.get("explicit_budget"):
        tail.append(f"budget EGP {intent['explicit_budget']}")
    return text if not tail else text + "; " + "; ".join(tail)


# ==========================================================================
# Text helpers
# ==========================================================================
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def normalise_digits(text: str) -> str:
    """Arabic-Indic / Persian digits -> ASCII digits."""
    return str(text).translate(_ARABIC_DIGITS)


def normalise_text(text: str) -> str:
    """Case-insensitive, whitespace-normalised form used for grounding."""
    return " ".join(str(text).split()).casefold()


_NUMBER_RE = re.compile(
    r"([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?|[0-9]+(?:\.[0-9]+)?)"
    r"(\s*(?:k|m|thousands?|millions?|ألف|الف|الاف|آلاف|مليون)(?![a-zA-Z\u0621-\u064A]))?",
    re.IGNORECASE,
)


def numbers_in(text: str) -> list[Decimal]:
    """Every number token in ``text`` (Arabic-Indic digits normalised,
    thousands commas removed, optional k/m/thousand/million suffixes expanded).
    Used to ground budgets and explanations."""
    out: list[Decimal] = []
    for raw_num, suffix in _NUMBER_RE.findall(normalise_digits(text)):
        try:
            val = Decimal(raw_num.replace(",", ""))
        except InvalidOperation:  # pragma: no cover - regex guarantees digits
            continue
        suf = (suffix or "").strip().lower()
        if suf in ("k", "thousand", "thousands", "ألف", "الف", "الاف", "آلاف"):
            val *= Decimal("1000")
        elif suf in ("m", "million", "millions", "مليون"):
            val *= Decimal("1000000")
        out.append(val)
    return out


def parse_money(raw: Any) -> Decimal | None:
    """First positive amount in ``raw`` rounded ROUND_HALF_UP to 2 places,
    else ``None``. Never uses ``float``."""
    if raw is None or isinstance(raw, bool):
        return None
    if re.match(r"\s*[-\u2212\u2013]\s*[0-9\u0660-\u0669]", str(raw)):  # a negative amount is invalid
        return None
    numbers = numbers_in(str(raw))
    if not numbers:
        return None
    amount = numbers[0].quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if amount <= 0 or amount >= Decimal("10000000000"):  # NUMERIC(12,2) ceiling
        return None
    return amount


# --- language detection -----------------------------------------------------
_ARABIC_LETTER_RE = re.compile(r"[\u0621-\u064A\u0671-\u06D3\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
_JAPANESE_CHAR_RE = re.compile(r"[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FAF]")
_LATIN_LETTER_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]")
_FRENCH_WORDS = frozenset({"bonjour", "merci", "cherche", "chaussures", "je", "veux", "avec", "pour", "prix", "noir", "blanc"})
_GERMAN_WORDS = frozenset({"hallo", "ich", "suche", "laufschuhe", "schuhe", "schwarz", "weiß", "preis", "unter", "bitte", "möchte"})


def detect_language(text: str) -> str:
    """``ar`` | ``ja`` | ``fr`` | ``de`` | ``en``. Deterministic; never calls a model."""
    if _JAPANESE_CHAR_RE.search(text):
        return "ja"
    arabic = len(_ARABIC_LETTER_RE.findall(text))
    latin = len(_LATIN_LETTER_RE.findall(text))
    if arabic and arabic >= latin:
        return "ar"
    lowered = text.lower()
    words = set(re.findall(r"[a-zà-öø-ÿ]+", lowered))
    if words & _GERMAN_WORDS or any(ch in lowered for ch in ("ä", "ö", "ü", "ß")):
        return "de"
    if words & _FRENCH_WORDS or any(ch in lowered for ch in ("é", "è", "ê", "ç", "à", "ù")):
        return "fr"
    return "en"


# --- consent wording --------------------------------------------------------
# A memory may only be PROPOSED when the user explicitly asks to remember /
# save / store. Used by the mock parser and as a second gate in
# service.extract_memories (the model's intent flag alone is not trusted).
EXPLICIT_REMEMBER_RE = re.compile(
    r"\b(?:remember|save|store|keep\s+in\s+mind|memori[sz]e)\b"
    r"|افتكر|اتذكر|تذكر|احفظ|خزن|خزّن"
    r"|\b(?:e?ftakar|iftakar|ftakkar|e7fez|ehfez|ihfaz|7afez|5azen|khazen|tazakar|tzakar)\b",
    re.IGNORECASE,
)

# Wording that asks to SEARCH/BUY. If it appears together with remember
# wording, the message is "remember + shop" (decision A10).
SHOP_ASK_RE = re.compile(
    r"\b(?:find|show\s+me|search(?:\s+for)?|look(?:ing)?\s+for|buy|order|get\s+me|recommend|suggest)\b"
    r"|دور\s+(?:لي|لى|على)|ابحث|هاتلي|هات\s+لي|\b(?:dawwar|hatli|hat\s*li)\b",
    re.IGNORECASE,
)
