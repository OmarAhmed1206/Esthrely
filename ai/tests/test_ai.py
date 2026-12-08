"""ai/tests/test_ai.py — mock-provider unit tests for the AI layer (A.7).

Run:  pytest ai/tests -q        (no PostgreSQL, no API key, no network)

Pytest NEVER calls the live model: an autouse fixture forces
``AI_MOCK_MODE=true`` and removes ``GEMINI_API_KEY``. Tests that need
"live" behaviour set ``AI_MOCK_MODE=false`` but replace ``ai.client._call_model``
so nothing leaves the process.

BACKEND-HOOK (root ``pyproject.toml``, owned by Backend) — this file needs:
    [tool.pytest.ini_options]
    pythonpath = ["."]          # so ``import ai`` works from the repo root
    # asyncio_mode may stay "strict": async tests are marked explicitly.
and the ``ai`` package listed in the project's packages / editable install.
"""

from __future__ import annotations

import asyncio
import json
import sys
import types as pytypes
from decimal import Decimal

import pytest
from pydantic import BaseModel, ValidationError

import ai.client as client
import ai.service as service
from ai.client import AIServiceError
from ai.schemas import (
    ATTRIBUTE_KEYS,
    CLARIFICATION_UNSUPPORTED,
    SUPPORTED_CATEGORIES,
    SUPPORTED_PRODUCT_TYPES,
    MemoryCandidate,
    MemoryExtractionResponse,
    RankedOffer,
    RankingResponse,
    ReplanDecision,
    ShoppingExplanation,
    ShoppingIntent,
    detect_language,
    numbers_in,
    parse_money,
)

REMEMBER_SENTENCE = (
    "Remember that my shoe size is EU 43, I only want black shoes, "
    "and Adidas is my first choice if the price allows."
)
SHOP_SENTENCE = "Find running shoes for me under my budget."

PROFILE = {"preferred_language": "en"}
BUDGET = {"budget_type": "one_time", "amount": "2300.00", "spent_amount": "0.00", "remaining_amount": "2300.00", "currency": "EGP"}

MEM_SIZE = {"id": "mem-size", "memory_key": "footwear.size", "category": "footwear",
            "value": {"value": "43", "system": "EU"}, "constraint_type": "required"}
MEM_COLOR = {"id": "mem-color", "memory_key": "footwear.color", "category": "footwear",
             "value": {"value": "black"}, "constraint_type": "required"}
MEM_BRAND = {"id": "mem-brand", "memory_key": "footwear.preferred_brand", "category": "footwear",
             "value": {"value": "Adidas"}, "constraint_type": "preferred"}
MEMORIES = [MEM_SIZE, MEM_COLOR, MEM_BRAND]


# --------------------------------------------------------------------------
# fixtures / helpers
# --------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def _mock_env(monkeypatch):
    """Pytest never calls the live model (A.5)."""
    monkeypatch.setenv("AI_MOCK_MODE", "true")
    monkeypatch.setenv("ALLOW_ANY_CATEGORY", "false")
    monkeypatch.setenv("CATALOG_PROVIDER", "seed")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(client, "_client", None)


def _live(monkeypatch):
    monkeypatch.setenv("AI_MOCK_MODE", "false")


def _patch_provider(monkeypatch, handler):
    """Replace the model with ``handler(task, payload) -> dict | BaseModel``.
    Returns the list of task names that were called."""
    calls: list[str] = []

    async def fake(task, system, payload, schema, temperature=0.1):
        calls.append(task)
        data = handler(task, payload)
        return data if isinstance(data, BaseModel) else schema.model_validate(data)

    monkeypatch.setattr(client, "generate_structured", fake)
    return calls


def _forbid_provider(monkeypatch):
    async def boom(*args, **kwargs):
        raise AssertionError("the model must not be called here")

    monkeypatch.setattr(client, "generate_structured", boom)


async def _intent(message: str, budget=BUDGET) -> ShoppingIntent:
    return await service.parse_request(message, [], budget, PROFILE)


def _uuid(suffix: str) -> str:
    return f"00000000-0000-4000-8000-{suffix}"


# P1.13 seed data (offers 101-111) as candidate-offer dicts.
_STORES = {"a1": ("DemoMart", "60.00"), "a2": ("SportZone", "80.00"), "a3": ("RunnerHub", "50.00")}
_PRODUCTS = {"b1": ("Runfalcon 5", "Adidas"), "b2": ("Flyer Runner", "Puma"), "b3": ("520", "New Balance")}
_SEED_ROWS = [
    # id, product, store, price, size, system, colour, stock, active
    (101, "b1", "a1", "2490.00", "43", "EU", "black", "in_stock", True),
    (102, "b1", "a2", "2440.00", "43", "EU", "black", "in_stock", True),
    (103, "b2", "a2", "1990.00", "43", "EU", "black", "in_stock", True),
    (104, "b2", "a3", "2040.00", "43", "EU", "black", "in_stock", True),
    (105, "b3", "a3", "2025.00", "43", "EU", "black", "in_stock", True),
    (106, "b2", "a1", "1850.00", "43", "EU", "black", "out_of_stock", True),
    (107, "b3", "a1", "1900.00", "43", "EU", "black", "unknown", True),
    (108, "b2", "a2", "1700.00", "42", "EU", "black", "in_stock", True),
    (109, "b1", "a3", "1800.00", "43", "EU", "white", "in_stock", True),
    (110, "b2", "a3", "1990.00", "9", "US", "black", "in_stock", True),
    (111, "b2", "a2", "1500.00", "43", "EU", "black", "in_stock", False),
]


def _seed_offers() -> list[dict]:
    offers = []
    for num, prod, store, price, size, system, colour, stock, active in _SEED_ROWS:
        name, brand = _PRODUCTS[prod]
        store_name, fee = _STORES[store]
        total = Decimal(price) + Decimal(fee)
        offers.append(
            {
                "offer_id": _uuid(f"000000000{num}"), "product_id": _uuid(f"0000000000{prod}"),
                "product_name": name, "brand": brand, "category": "footwear", "product_type": "running_shoe",
                "store_id": _uuid(f"0000000000{store}"), "store_name": store_name, "is_simulated": True,
                "price": price, "currency": "EGP", "delivery_fee": fee, "total": f"{total:.2f}",
                "stock_status": stock, "variant": {"size": size, "size_system": system, "color": colour},
                "product_url": f"demo://{store_name.lower()}/{name.lower().replace(' ', '-')}",
                "active": active,
            }
        )
    return offers


SEED = _seed_offers()


def _offer(number: int, **extra) -> dict:
    found = next(o for o in SEED if o["offer_id"].endswith(str(number)))
    return {**found, **extra}


def _search(required: dict, brand: str | None = None) -> list[dict]:
    """Tiny stand-in for Backend's ``search_offers`` (case-insensitive)."""
    out = []
    for offer in SEED:
        if not offer["active"]:
            continue
        if brand and offer["brand"].casefold() != brand.casefold():
            continue
        if all(str(offer["variant"].get(k, "")).casefold() == str(v).casefold() for k, v in required.items()):
            out.append(offer)
    return out


def _cheapest_valid(offers: list[dict]) -> dict | None:
    valid = [o for o in offers if o["stock_status"] == "in_stock"]
    return min(valid, key=lambda o: (Decimal(o["total"]), o["offer_id"])) if valid else None


# ==========================================================================
# schemas
# ==========================================================================
def test_constants_match_contract():
    assert SUPPORTED_CATEGORIES == ("footwear",)
    assert SUPPORTED_PRODUCT_TYPES == ("running_shoe",)
    assert ATTRIBUTE_KEYS == ("size", "size_system", "color", "brand")


def test_every_schema_accepts_valid_objects():
    assert ShoppingIntent().intent_type == "shopping"
    assert ShoppingIntent(required_attributes={"color": "black"}, language="ar").language == "ar"
    for memory in (
        dict(memory_key="footwear.size", value={"value": "43", "system": "EU"}),
        dict(memory_key="footwear.color", value={"value": "white"}),
        dict(memory_key="footwear.preferred_brand", value={"value": "New Balance"}),
    ):
        assert MemoryCandidate(category="footwear", constraint_type="required", evidence_text="x y z", reason="r", **memory)
    assert RankedOffer(offer_id="a", relevance_score=0.5).relevance_score == 0.5
    assert ReplanDecision(should_replan=True, soft_preferences_to_relax=["brand"]).should_replan
    assert ShoppingExplanation(summary="ok").uncertainty is None


def test_every_schema_rejects_extra_fields():
    with pytest.raises(ValidationError):
        ShoppingIntent(surprise=1)
    with pytest.raises(ValidationError):
        MemoryCandidate(memory_key="footwear.color", category="footwear", value={"value": "black"},
                        constraint_type="required", evidence_text="black", reason="r", confidence=1)
    with pytest.raises(ValidationError):
        RankedOffer(offer_id="a", price="10.00")  # the AI never states prices
    with pytest.raises(ValidationError):
        ReplanDecision(extra=True)
    with pytest.raises(ValidationError):
        ShoppingExplanation(summary="s", total="2070.00")  # no price/total fields exist
    with pytest.raises(ValidationError):
        RankingResponse(rankings=[], note="x")
    with pytest.raises(ValidationError):
        MemoryExtractionResponse(candidates=[], note="x")


def test_every_schema_rejects_invalid_values():
    with pytest.raises(ValidationError):
        ShoppingIntent(intent_type="buy")
    with pytest.raises(ValidationError):
        ShoppingIntent(language="es")
    with pytest.raises(ValidationError):
        ShoppingIntent(remember_request="maybe")
    with pytest.raises(ValidationError):
        RankedOffer(offer_id="a", relevance_score="abc")
    with pytest.raises(ValidationError):
        RankedOffer(offer_id="", relevance_score=0.5)
    with pytest.raises(ValidationError):
        ShoppingExplanation()  # summary is required
    with pytest.raises(ValidationError):
        ReplanDecision(should_replan="yes please")


def test_ranked_offer_clamps_scores_to_0_1():
    assert RankedOffer(offer_id="a", relevance_score=1.7).relevance_score == 1.0
    assert RankedOffer(offer_id="a", relevance_score=-3).relevance_score == 0.0
    assert RankedOffer(offer_id="a", relevance_score="0.25").relevance_score == 0.25


def _candidate(**overrides):
    base = dict(memory_key="footwear.size", category="footwear", value={"value": "43", "system": "EU"},
                constraint_type="required", evidence_text="size is EU 43", reason="Helps")
    base.update(overrides)
    return MemoryCandidate(**base)


def test_memory_allowlist_rejects_everything_outside_the_three_entries():
    bad_cases = [
        dict(memory_key="footwear.material", value={"value": "mesh"}),            # unknown key
        dict(memory_key="footwear.size", category="clothing"),                     # unknown category
        dict(memory_key="footwear.preferred_brand", value={"value": "Nike"}),      # brand not in demo allowlist
        dict(memory_key="footwear.preferred_brand", value={"value": "adidas"}),    # wrong spelling
        dict(memory_key="footwear.color", value={"value": "grey"}),                # colour not allowed
        dict(memory_key="footwear.size", value={"value": "43", "system": "AU"}),   # size system not allowed
        dict(memory_key="footwear.size", value={"value": "43"}),                   # missing system
        dict(memory_key="footwear.size", value={"value": "4300", "system": "EU"}), # more than 3 digits
        dict(memory_key="footwear.size", value={"value": "4a", "system": "EU"}),   # not digits
        dict(memory_key="footwear.size", value={"value": "٤٣", "system": "EU"}),   # Arabic-Indic digits are not ASCII digits
        dict(memory_key="footwear.size", value={"value": 43, "system": "EU"}),     # wrong value type
        dict(memory_key="footwear.size", value={"value": "43", "system": "EU", "note": "x"}),  # extra value key
        dict(memory_key="footwear.color", value={"value": "black", "shade": "dark"}),
        dict(memory_key="footwear.color", value={"colour": "black"}),              # wrong value key
        dict(memory_key="footwear.size", constraint_type="optional"),              # bad constraint_type
        dict(memory_key="footwear.color", value={"value": "black"}, evidence_text=""),  # empty evidence
    ]
    for overrides in bad_cases:
        with pytest.raises(ValidationError):
            _candidate(**overrides)
    assert _candidate().memory_key == "footwear.size"


# ==========================================================================
# helpers: numbers, money, language
# ==========================================================================
def test_number_helpers():
    assert numbers_in("EGP 2,300.00 and ٢٠٧٠ and sizes 42,43") == [Decimal("2300.00"), Decimal("2070"), Decimal("42"), Decimal("43")]
    assert parse_money("2,000") == Decimal("2000.00")
    assert parse_money("1999.995") == Decimal("2000.00")  # ROUND_HALF_UP
    assert parse_money("0") is None and parse_money(None) is None and parse_money("no number") is None


def test_detect_language():
    assert detect_language("أريد حذاء جري أسود") == "ar"
    assert detect_language("Je veux des chaussures noires") == "fr"
    assert detect_language("Ich suche schwarze Laufschuhe") == "de"
    assert detect_language("黒いランニングシューズが欲しい") == "ja"
    assert detect_language("Find running shoes for me under my budget.") == "en"
    assert detect_language("I want mesh running shoes in size 43") == "en"  # 'mesh' is an English word


# ==========================================================================
# client: errors, repair retry, mock mode
# ==========================================================================
@pytest.mark.asyncio
async def test_malformed_json_raises_ai_service_error_after_one_repair(monkeypatch):
    _live(monkeypatch)
    prompts_seen: list[str] = []

    async def fake_call(system, prompt, temperature):
        prompts_seen.append(prompt)
        return "this is not json"

    monkeypatch.setattr(client, "_call_model", fake_call)
    with pytest.raises(AIServiceError, match="invalid_model_output"):
        await client.generate_structured("parse", "system", {"message": "hi"}, ShoppingIntent)
    assert len(prompts_seen) == 2  # exactly one repair retry
    assert "rejected by validation" in prompts_seen[1]


@pytest.mark.asyncio
async def test_schema_repair_retry_can_succeed(monkeypatch):
    _live(monkeypatch)
    replies = ['{"summary": 5, "bogus": true}', '```json\n{"summary": "Fixed"}\n```']

    async def fake_call(system, prompt, temperature):
        return replies.pop(0)

    monkeypatch.setattr(client, "_call_model", fake_call)
    result = await client.generate_structured("explain", "system", {}, ShoppingExplanation)
    assert result.summary == "Fixed" and not replies


@pytest.mark.asyncio
async def test_transport_errors_are_not_retried(monkeypatch):
    _live(monkeypatch)
    calls = []

    async def fake_call(system, prompt, temperature):
        calls.append(1)
        raise AIServiceError("rate_limited")

    monkeypatch.setattr(client, "_call_model", fake_call)
    with pytest.raises(AIServiceError, match="rate_limited"):
        await client.generate_structured("parse", "s", {}, ShoppingIntent)
    assert len(calls) == 1


def test_provider_errors_are_sanitised():
    class Boom(Exception):
        def __init__(self, code, text):
            super().__init__(text)
            self.code = code

    secret = "key=AIza-SECRET-123"
    assert str(client._map_provider_error(Boom(401, secret))) == "invalid_credentials"
    assert str(client._map_provider_error(Boom(403, secret))) == "invalid_credentials"
    assert str(client._map_provider_error(Boom(429, secret))) == "rate_limited"
    assert str(client._map_provider_error(Boom(400, "API key not valid"))) == "invalid_credentials"
    assert str(client._map_provider_error(Boom(503, secret))) == "provider_unavailable"
    assert str(client._map_provider_error(Boom(None, secret))) == "provider_error"
    assert "SECRET" not in str(client._map_provider_error(Boom(500, secret)))


def test_is_mock_mode_reads_the_environment(monkeypatch):
    for value in ("true", "TRUE", "1", "yes", "on"):
        monkeypatch.setenv("AI_MOCK_MODE", value)
        assert client.is_mock_mode() is True
    for value in ("false", "0", "", "no"):
        monkeypatch.setenv("AI_MOCK_MODE", value)
        assert client.is_mock_mode() is False
    monkeypatch.delenv("AI_MOCK_MODE")
    assert client.is_mock_mode() is False


@pytest.mark.asyncio
async def test_mock_mode_without_api_key_never_creates_a_gemini_client(monkeypatch):
    def forbidden():
        raise AssertionError("a Gemini client must not be created in mock mode")

    monkeypatch.setattr(client, "_get_client", forbidden)
    intent = await _intent(SHOP_SENTENCE)
    assert intent.product_type == "running_shoe"
    remember = await _intent(REMEMBER_SENTENCE)
    assert len(await service.extract_memories(REMEMBER_SENTENCE, remember)) == 3
    applied = await service.apply_memories(intent, MEMORIES)
    ranked = await service.rank_offers(applied, [_offer(102), _offer(103)])
    decision = await service.propose_replan(applied, {"relaxable_preferences": ["brand"]}, 1)
    explanation = await service.explain_result(applied, [], None, {}, [])
    assert ranked and decision.should_replan and explanation.summary
    assert client._client is None


@pytest.mark.asyncio
async def test_live_mode_without_key_is_a_controlled_error(monkeypatch):
    _live(monkeypatch)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(AIServiceError, match="missing_api_key"):
        await service.parse_request(SHOP_SENTENCE, [], None, PROFILE)
    assert client._client is None


@pytest.mark.asyncio
async def test_unknown_mock_task_is_a_controlled_error():
    with pytest.raises(AIServiceError, match="unknown_mock_task"):
        await client.generate_structured("nope", "s", {}, ShoppingIntent)


# --------------------------------------------------------------------------
# live path with a FAKE google-genai SDK (nothing leaves the process)
# --------------------------------------------------------------------------
def _install_fake_sdk(monkeypatch, behaviour):
    """Install a stand-in ``google.genai`` whose ``generate_content`` awaits
    ``behaviour()``. Returns a dict that records how the SDK was called."""
    seen = {"clients": 0}

    class Config:  # stands in for types.GenerateContentConfig
        def __init__(self, **kwargs):
            seen["config"] = kwargs

    class Models:
        async def generate_content(self, *, model, contents, config):
            seen.update(model=model, contents=contents)
            return await behaviour()

    class Client:
        def __init__(self, api_key):
            seen["clients"] += 1
            seen["api_key"] = api_key
            self.aio = pytypes.SimpleNamespace(models=Models())

    genai = pytypes.ModuleType("google.genai")
    genai.Client = Client
    genai.types = pytypes.SimpleNamespace(GenerateContentConfig=Config)
    google = pytypes.ModuleType("google")
    google.genai = genai
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.genai", genai)
    return seen


def _live_with_key(monkeypatch, **extra_env):
    monkeypatch.setenv("AI_MOCK_MODE", "false")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    for name, value in extra_env.items():
        monkeypatch.setenv(name, value)


@pytest.mark.asyncio
async def test_call_model_uses_the_documented_sdk_calls(monkeypatch):
    async def reply():
        return pytypes.SimpleNamespace(text='{"summary": "hi"}')

    seen = _install_fake_sdk(monkeypatch, reply)
    _live_with_key(monkeypatch, GEMINI_MODEL="some-model")
    assert await client._call_model("SYSTEM", "PROMPT", 0.3) == '{"summary": "hi"}'
    await client._call_model("SYSTEM", "PROMPT", 0.3)
    assert seen["clients"] == 1  # the client is created once and cached
    assert seen["api_key"] == "test-key-not-real" and seen["model"] == "some-model" and seen["contents"] == "PROMPT"
    assert seen["config"] == {"system_instruction": "SYSTEM", "temperature": 0.3, "response_mime_type": "application/json"}
    assert "thinking_config" not in seen["config"]  # A.3: never set thinking options


@pytest.mark.asyncio
async def test_live_parse_request_end_to_end_with_a_fake_sdk(monkeypatch):
    answer = json.dumps({"intent_type": "shopping", "language": "en", "summary": "x", "category": "footwear",
                         "product_type": "running_shoe", "required_attributes": {"Color": "Black"}})

    async def reply():
        return pytypes.SimpleNamespace(text=answer)

    seen = _install_fake_sdk(monkeypatch, reply)
    _live_with_key(monkeypatch)
    intent = await service.parse_request("show me black running shoes", [], None, PROFILE)
    assert intent.required_attributes == {"color": "black"}
    assert seen["contents"].startswith("Return only JSON matching this schema:\n")
    assert "\n\nInput:\n" in seen["contents"] and "show me black running shoes" in seen["contents"]


@pytest.mark.asyncio
async def test_call_model_timeout_and_provider_failures_are_sanitised(monkeypatch):
    async def slow():
        await asyncio.sleep(1)

    _install_fake_sdk(monkeypatch, slow)
    _live_with_key(monkeypatch, GEMINI_TIMEOUT_SECONDS="0.01")
    with pytest.raises(AIServiceError, match="^timeout$"):
        await client._call_model("s", "p", 0.1)

    class QuotaError(Exception):
        code = 429

    async def quota():
        raise QuotaError("quota exceeded for key AIza-SECRET")

    _install_fake_sdk(monkeypatch, quota)
    monkeypatch.setattr(client, "_client", None)
    with pytest.raises(AIServiceError, match="^rate_limited$") as excinfo:
        await client._call_model("s", "p", 0.1)
    assert "SECRET" not in str(excinfo.value) and excinfo.value.__cause__ is None

    async def blocked():
        return pytypes.SimpleNamespace(text=None)

    _install_fake_sdk(monkeypatch, blocked)
    monkeypatch.setattr(client, "_client", None)
    with pytest.raises(AIServiceError, match="^empty_response$"):
        await client._call_model("s", "p", 0.1)


@pytest.mark.asyncio
async def test_missing_sdk_is_a_controlled_error(monkeypatch):
    _live_with_key(monkeypatch)
    monkeypatch.setitem(sys.modules, "google", None)  # makes "import google" raise ImportError
    with pytest.raises(AIServiceError, match="^sdk_not_installed$"):
        await client._call_model("s", "p", 0.1)


# ==========================================================================
# looks_sensitive
# ==========================================================================
def test_looks_sensitive():
    assert service.looks_sensitive("43") is False
    assert service.looks_sensitive("my shoe size is EU 43") is False
    assert service.looks_sensitive("call me on 01012345678") is False  # 11 digits is not card-like
    assert service.looks_sensitive("4111 1111 1111 1111") is True
    assert service.looks_sensitive("4111-1111-1111-1111") is True
    assert service.looks_sensitive("٤١١١ ١١١١ ١١١١ ١١١١") is True  # Arabic-Indic digits
    for text in ("my cvv is 123", "CVC", "my password is hunter2", "passcode", "PIN code 1234",
                 "api key", "api_key=abc", "the secret", "access token", "IBAN EG12", "my SSN", "social security"):
        assert service.looks_sensitive(text) is True, text
    for text in ("كلمة المرور هي", "الرقم السري", "رقم البطاقة"):
        assert service.looks_sensitive(text) is True, text
    assert service.looks_sensitive("") is False and service.looks_sensitive(None) is False


# ==========================================================================
# parse_request
# ==========================================================================
@pytest.mark.asyncio
async def test_parse_plain_shopping_request_has_no_explicit_budget():
    intent = await _intent(SHOP_SENTENCE)  # remaining budget is 2300.00 but must NOT leak into the intent
    assert intent.intent_type == "shopping" and intent.language == "en"
    assert intent.category == "footwear" and intent.product_type == "running_shoe"
    assert intent.required_attributes == {} and intent.preferred_attributes == {}
    assert intent.explicit_budget is None and intent.applied_memory_ids == []
    assert intent.clarification_question is None and intent.remember_request is False


@pytest.mark.asyncio
async def test_parse_colour_size_exclusion_and_explicit_budget():
    intent = await _intent("Show me white running shoes in size 42, I prefer Adidas but not Puma, under 2,000 EGP")
    assert intent.required_attributes == {"color": "white", "size": "42"}  # no size_system inferred
    assert intent.preferred_attributes == {"brand": "Adidas"}
    assert intent.excluded_attributes == {"brand": ["Puma"]}
    assert intent.explicit_budget == "2000.00"
    assert intent.summary == "White size 42 running shoes; Adidas preferred; no Puma; budget EGP 2000.00"


@pytest.mark.asyncio
async def test_parse_stated_size_system_is_kept():
    intent = await _intent("running shoes size EU 44 black")
    assert intent.required_attributes == {"size": "44", "size_system": "eu", "color": "black"}


@pytest.mark.asyncio
async def test_parse_arabic_message_sets_language_ar():
    intent = await _intent("أريد حذاء جري أسود مقاس ٤٣ بسعر أقل من ٢٠٠٠ جنيه")
    assert intent.language == "ar"
    assert intent.required_attributes == {"color": "black", "size": "43"}
    assert intent.explicit_budget == "2000.00"


@pytest.mark.asyncio
async def test_parse_french_message_sets_language_fr():
    intent = await _intent("Je veux des chaussures de course")
    assert intent.language == "fr"
    assert intent.intent_type == "shopping" and intent.product_type == "running_shoe"
    assert intent.clarification_question is None


@pytest.mark.asyncio
async def test_parse_unsupported_product_asks_for_clarification():
    intent = await _intent("I want a laptop under 20000")
    assert intent.clarification_question == CLARIFICATION_UNSUPPORTED
    assert intent.product_type is None


@pytest.mark.asyncio
async def test_parse_remember_sentence_is_a_remember_intent():
    intent = await _intent(REMEMBER_SENTENCE)
    assert intent.intent_type == "remember" and intent.remember_request is True
    assert intent.summary == "Remember shopping preferences"  # no shopping part -> no "send separately" note
    assert intent.clarification_question is None


@pytest.mark.asyncio
async def test_parse_remember_and_shop_is_remember_only_with_a_note():  # decision A10
    intent = await _intent("Remember that my size is EU 43 and find running shoes for me")
    assert intent.intent_type == "remember" and intent.remember_request is True
    assert "separate message" in intent.summary


@pytest.mark.asyncio
async def test_parse_post_validation_cleans_the_model_output(monkeypatch):
    dirty = ShoppingIntent(
        intent_type="shopping", language="en", summary="whatever the model wrote",
        category="Footwear", product_type="Running Shoes",
        required_attributes={"Color": " BLACK ", "weight": "10", "brand": "adidas"},
        preferred_attributes={"brand": "puma", "size": "43"},
        excluded_attributes={"Brand": ["nike", "NIKE"], "material": ["mesh"]},
        explicit_budget="2300.00", applied_memory_ids=["made-up"],
    )
    _patch_provider(monkeypatch, lambda task, payload: dirty)
    intent = await service.parse_request("Show me black Adidas running shoes", [], BUDGET, PROFILE)
    assert intent.required_attributes == {"color": "black", "brand": "Adidas"}  # weight dropped, values lower-cased, brand spelled
    assert intent.preferred_attributes == {"size": "43"}  # brand already required -> not duplicated as preferred
    assert intent.excluded_attributes == {"brand": ["Nike"]}  # unknown key dropped, duplicates removed
    assert intent.explicit_budget is None  # 2300.00 is not stated in the message
    assert intent.applied_memory_ids == []
    assert intent.category == "footwear" and intent.product_type == "running_shoe"
    assert intent.summary == "Black Adidas running shoes; size 43 preferred; no Nike"


@pytest.mark.asyncio
async def test_parse_explicit_budget_must_be_grounded_and_positive(monkeypatch):
    for model_value, message, expected in (
        ("2000", "running shoes under 2000 EGP", "2000.00"),
        ("1500.456", "running shoes under 1500.456", "1500.46"),
        ("0", "running shoes under 0", None),
        ("-5", "running shoes under 5", None),
        ("lots", "running shoes", None),
        ("2300.00", "running shoes under my budget", None),
    ):
        _patch_provider(monkeypatch, lambda task, payload, v=model_value: ShoppingIntent(
            category="footwear", product_type="running_shoe", explicit_budget=v))
        intent = await service.parse_request(message, [], BUDGET, PROFILE)
        assert intent.explicit_budget == expected, (model_value, message)


@pytest.mark.asyncio
async def test_parse_language_is_decided_by_the_message(monkeypatch):
    _patch_provider(monkeypatch, lambda task, payload: ShoppingIntent(language="en", category="footwear", product_type="running_shoe"))
    assert (await service.parse_request("عايز جزمة جري", [], None, PROFILE)).language == "ar"
    _patch_provider(monkeypatch, lambda task, payload: ShoppingIntent(language="ar", category="footwear", product_type="running_shoe"))
    assert (await service.parse_request("Find running shoes", [], None, PROFILE)).language == "en"
    _patch_provider(monkeypatch, lambda task, payload: ShoppingIntent(language="fr", category="footwear", product_type="running_shoe"))
    assert (await service.parse_request("Find running shoes", [], None, PROFILE)).language == "fr"


@pytest.mark.asyncio
async def test_parse_sends_only_the_expected_payload(monkeypatch):
    seen = {}

    def handler(task, payload):
        seen.update(payload)
        return ShoppingIntent(category="footwear", product_type="running_shoe")

    _patch_provider(monkeypatch, handler)
    history = [{"role": "user", "content": f"m{i}", "secret": "x"} for i in range(15)]
    await service.parse_request("  Find   running shoes  ", history, BUDGET, {"preferred_language": "ar", "email": "a@b.c"})
    assert set(seen) == {"message", "recent_messages", "budget", "profile"}
    assert seen["message"] == "Find running shoes"
    assert len(seen["recent_messages"]) == 10 and set(seen["recent_messages"][0]) == {"role", "content"}
    assert seen["budget"] == {"budget_type": "one_time", "remaining_amount": "2300.00", "currency": "EGP"}
    assert seen["profile"] == {"preferred_language": "ar"}


@pytest.mark.asyncio
async def test_parse_rejects_an_empty_message():
    with pytest.raises(AIServiceError, match="empty_message"):
        await service.parse_request("   ", [], None, PROFILE)


# ==========================================================================
# extract_memories
# ==========================================================================
@pytest.mark.asyncio
async def test_conversation_a_yields_the_three_expected_candidates():
    intent = await _intent(REMEMBER_SENTENCE)
    candidates = await service.extract_memories(REMEMBER_SENTENCE, intent)
    by_key = {c.memory_key: c for c in candidates}
    assert set(by_key) == {"footwear.size", "footwear.color", "footwear.preferred_brand"} and len(candidates) == 3

    assert by_key["footwear.size"].value == {"value": "43", "system": "EU"}
    assert by_key["footwear.size"].constraint_type == "required"
    assert by_key["footwear.size"].evidence_text == "my shoe size is EU 43"
    assert by_key["footwear.color"].value == {"value": "black"}
    assert by_key["footwear.color"].constraint_type == "required"
    assert by_key["footwear.preferred_brand"].value == {"value": "Adidas"}
    assert by_key["footwear.preferred_brand"].constraint_type == "preferred"
    for candidate in candidates:  # grounding: evidence is a substring of the message
        assert candidate.category == "footwear"
        assert candidate.evidence_text.casefold() in REMEMBER_SENTENCE.casefold()
        assert candidate.reason


@pytest.mark.asyncio
async def test_no_explicit_remember_wording_means_no_proposals(monkeypatch):
    message = "I normally wear 43"
    intent = await _intent(message)
    assert intent.intent_type == "shopping"  # not consent
    _forbid_provider(monkeypatch)  # must return [] without calling the model
    assert await service.extract_memories(message, intent) == []
    forced = ShoppingIntent(intent_type="remember", remember_request=True)  # flag set, wording absent
    assert await service.extract_memories(message, forced) == []


@pytest.mark.asyncio
async def test_extract_makes_no_model_call_unless_intent_is_remember(monkeypatch):
    _forbid_provider(monkeypatch)
    shopping = ShoppingIntent(category="footwear", product_type="running_shoe")
    assert await service.extract_memories(REMEMBER_SENTENCE, shopping) == []


@pytest.mark.asyncio
async def test_sensitive_messages_yield_nothing_and_never_reach_the_model(monkeypatch):
    _forbid_provider(monkeypatch)
    intent = ShoppingIntent(intent_type="remember", remember_request=True)
    for message in (
        "Remember my card number is 4111 1111 1111 1111",
        "Remember that my password is hunter2",
        "Remember my size is EU 43 and my cvv is 123",
    ):
        assert await service.extract_memories(message, intent) == []


@pytest.mark.asyncio
async def test_unsupported_preferences_are_not_proposed():
    for message in ("Remember that I like Nike", "Remember that I want grey shoes", "Remember my size is 43"):
        intent = await _intent(message)
        assert await service.extract_memories(message, intent) == [], message  # Nike/grey not allowed; size needs a stated system


@pytest.mark.asyncio
async def test_extract_post_filters_reject_bad_model_candidates(monkeypatch):
    message = "Remember that my shoe size is EU 43 and I like Nike. My password is not for sale."
    good_size = {"memory_key": "footwear.size", "category": "footwear", "value": {"value": "43", "system": "eu"},
                 "constraint_type": "Required", "evidence_text": "my shoe size is  EU 43", "reason": "Right size", "confidence": 0.9}
    candidates = [
        good_size,                                                                                  # kept (case/space/extra field tolerated)
        {**good_size, "value": {"value": "44", "system": "EU"}},                                    # duplicate memory_key
        {"memory_key": "footwear.preferred_brand", "category": "footwear", "value": {"value": "Nike"},
         "constraint_type": "preferred", "evidence_text": "I like Nike", "reason": "Likes it"},      # Nike is not allowed
        {"memory_key": "footwear.color", "category": "footwear", "value": {"value": "black"},
         "constraint_type": "required", "evidence_text": "I only want black", "reason": "x"},        # not grounded in the message
        {"memory_key": "footwear.color", "category": "footwear", "value": {"value": "white"},
         "constraint_type": "required", "evidence_text": "I like Nike", "reason": "my password is x"},  # sensitive reason
        {"memory_key": "footwear.size", "category": "footwear", "value": {"value": 43, "system": "EU"},
         "constraint_type": "required", "evidence_text": "EU 43", "reason": "x"},                    # wrong value type
        {"memory_key": "footwear.address", "category": "footwear", "value": {"value": "Cairo"},
         "constraint_type": "required", "evidence_text": "Remember", "reason": "x"},                 # unknown key
    ]
    _patch_provider(monkeypatch, lambda task, payload: {"candidates": candidates})
    # the message contains "password" so the sensitive gate would stop it; use a clean message for the filters
    clean = "Remember that my shoe size is EU 43 and I like Nike."
    intent = ShoppingIntent(intent_type="remember", remember_request=True)
    result = await service.extract_memories(clean, intent)
    assert [c.memory_key for c in result] == ["footwear.size"]
    assert result[0].value == {"value": "43", "system": "EU"} and result[0].constraint_type == "required"
    # and the sensitive message itself is stopped before the model is called
    _forbid_provider(monkeypatch)
    assert await service.extract_memories(message, intent) == []


# ==========================================================================
# apply_memories
# ==========================================================================
@pytest.mark.asyncio
async def test_conversation_b_applies_the_three_memories_with_correct_placement():
    intent = await _intent(SHOP_SENTENCE)
    applied = await service.apply_memories(intent, MEMORIES)
    assert applied.required_attributes == {"size": "43", "size_system": "eu", "color": "black"}
    assert applied.preferred_attributes == {"brand": "Adidas"}
    assert sorted(applied.applied_memory_ids) == ["mem-brand", "mem-color", "mem-size"]
    assert len(applied.applied_memory_ids) == 3
    assert applied.summary == "Black EU 43 running shoes; Adidas preferred"  # becomes result.intent_summary


@pytest.mark.asyncio
async def test_current_colour_beats_the_colour_memory():
    intent = await _intent("show white shoes")
    applied = await service.apply_memories(intent, MEMORIES)
    assert applied.required_attributes["color"] == "white"
    assert applied.required_attributes["size"] == "43" and applied.required_attributes["size_system"] == "eu"
    assert applied.preferred_attributes == {"brand": "Adidas"}
    assert "mem-color" not in applied.applied_memory_ids
    assert sorted(applied.applied_memory_ids) == ["mem-brand", "mem-size"]


@pytest.mark.asyncio
async def test_current_size_beats_the_whole_size_memory_and_no_system_is_inferred():
    intent = await _intent("running shoes size 42")
    applied = await service.apply_memories(intent, MEMORIES)
    assert applied.required_attributes == {"size": "42", "color": "black"}  # no size_system at all
    assert "mem-size" not in applied.applied_memory_ids
    assert sorted(applied.applied_memory_ids) == ["mem-brand", "mem-color"]


@pytest.mark.asyncio
async def test_a_memory_excluded_by_the_current_message_is_not_applied():
    intent = await _intent("running shoes, no Adidas please")
    assert intent.excluded_attributes == {"brand": ["Adidas"]}
    applied = await service.apply_memories(intent, MEMORIES)
    assert "brand" not in applied.preferred_attributes and "mem-brand" not in applied.applied_memory_ids


@pytest.mark.asyncio
async def test_no_memories_returns_the_intent_unchanged_without_a_call(monkeypatch):
    _forbid_provider(monkeypatch)
    intent = ShoppingIntent(category="footwear", product_type="running_shoe", summary="Running shoes")
    assert await service.apply_memories(intent, []) is intent
    invalid = [{"id": "x", "memory_key": "footwear.size", "category": "footwear",
                "value": {"value": "43", "system": "AU"}, "constraint_type": "required"}]
    assert await service.apply_memories(intent, invalid) is intent  # invalid memories are never applied


@pytest.mark.asyncio
async def test_unknown_applied_id_makes_the_guard_fall_back_to_the_deterministic_merge(monkeypatch):
    base = ShoppingIntent(category="footwear", product_type="running_shoe", summary="Running shoes")
    liar = base.model_copy(update={
        "required_attributes": {"size": "43", "size_system": "eu", "color": "black"},
        "preferred_attributes": {"brand": "Adidas"},
        "applied_memory_ids": ["mem-size", "mem-color", "mem-brand", "memory-that-does-not-exist"],
    })
    calls = _patch_provider(monkeypatch, lambda task, payload: liar)
    applied = await service.apply_memories(base, MEMORIES)
    assert calls == ["apply_memory"]
    assert sorted(applied.applied_memory_ids) == ["mem-brand", "mem-color", "mem-size"]  # fallback result
    assert "memory-that-does-not-exist" not in applied.applied_memory_ids


@pytest.mark.asyncio
async def test_guard_rejects_changed_explicit_values_and_invented_attributes(monkeypatch):
    base = ShoppingIntent(category="footwear", product_type="running_shoe", summary="x",
                          required_attributes={"color": "white"})
    expected_required = {"color": "white", "size": "43", "size_system": "eu"}

    tampered_cases = [
        # the model overwrote the explicit colour with the remembered one
        base.model_copy(update={"required_attributes": {"color": "black", "size": "43", "size_system": "eu"},
                                "preferred_attributes": {"brand": "Adidas"},
                                "applied_memory_ids": ["mem-size", "mem-color", "mem-brand"]}),
        # the model invented an attribute no memory supports
        base.model_copy(update={"required_attributes": {**expected_required, "brand": "Puma"},
                                "preferred_attributes": {"brand": "Adidas"},
                                "applied_memory_ids": ["mem-size", "mem-brand"]}),
        # the model put the preferred brand in the required bucket
        base.model_copy(update={"required_attributes": {**expected_required, "brand": "Adidas"},
                                "applied_memory_ids": ["mem-size", "mem-brand"]}),
        # the model skipped a memory that should have been applied
        base.model_copy(update={"required_attributes": expected_required, "applied_memory_ids": ["mem-size"]}),
    ]
    for tampered in tampered_cases:
        _patch_provider(monkeypatch, lambda task, payload, t=tampered: t)
        applied = await service.apply_memories(base, MEMORIES)
        assert applied.required_attributes == expected_required
        assert applied.preferred_attributes == {"brand": "Adidas"}
        assert sorted(applied.applied_memory_ids) == ["mem-brand", "mem-size"]


@pytest.mark.asyncio
async def test_a_failing_model_call_falls_back_to_the_deterministic_merge(monkeypatch):
    def handler(task, payload):
        raise AIServiceError("timeout")

    _patch_provider(monkeypatch, handler)
    intent = ShoppingIntent(category="footwear", product_type="running_shoe", summary="Running shoes")
    applied = await service.apply_memories(intent, MEMORIES)
    assert applied.required_attributes == {"size": "43", "size_system": "eu", "color": "black"}
    assert len(applied.applied_memory_ids) == 3


@pytest.mark.asyncio
async def test_memory_ids_can_be_uuid_objects(monkeypatch):
    import uuid

    memory_id = uuid.uuid4()
    memory = {**MEM_COLOR, "id": memory_id}
    applied = await service.apply_memories(ShoppingIntent(category="footwear", product_type="running_shoe"), [memory])
    assert applied.applied_memory_ids == [str(memory_id)]


# ==========================================================================
# rank_offers
# ==========================================================================
@pytest.mark.asyncio
async def test_rank_offers_single_offer_needs_no_call(monkeypatch):
    _forbid_provider(monkeypatch)
    intent = ShoppingIntent(category="footwear", product_type="running_shoe")
    result = await service.rank_offers(intent, [_offer(103)])
    assert result == [RankedOffer(offer_id=_offer(103)["offer_id"], relevance_score=1.0, reason="Only candidate")]
    assert await service.rank_offers(intent, []) == []
    assert await service.rank_offers(intent, [_offer(103), _offer(103)]) == result  # duplicates collapse to one candidate


@pytest.mark.asyncio
async def test_rank_offers_drops_unknown_ids_duplicates_and_clamps_scores(monkeypatch):
    a, b = _offer(101)["offer_id"], _offer(102)["offer_id"]
    answer = RankingResponse(rankings=[
        RankedOffer(offer_id="not-in-the-input", relevance_score=0.99),
        RankedOffer(offer_id=a, relevance_score=7, reason="  great   fit "),
        RankedOffer(offer_id=a, relevance_score=0.1),  # duplicate
        RankedOffer(offer_id=b, relevance_score=-2),
    ])
    calls = _patch_provider(monkeypatch, lambda task, payload: answer)
    intent = ShoppingIntent(category="footwear", product_type="running_shoe")
    result = await service.rank_offers(intent, [_offer(101), _offer(102)])
    assert calls == ["rank"]
    assert [r.offer_id for r in result] == [a, b]
    assert [r.relevance_score for r in result] == [1.0, 0.0]
    assert result[0].reason == "great fit"
    assert all(r.offer_id in {a, b} for r in result)


@pytest.mark.asyncio
async def test_rank_offers_payload_has_no_internal_noise(monkeypatch):
    seen = {}

    def handler(task, payload):
        seen.update(payload)
        return {"rankings": []}

    _patch_provider(monkeypatch, handler)
    await service.rank_offers(ShoppingIntent(), [_offer(101), _offer(102)])
    assert set(seen["offers"][0]) <= {"offer_id", "product_name", "brand", "store_name", "price", "delivery_fee",
                                      "total", "currency", "variant", "stock_status", "search_pass"}
    assert "product_url" not in seen["offers"][0]


@pytest.mark.asyncio
async def test_mock_rank_scores_preferred_brand_0_9_else_0_6():
    intent = ShoppingIntent(category="footwear", product_type="running_shoe",
                            required_attributes={"size": "43", "size_system": "eu", "color": "black"},
                            preferred_attributes={"brand": "Adidas"})
    result = await service.rank_offers(intent, [_offer(103, search_pass=1), _offer(102, search_pass=1)])
    scores = {r.offer_id: r.relevance_score for r in result}
    assert scores == {_offer(102)["offer_id"]: 0.9, _offer(103)["offer_id"]: 0.6}
    assert result[0].offer_id == _offer(102)["offer_id"]
    assert result[0].reason == "Preferred brand, exact size and colour"

    relaxed = ShoppingIntent(category="footwear", product_type="running_shoe",
                             required_attributes={"size": "43", "size_system": "eu", "color": "black"})
    result = await service.rank_offers(relaxed, [_offer(103, search_pass=2), _offer(104, search_pass=2)])
    assert {r.relevance_score for r in result} == {0.6}
    assert result[0].reason == "Exact size and colour; brand relaxed"


# ==========================================================================
# propose_replan
# ==========================================================================
OPTIMIZER_RESULT = {"is_feasible": False, "budget_limit": "2300.00", "cheapest_total": "2520.00", "shortfall": "220.00",
                    "valid_offer_count": 2, "searched_with": {"brand": "Adidas"}, "relaxable_preferences": ["brand"]}


def _applied_intent() -> ShoppingIntent:
    return ShoppingIntent(category="footwear", product_type="running_shoe", summary="Black EU 43 running shoes; Adidas preferred",
                          required_attributes={"size": "43", "size_system": "eu", "color": "black"},
                          preferred_attributes={"brand": "Adidas"})


@pytest.mark.asyncio
async def test_replan_relaxes_only_brand_and_keeps_hard_constraints():
    intent = _applied_intent()
    decision = await service.propose_replan(intent, OPTIMIZER_RESULT, 1)
    assert decision.should_replan is True
    assert decision.soft_preferences_to_relax == ["brand"]
    assert decision.preserved_hard_constraints == {"size": "43", "size_system": "eu", "color": "black"}
    assert decision.reason == "Preferred-brand offers exceed the budget after delivery."
    assert "size" not in decision.soft_preferences_to_relax and "color" not in decision.soft_preferences_to_relax


@pytest.mark.asyncio
async def test_replan_refuses_a_size_request_from_the_model(monkeypatch):
    liar = ReplanDecision(should_replan=True, soft_preferences_to_relax=["size"], reason="Cheaper without the size",
                          preserved_hard_constraints={"size": "999"})
    _patch_provider(monkeypatch, lambda task, payload: liar)
    decision = await service.propose_replan(_applied_intent(), OPTIMIZER_RESULT, 1)
    assert decision.should_replan is False and decision.soft_preferences_to_relax == []
    assert decision.preserved_hard_constraints == {"size": "43", "size_system": "eu", "color": "black"}  # from the intent, not the model


@pytest.mark.asyncio
async def test_replan_removes_keys_outside_relaxable_but_keeps_valid_ones(monkeypatch):
    mixed = ReplanDecision(should_replan=True, soft_preferences_to_relax=["color", "brand: Adidas", "size"], reason="r",
                           search_adjustment="Search all brands")
    _patch_provider(monkeypatch, lambda task, payload: mixed)
    decision = await service.propose_replan(_applied_intent(), OPTIMIZER_RESULT, 1)
    assert decision.should_replan is True and decision.soft_preferences_to_relax == ["brand"]
    assert decision.search_adjustment == "Search all brands"


@pytest.mark.asyncio
async def test_replan_empty_relaxable_means_no_replan_and_no_call(monkeypatch):
    _forbid_provider(monkeypatch)
    intent = _applied_intent()
    for relaxable in ([], None):
        decision = await service.propose_replan(intent, {**OPTIMIZER_RESULT, "relaxable_preferences": relaxable}, 1)
        assert decision.should_replan is False and decision.soft_preferences_to_relax == []
    required_only = await service.propose_replan(intent, {**OPTIMIZER_RESULT, "relaxable_preferences": ["color", "size"]}, 1)
    assert required_only.should_replan is False  # a required key is never relaxable
    assert (await service.propose_replan(intent, OPTIMIZER_RESULT, 3)).should_replan is False  # at most two replans
    assert (await service.propose_replan(intent, {}, 1)).should_replan is False


@pytest.mark.asyncio
async def test_replan_false_from_the_model_is_respected(monkeypatch):
    _patch_provider(monkeypatch, lambda task, payload: ReplanDecision(should_replan=False, soft_preferences_to_relax=["brand"], reason=""))
    decision = await service.propose_replan(_applied_intent(), OPTIMIZER_RESULT, 1)
    assert decision.should_replan is False and decision.soft_preferences_to_relax == []
    assert decision.reason == "No safe replan available."


# ==========================================================================
# explain_result
# ==========================================================================
MEMORY_LABELS = [
    {"id": "m1", "memory_key": "footwear.size", "label": "EU 43", "constraint_type": "required"},
    {"id": "m2", "memory_key": "footwear.color", "label": "Black", "constraint_type": "required"},
    {"id": "m3", "memory_key": "footwear.preferred_brand", "label": "Adidas preferred", "constraint_type": "preferred"},
]
TOTALS = {"item_subtotal": "1990.00", "delivery_total": "80.00", "grand_total": "2070.00", "budget_limit": "2300.00",
          "shortfall": None, "is_feasible": True, "currency": "EGP"}
REPLAN_LOG = [{"attempt": 1, "relaxed_preferences": ["brand: Adidas"], "reason": "Preferred-brand offers exceed the budget after delivery."}]


async def _explain(**overrides):
    args = dict(intent=_applied_intent(), applied_memories=MEMORY_LABELS, selected_offer=_offer(103),
                verified_totals=TOTALS, replan_log=REPLAN_LOG)
    args.update(overrides)
    return await service.explain_result(args["intent"], args["applied_memories"], args["selected_offer"],
                                        args["verified_totals"], args["replan_log"])


@pytest.mark.asyncio
async def test_mock_explanation_matches_the_demo_story_and_invents_no_numbers():
    result = await _explain()
    assert result.summary == "Adidas was over budget after delivery, so I relaxed only the brand preference."
    assert result.selected_offer_reason == "Cheapest valid black EU 43 option within your budget."
    assert result.memory_used == ["EU 43", "Black", "Adidas preferred"]
    assert result.relaxed_preferences == ["brand: Adidas"]
    assert result.uncertainty is None


@pytest.mark.asyncio
async def test_mock_explanation_for_no_replan_infeasible_and_no_offer():
    plain = await _explain(replan_log=[])
    assert plain.summary == "I found Flyer Runner at SportZone, which fits your budget." and plain.relaxed_preferences == []

    over = {**TOTALS, "grand_total": "2520.00", "shortfall": "220.00", "is_feasible": False}
    infeasible = await _explain(selected_offer=_offer(102), verified_totals=over, replan_log=[])
    assert "over your budget by EGP 220.00" in infeasible.summary
    # every number comes from the facts: "Runfalcon 5", the shortfall and the size
    assert set(numbers_in(infeasible.summary + infeasible.selected_offer_reason)) == {Decimal("5"), Decimal("220.00"), Decimal("43")}

    nothing = await _explain(selected_offer=None, verified_totals={"is_feasible": False}, replan_log=[])
    assert nothing.summary == "No valid offer was found for your request."


@pytest.mark.asyncio
async def test_explanation_with_an_invented_number_is_regenerated_then_raises(monkeypatch):
    payloads = []

    def handler(task, payload):
        payloads.append(payload)
        return {"summary": "The best option costs EGP 1500 in total.", "selected_offer_reason": "Cheapest valid option."}

    calls = _patch_provider(monkeypatch, handler)
    with pytest.raises(AIServiceError, match="explanation_not_grounded"):
        await _explain()
    assert calls == ["explain", "explain"]  # one call + one regeneration
    assert "previous_error" not in payloads[0] and "1500" in payloads[1]["previous_error"]


@pytest.mark.asyncio
async def test_explanation_recovers_when_the_regeneration_is_grounded(monkeypatch):
    answers = [
        {"summary": "It costs EGP 1500.", "selected_offer_reason": "Cheapest."},
        {"summary": "Total EGP 2070.00 including delivery.", "selected_offer_reason": "Cheapest valid option.",
         "memory_used": ["made up"], "relaxed_preferences": ["colour: black"], "uncertainty": "  Demo prices only  "},
    ]
    calls = _patch_provider(monkeypatch, lambda task, payload: answers.pop(0))
    result = await _explain()
    assert len(calls) == 2
    assert result.summary == "Total EGP 2070.00 including delivery."
    assert result.memory_used == ["EU 43", "Black", "Adidas preferred"]  # copied from the facts, never from the model
    assert result.relaxed_preferences == ["brand: Adidas"]
    assert result.uncertainty == "Demo prices only"


@pytest.mark.asyncio
async def test_numeric_guard_normalises_arabic_digits_and_formats(monkeypatch):
    intent = _applied_intent().model_copy(update={"language": "ar"})
    seen = {}

    def handler(task, payload):
        seen.update(payload)
        return {"summary": "السعر الإجمالي ٢٠٧٠.٠٠ جنيه شامل التوصيل ٨٠ جنيه", "selected_offer_reason": "أرخص خيار متاح بمقاس 43"}

    _patch_provider(monkeypatch, handler)
    result = await _explain(intent=intent)
    assert "٢٠٧٠" in result.summary  # 2070.00 and 80 (== 80.00) are both grounded in the facts
    assert seen["language"] == "ar"


@pytest.mark.asyncio
async def test_explanation_facts_exclude_ids_and_urls(monkeypatch):
    seen = {}

    def handler(task, payload):
        seen.update(payload)
        return {"summary": "Fine.", "selected_offer_reason": "Fine."}

    _patch_provider(monkeypatch, handler)
    await _explain()
    dumped = json.dumps(seen["facts"])
    assert "offer_id" not in dumped and "demo://" not in dumped and "00000000-0000" not in dumped
    assert seen["language"] == "en"


@pytest.mark.asyncio
async def test_empty_explanation_is_not_accepted(monkeypatch):
    _patch_provider(monkeypatch, lambda task, payload: {"summary": "   ", "selected_offer_reason": ""})
    with pytest.raises(AIServiceError, match="explanation_not_grounded"):
        await _explain()


# ==========================================================================
# the whole demo story through the AI layer only (P1.13 expected outcomes)
# ==========================================================================
@pytest.mark.asyncio
async def test_demo_story_through_the_ai_layer():
    # Conversation A: remember -> three pending proposals (the user accepts them -> active memories)
    remember_intent = await _intent(REMEMBER_SENTENCE)
    assert len(await service.extract_memories(REMEMBER_SENTENCE, remember_intent)) == 3

    # Conversation B: a NEW conversation, only approved memories are supplied
    intent = await service.apply_memories(await _intent(SHOP_SENTENCE), MEMORIES)
    required = intent.required_attributes
    brand = intent.preferred_attributes["brand"]

    # pass 1: preferred brand only -> offers 101 and 102, cheapest total 2520.00, shortfall 220.00
    pass1 = _search(required, brand=brand)
    assert [o["offer_id"][-3:] for o in pass1] == ["101", "102"]
    cheapest = _cheapest_valid(pass1)
    assert cheapest["total"] == "2520.00"
    assert Decimal(cheapest["total"]) - Decimal("2300.00") == Decimal("220.00")
    ranked1 = await service.rank_offers(intent, [{**o, "search_pass": 1} for o in pass1])
    assert {r.relevance_score for r in ranked1} == {0.9}

    # replan: the AI may relax ONLY the brand
    decision = await service.propose_replan(intent, {
        "is_feasible": False, "budget_limit": "2300.00", "cheapest_total": "2520.00", "shortfall": "220.00",
        "valid_offer_count": 2, "searched_with": {"brand": brand}, "relaxable_preferences": list(intent.preferred_attributes)}, 1)
    assert decision.should_replan and decision.soft_preferences_to_relax == ["brand"]
    assert decision.preserved_hard_constraints == required
    relaxed_intent = intent.model_copy(update={"preferred_attributes": {}})  # Backend removes the key

    # pass 2: all brands -> 101..107 returned, valid 101-105, winner 103 at 2070.00
    pass2 = _search(relaxed_intent.required_attributes)
    assert [o["offer_id"][-3:] for o in pass2] == ["101", "102", "103", "104", "105", "106", "107"]
    valid = [o for o in pass2 if o["stock_status"] == "in_stock"]
    assert [o["offer_id"][-3:] for o in sorted(valid, key=lambda o: Decimal(o["total"]))] == ["103", "105", "104", "102", "101"]
    ranked2 = await service.rank_offers(relaxed_intent, [{**o, "search_pass": 2} for o in valid])
    assert {r.offer_id for r in ranked2} == {o["offer_id"] for o in valid}  # only supplied IDs
    winner = _cheapest_valid(pass2)
    assert winner["offer_id"] == _uuid("000000000103") and winner["total"] == "2070.00"

    totals = {"item_subtotal": "1990.00", "delivery_total": "80.00", "grand_total": "2070.00", "budget_limit": "2300.00",
              "shortfall": None, "is_feasible": True, "currency": "EGP"}
    log = [{"attempt": 1, "relaxed_preferences": [f"brand: {brand}"], "reason": decision.reason}]
    labels = [{"id": m["id"], "label": label} for m, label in zip(MEMORIES, ("EU 43", "Black", "Adidas preferred"))]
    explanation = await service.explain_result(intent, labels, winner, totals, log)
    assert explanation.relaxed_preferences == ["brand: Adidas"]
    assert explanation.memory_used == ["EU 43", "Black", "Adidas preferred"]
    assert "size" not in decision.soft_preferences_to_relax

    # override scenario: "Show me white running shoes" -> offer 109 at 1850.00, colour memory ignored
    white = await service.apply_memories(await _intent("Show me white running shoes"), MEMORIES)
    assert "mem-color" not in white.applied_memory_ids
    pass1_white = _search(white.required_attributes, brand=white.preferred_attributes["brand"])
    assert _cheapest_valid(pass1_white)["offer_id"] == _uuid("000000000109")
    assert _cheapest_valid(pass1_white)["total"] == "1850.00"


# ==========================================================================
# package surface
# ==========================================================================
def test_package_reexports_the_contract_functions():
    import ai

    for name in ("parse_request", "extract_memories", "apply_memories", "rank_offers", "propose_replan",
                 "explain_result", "looks_sensitive", "AIServiceError", "is_mock_mode"):
        assert hasattr(ai, name), name
    assert ai.AIServiceError is client.AIServiceError is service.AIServiceError


@pytest.mark.asyncio
async def test_strict_demo_mode_rejects_non_shoes(monkeypatch):
    monkeypatch.setenv("ALLOW_ANY_CATEGORY", "false")
    monkeypatch.setenv("CATALOG_PROVIDER", "seed")
    intent = await service.parse_request("white cotton M shirt under 800 EGP", [], None, PROFILE)
    assert intent.clarification_question == "In this demo I can only search running shoes."


@pytest.mark.asyncio
async def test_dynamic_mode_parses_shirt_and_food(monkeypatch):
    monkeypatch.setenv("ALLOW_ANY_CATEGORY", "true")
    shirt = await service.parse_request("white cotton shirt size 42 under 800 EGP", [], None, PROFILE)
    assert shirt.clarification_question is None
    assert shirt.product_type != "running_shoe"
    assert shirt.explicit_budget == "800.00"
    assert shirt.required_attributes.get("size") == "42"
    assert shirt.required_attributes.get("color") == "white"

    monkeypatch.setenv("ALLOW_ANY_CATEGORY", "false")
    monkeypatch.setenv("CATALOG_PROVIDER", "serpapi")
    food = await service.parse_request("margherita pizza under 300 EGP", [], None, PROFILE)
    assert food.clarification_question is None
    assert food.category is not None
    assert food.product_type != "running_shoe"
    assert food.explicit_budget == "300.00"


@pytest.mark.asyncio
async def test_dynamic_mode_clarifies_on_greeting(monkeypatch):
    monkeypatch.setenv("ALLOW_ANY_CATEGORY", "true")
    intent = await service.parse_request("hello", [], None, PROFILE)
    assert intent.clarification_question is not None


@pytest.mark.asyncio
async def test_dynamic_mode_skips_footwear_memories_on_non_footwear(monkeypatch):
    monkeypatch.setenv("ALLOW_ANY_CATEGORY", "true")
    shirt = await service.parse_request("white cotton shirt under 800 EGP", [], None, PROFILE)
    merged = await service.apply_memories(shirt, MEMORIES)
    assert merged.applied_memory_ids == []
    assert merged.required_attributes.get("color") == "white"
    assert "brand" not in merged.preferred_attributes

    shoe = await service.parse_request("I need running shoes under 3500 EGP", [], None, PROFILE)
    merged_shoe = await service.apply_memories(shoe, MEMORIES)
    assert len(merged_shoe.applied_memory_ids) > 0


@pytest.mark.asyncio
async def test_dynamic_mode_replan_allows_custom_preference_keys(monkeypatch):
    monkeypatch.setenv("ALLOW_ANY_CATEGORY", "true")
    shirt = ShoppingIntent(
        category="apparel",
        product_type="shirt",
        search_text="cotton shirt",
        required_attributes={"size": "M"},
        preferred_attributes={"material": "cotton"},
        explicit_budget="800.00",
        summary="Cotton shirt size M under 800 EGP",
    )
    decision = await service.propose_replan(
        shirt,
        {"infeasible_reason": "budget_exceeded", "relaxable_preferences": ["material"], "shortfall_egp": 120.0},
        attempt=1,
    )
    assert decision.should_replan is True
    assert "material" in decision.soft_preferences_to_relax


@pytest.mark.asyncio
async def test_dynamic_mode_parses_budget_setup_command(monkeypatch):
    monkeypatch.setenv("ALLOW_ANY_CATEGORY", "true")
    intent = await service.parse_request("Set my budget to 2500 EGP", [], None, PROFILE)
    assert intent.clarification_question is None
    assert intent.category == "budget"
    assert intent.product_type == "budget_setup"
    assert intent.explicit_budget == "2500.00"


@pytest.mark.skip(reason="manual live check")
@pytest.mark.asyncio
async def test_manual_live_parse_request(monkeypatch):
    """Run by hand with a real key:  AI_MOCK_MODE=false  GEMINI_API_KEY=...
    (remove the skip marker locally; never commit it removed)."""
    monkeypatch.setenv("AI_MOCK_MODE", "false")
    intent = await service.parse_request(SHOP_SENTENCE, [], None, PROFILE)
    assert intent.product_type == "running_shoe"
