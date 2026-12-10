"""Compiled LangGraph workflow for ShopWise AI."""

from __future__ import annotations

from decimal import Decimal
from functools import wraps
from typing import Any, Callable, TypedDict
from uuid import UUID

from langgraph.graph import END, START, StateGraph

from ai import service as ai_service
from ai.service import AIServiceError
from backend.config import get_settings
from backend.schemas import EMPTY_RESULT
from backend.services import catalog as catalog_service
from backend.services import memory as memory_service
from backend.services import optimizer as optimizer_service
from database import repositories as repo
from database.connection import get_sessionmaker
from database.repositories import OfferRow


class GraphError(Exception):
    """Controlled graph execution error."""


class ShoppingState(TypedDict, total=False):
    user_id: str
    request_id: str
    conversation_id: str
    message: str
    recent_messages: list[dict[str, str]]
    profile: dict[str, Any]
    budget: dict[str, Any] | None
    intent: Any
    approved_memories: list[dict[str, Any]]
    applied_memory_ids: list[str]
    memory_proposals: list[dict[str, Any]]
    candidate_offers: list[OfferRow]
    offer_pass_map: dict[str, int]
    ranked_offers: list[dict[str, Any]]
    optimizer_result: optimizer_service.OptimizerResult | None
    unbounded_budget: bool
    ui_actions: dict[str, Any]
    replan_log: list[dict[str, Any]]
    replan_count: int
    relaxed_keys: list[str]
    explanation: dict[str, Any] | None
    final_result: dict[str, Any]
    error: str | None


def traced(node_name: str, running_message: str) -> Callable:
    """Wrap a graph node to persist running and completed/replanning/failed events."""

    def _decorator(fn: Callable) -> Callable:
        @wraps(fn)
        async def _wrapper(state: ShoppingState) -> dict[str, Any]:
            user_id = UUID(state["user_id"])
            request_id = UUID(state["request_id"])
            sessionmaker = get_sessionmaker()

            msg = running_message
            if node_name == "search_preferred_brand":
                intent = state.get("intent")
                pref_brand = (
                    getattr(intent, "preferred_attributes", {}).get("brand")
                    if intent
                    else None
                )
                if not pref_brand:
                    msg = "Searching offers"

            async with sessionmaker() as s:
                await repo.append_request_event(
                    s, user_id, request_id, node_name, "running", msg
                )
                await s.commit()

            try:
                out = await fn(state)
                update_dict, completed_msg, *rest = out
                ev_status = rest[0] if len(rest) > 0 else "completed"
                replan_attempt = rest[1] if len(rest) > 1 else None
                async with sessionmaker() as s:
                    await repo.append_request_event(
                        s,
                        user_id,
                        request_id,
                        node_name,
                        ev_status,
                        completed_msg,
                        replan_attempt=replan_attempt,
                    )
                    await s.commit()
                return update_dict
            except Exception as exc:
                async with sessionmaker() as s:
                    await repo.append_request_event(
                        s,
                        user_id,
                        request_id,
                        node_name,
                        "failed",
                        "The request could not be completed",
                    )
                    await s.commit()
                raise GraphError("The request could not be completed") from exc

        return _wrapper

    return _decorator


@traced("load_context", "Loading your profile, budget and recent messages")
async def load_context(state: ShoppingState) -> tuple[dict[str, Any], str]:
    user_id = UUID(state["user_id"])
    conv_id = UUID(state["conversation_id"])
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as s:
        prof = await repo.get_profile(s, user_id)
        budget = await repo.get_active_budget(s, user_id)
        msgs = await repo.list_messages(s, user_id, conv_id, limit=11)

    # Exclude the current user message (latest one) and keep up to 10
    history = [{"role": m.role, "content": m.content} for m in msgs[:-1]][-10:]
    budget_dict = None
    if budget is not None:
        amt = Decimal(budget.amount)
        spent = Decimal(budget.spent_amount)
        budget_dict = {
            "budget_type": budget.budget_type,
            "amount": f"{amt:.2f}",
            "spent_amount": f"{spent:.2f}",
            "remaining_amount": f"{(amt - spent):.2f}",
            "currency": budget.currency,
        }
    return (
        {
            "recent_messages": history,
            "profile": {"preferred_language": prof.preferred_language if prof else "en"},
            "budget": budget_dict,
        },
        "Context loaded",
    )


@traced("parse_intent", "Understanding your request")
async def parse_intent(state: ShoppingState) -> tuple[dict[str, Any], str]:
    intent = await ai_service.parse_request(
        state["message"],
        state.get("recent_messages", []),
        state.get("budget"),
        state.get("profile", {"preferred_language": "en"}),
    )
    updates: dict[str, Any] = {"intent": intent}
    settings = get_settings()
    allow_any = settings.allow_any_category or settings.catalog_provider in (
        "web",
        "serpapi",
        "rapidapi",
    )
    if allow_any:
        user_id = UUID(state["user_id"])
        budget = state.get("budget")
        explicit = getattr(intent, "explicit_budget", None)

        is_budget_setup = (
            getattr(intent, "product_type", None) == "budget_setup"
            or getattr(intent, "category", None) == "budget"
        )
        sa_obj = getattr(intent, "settings_action", None)
        sa = sa_obj.model_dump(exclude_none=True) if sa_obj is not None else {}
        if sa:
            from backend.auth import hash_password, verify_password

            ui_actions: dict[str, Any] = {}
            reply_parts_en: list[str] = []
            reply_parts_ar: list[str] = []

            for ui_key, state_key in (
                ("theme", "theme"),
                ("cursor_glow_enabled", "cursorGlowEnabled"),
                ("text_size", "textSize"),
                ("high_contrast", "highContrast"),
                ("reduced_effects", "reducedEffects"),
                ("reduced_motion", "reducedMotion"),
                ("preferred_language", "preferred_language"),
            ):
                if ui_key in sa:
                    ui_actions[state_key] = sa[ui_key]

            if "theme" in sa:
                reply_parts_en.append(f"Switched theme to {sa['theme']} mode.")
                reply_parts_ar.append(
                    "تمام، غيرت المظهر للوضع الليلي."
                    if sa["theme"] == "dark"
                    else "تمام، غيرت المظهر للوضع النهاري."
                )
            if "cursor_glow_enabled" in sa:
                reply_parts_en.append(
                    "Cursor glow enabled." if sa["cursor_glow_enabled"] else "Cursor glow disabled."
                )
                reply_parts_ar.append(
                    "شغلتلك إضاءة الماوس." if sa["cursor_glow_enabled"] else "قفلتلك إضاءة الماوس."
                )
            if "text_size" in sa:
                reply_parts_en.append(f"Changed text size to {sa['text_size']}.")
                reply_parts_ar.append(
                    "كبرتلك الخط." if sa["text_size"] == "large" else "رجعتلك الخط للحجم العادي."
                )
            if "preferred_language" in sa:
                reply_parts_en.append(f"Changed language to {sa['preferred_language']}.")
                reply_parts_ar.append("تمام، غيرتلك اللغة للمصري على الموقع كله.")

            sessionmaker = get_sessionmaker()
            async with sessionmaker() as s:
                existing_prof = await repo.get_profile(s, user_id)
                existing_pin_hash = getattr(existing_prof, "address_pin_hash", None) if existing_prof else None
                existing_addr = getattr(existing_prof, "address_line", None) if existing_prof else None
                profile_kwargs: dict[str, Any] = {}
                fields_to_update: set[str] = set()

                for pf in (
                    "preferred_language",
                    "full_name",
                    "phone_number",
                    "payment_method",
                    "auto_complete_on_approval",
                ):
                    if pf in sa:
                        profile_kwargs[pf] = sa[pf]
                        fields_to_update.add(pf)

                addr_keys = (
                    "address_line",
                    "city",
                    "governorate",
                    "zip_code",
                    "apartment_number",
                    "door_number",
                    "emergency_address",
                )
                has_addr_change = any(k in sa for k in addr_keys)
                if has_addr_change:
                    supplied_pin = str(sa.get("address_pin") or "").strip()
                    if existing_pin_hash:
                        if not supplied_pin:
                            reply_parts_en.append(
                                "To change your address, please reply with your Pass PIN (e.g. 'PIN 1234')."
                            )
                            reply_parts_ar.append(
                                "عشان نغير العنوان، من فضلك اكتب الرقم السري (PIN) بتاعك الأول."
                            )
                        elif not verify_password(supplied_pin, existing_pin_hash):
                            reply_parts_en.append("Incorrect Pass PIN. Your address was not changed.")
                            reply_parts_ar.append("الرقم السري (PIN) غلط، العنوان متغيرش. جرب تاني.")
                        else:
                            for k in addr_keys:
                                if k in sa:
                                    profile_kwargs[k] = sa[k]
                                    fields_to_update.add(k)
                            reply_parts_en.append("PIN verified and your delivery address has been updated!")
                            reply_parts_ar.append("تمام، الرقم السري صح وحدثتلك عنوان التوصيل!")
                    else:
                        if len(supplied_pin) < 4:
                            reply_parts_en.append(
                                "To protect your address, please choose a Pass PIN (at least 4 characters/digits) along with your address (e.g. 'PIN 1234')."
                            )
                            reply_parts_ar.append(
                                "عشان نحفظ ونأمن عنوانك، اختار رقم سري (PIN) من ٤ أرقام أو أكتر واكتبه مع العنوان (مثلاً: البين 1234)."
                            )
                        else:
                            profile_kwargs["address_pin_hash"] = hash_password(supplied_pin)
                            for k in addr_keys:
                                if k in sa:
                                    profile_kwargs[k] = sa[k]
                                    fields_to_update.add(k)
                            reply_parts_en.append("Pass PIN saved and your delivery address is now set!")
                            reply_parts_ar.append("تمام، حفظتلك الرقم السري (PIN) وعنوان التوصيل بنجاح!")
                elif "full_name" in sa and not existing_addr:
                    name_val = sa["full_name"]
                    reply_parts_en.append(
                        f"Nice to meet you, {name_val}! Please share your delivery address and a 4+ digit Pass PIN to lock it, and let me know if you'd like to set an optional budget."
                    )
                    reply_parts_ar.append(
                        f"أهلاً بيك يا {name_val}! قولي عنوان التوصيل بتاعك واختار رقم سري (PIN) من ٤ أرقام عشان نحفظه، ولو حابب تحدد ميزانية قولي."
                    )

                if fields_to_update or "address_pin_hash" in profile_kwargs:
                    await repo.upsert_profile(
                        s,
                        user_id,
                        fields_to_update=fields_to_update,
                        **profile_kwargs,
                    )
                    await s.commit()

            if ui_actions:
                updates["ui_actions"] = ui_actions
            eff_lang = sa.get("preferred_language") or getattr(intent, "language", None) or (
                state.get("profile") or {}
            ).get("preferred_language", "en")
            if (reply_parts_ar or reply_parts_en) and (
                getattr(intent, "product_type", None) in (None, "settings_update")
                or getattr(intent, "clarification_question", None)
                or has_addr_change
            ):
                combined_reply = (
                    " ".join(reply_parts_ar) if eff_lang == "ar" and reply_parts_ar else " ".join(reply_parts_en)
                )
                updates["intent"] = intent.model_copy(update={"clarification_question": combined_reply})

        if is_budget_setup and explicit:
            amt = Decimal(str(explicit))
            is_add = getattr(intent, "budget_action", "set") == "add"
            if is_add and budget is not None:
                target_amt = Decimal(str(budget["amount"])) + amt
                reset_spent = False
            else:
                target_amt = amt
                reset_spent = True
            sessionmaker = get_sessionmaker()
            async with sessionmaker() as s:
                saved = await repo.upsert_budget(
                    s,
                    user_id,
                    "one_time",
                    target_amt,
                    "EGP",
                    None,
                    None,
                    reset_spent=reset_spent,
                )
                await s.commit()
            spent = Decimal(saved.spent_amount)
            rem = Decimal(saved.amount) - spent
            updates["budget"] = {
                "budget_type": saved.budget_type,
                "amount": f"{Decimal(saved.amount):.2f}",
                "spent_amount": f"{spent:.2f}",
                "remaining_amount": f"{rem:.2f}",
                "currency": saved.currency,
            }
            lang = getattr(intent, "language", None) or (
                state.get("profile") or {}
            ).get("preferred_language", "en")
            if is_add and budget is not None:
                reply = (
                    f"تمام، ضفتلك {amt:,.2f} جنيه على الميزانية. ميزانيتك الجديدة بقت {target_amt:,.2f} جنيه (المتبقي {rem:,.2f} جنيه). تحب تدور على إيه؟"
                    if lang == "ar"
                    else (
                        f"I have added EGP {amt:,.2f} to your budget. "
                        f"Your new budget limit is EGP {target_amt:,.2f} (EGP {rem:,.2f} remaining). "
                        "What would you like to shop for?"
                    )
                )
            else:
                reply = (
                    f"تمام، ظبطتلك الميزانية على {target_amt:,.2f} جنيه. تحب تدور على إيه؟"
                    if lang == "ar"
                    else f"I have set your one-time budget to EGP {target_amt:,.2f}. What would you like to shop for?"
                )
            updates["intent"] = intent.model_copy(update={"clarification_question": reply})
        elif (
            getattr(intent, "intent_type", None) == "shopping"
            and not getattr(intent, "clarification_question", None)
            and budget is None
            and explicit
            and not getattr(intent, "ignore_budget", False)
        ):
            amt = Decimal(str(explicit))
            sessionmaker = get_sessionmaker()
            async with sessionmaker() as s:
                saved = await repo.upsert_budget(s, user_id, "one_time", amt, "EGP", None, None)
                await s.commit()
            updates["budget"] = {
                "budget_type": saved.budget_type,
                "amount": f"{amt:.2f}",
                "spent_amount": "0.00",
                "remaining_amount": f"{amt:.2f}",
                "currency": saved.currency,
            }
    return updates, "Request understood"


@traced("extract_memory_proposals", "Preparing memory proposals for your approval")
async def extract_memory_proposals(state: ShoppingState) -> tuple[dict[str, Any], str]:
    user_id = UUID(state["user_id"])
    conv_id = UUID(state["conversation_id"])
    raw_candidates = await ai_service.extract_memories(state["message"], state["intent"])
    clean = memory_service.sanitize_candidates(raw_candidates)
    proposals_out: list[dict[str, Any]] = []
    if clean:
        sessionmaker = get_sessionmaker()
        async with sessionmaker() as s:
            saved = await memory_service.store_proposals(s, user_id, conv_id, clean)
            proposals_out = [p.model_dump(mode="json") for p in saved]
    n = len(proposals_out)
    return (
        {"memory_proposals": proposals_out},
        f"{n} memory proposals ready — nothing is saved until you accept",
    )


@traced("load_approved_memories", "Retrieving your approved memories from the database")
async def load_approved_memories(state: ShoppingState) -> tuple[dict[str, Any], str]:
    user_id = UUID(state["user_id"])
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as s:
        mems = await repo.list_active_memories(s, user_id)
    approved = [
        {
            "id": str(m.id),
            "memory_key": m.memory_key,
            "category": m.category,
            "value": m.value,
            "constraint_type": m.constraint_type,
        }
        for m in mems
    ]
    return {"approved_memories": approved}, f"Found {len(approved)} approved memories"


@traced("apply_memory_defaults", "Applying your saved preferences")
async def apply_memory_defaults(state: ShoppingState) -> tuple[dict[str, Any], str]:
    approved = state.get("approved_memories", [])
    if not approved:
        return (
            {"intent": state["intent"], "applied_memory_ids": []},
            "Applied 0 saved preferences",
        )
    try:
        updated_intent = await ai_service.apply_memories(state["intent"], approved)
    except AIServiceError:
        return (
            {"intent": state["intent"], "applied_memory_ids": []},
            "Applied 0 saved preferences",
        )
    valid_ids = memory_service.validate_applied_ids(
        list(getattr(updated_intent, "applied_memory_ids", []) or []),
        approved,
    )
    valid_str_ids = [str(uid) for uid in valid_ids]
    updated_intent = updated_intent.model_copy(update={"applied_memory_ids": valid_str_ids})
    return (
        {"intent": updated_intent, "applied_memory_ids": valid_str_ids},
        f"Applied {len(valid_str_ids)} saved preferences",
    )


async def _merge_candidates(
    state: ShoppingState, brand: str | None, pass_no: int
) -> tuple[list[OfferRow], dict[str, int]]:
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as s:
        found = await catalog_service.find_candidates(s, state["intent"], brand=brand)

    existing = list(state.get("candidate_offers", []))
    pass_map = dict(state.get("offer_pass_map", {}))
    by_id = {o.offer_id: o for o in existing}
    for row in found:
        if row.offer_id not in by_id:
            by_id[row.offer_id] = row
            pass_map[str(row.offer_id)] = pass_no
    return list(by_id.values()), pass_map


@traced("search_preferred_brand", "Searching offers (preferred brand first)")
async def search_preferred_brand(state: ShoppingState) -> tuple[dict[str, Any], str]:
    intent = state["intent"]
    pref_brand = (getattr(intent, "preferred_attributes", {}) or {}).get("brand")
    offers, pass_map = await _merge_candidates(state, brand=pref_brand, pass_no=1)
    return (
        {"candidate_offers": offers, "offer_pass_map": pass_map},
        f"Found {len(offers)} matching offers",
    )


@traced("rank_offers", "Ranking offers by relevance")
async def rank_offers(state: ShoppingState) -> tuple[dict[str, Any], str]:
    offers = state.get("candidate_offers", [])
    pass_map = state.get("offer_pass_map", {})
    valid_ids = {str(o.offer_id) for o in offers}
    offer_dicts = [
        catalog_service.offer_to_dict(
            o, o.price + o.delivery_fee, pass_map.get(str(o.offer_id), 1), True
        )
        for o in offers
    ]
    ranked: list[dict[str, Any]] = []
    if offer_dicts:
        try:
            res = await ai_service.rank_offers(state["intent"], offer_dicts)
            ranked = [
                r.model_dump() for r in res if str(r.offer_id) in valid_ids
            ]
        except AIServiceError:
            ranked = []
    return {"ranked_offers": ranked}, "Offers ranked"


@traced("optimize_basket", "Calculating totals with delivery fees and checking your budget")
async def optimize_basket(state: ShoppingState) -> tuple[dict[str, Any], str]:
    intent = state["intent"]
    budget = state.get("budget") or {}
    ignore_budget = bool(getattr(intent, "ignore_budget", False))
    explicit = getattr(intent, "explicit_budget", None)
    min_budget_raw = getattr(intent, "min_budget", None)
    unbounded = ignore_budget or (not budget and explicit is None)

    if unbounded:
        budget_limit = Decimal("999999999.00")
    elif explicit is not None:
        if budget:
            db_remaining = Decimal(budget.get("remaining_amount", "0.00"))
            budget_limit = min(db_remaining, Decimal(str(explicit)))
        else:
            budget_limit = Decimal(str(explicit))
    else:
        budget_limit = Decimal(budget.get("remaining_amount", "0.00"))

    offers = list(state.get("candidate_offers", []))
    if min_budget_raw is not None:
        min_val = Decimal(str(min_budget_raw))
        filtered = [
            o for o in offers if (Decimal(o.price) + Decimal(o.delivery_fee)) >= min_val
        ]
        if filtered:
            offers = filtered

    rel_map = {
        str(r["offer_id"]): float(r["relevance_score"])
        for r in state.get("ranked_offers", [])
        if r.get("relevance_score") is not None
    }
    opt = optimizer_service.select_best_offer(
        offers=offers,
        required=dict(getattr(intent, "required_attributes", {}) or {}),
        excluded=dict(getattr(intent, "excluded_attributes", {}) or {}),
        budget_limit=budget_limit,
        relevance=rel_map,
    )
    if opt.totals is None:
        msg = "No valid offer found"
    elif unbounded:
        msg = f"Best option across all prices: EGP {opt.totals.grand_total:.2f}"
    elif opt.is_feasible:
        msg = f"Cheapest valid total: EGP {opt.totals.grand_total:.2f} (within budget)"
    else:
        msg = f"Cheapest valid total: EGP {opt.totals.grand_total:.2f} (over your EGP {budget_limit:.2f} budget)"
    return {"optimizer_result": opt, "unbounded_budget": unbounded}, msg


@traced("decide_replan", "Deciding whether a soft preference can be relaxed")
async def decide_replan(state: ShoppingState) -> tuple[dict[str, Any], str, str, int | None]:
    opt = state.get("optimizer_result")
    intent = state["intent"]
    replan_count = int(state.get("replan_count", 0))
    pref_attrs = dict(getattr(intent, "preferred_attributes", {}) or {})
    relaxable = list(pref_attrs.keys())

    if opt is None or opt.is_feasible or not relaxable or replan_count >= 2:
        return {}, "No safe replan available", "completed", None

    opt_dict = {
        "is_feasible": opt.is_feasible,
        "budget_limit": f"{opt.budget_limit:.2f}",
        "cheapest_total": f"{opt.totals.grand_total:.2f}" if opt.totals else None,
        "shortfall": f"{opt.shortfall:.2f}" if opt.shortfall is not None else None,
        "valid_offer_count": len(opt.valid),
        "searched_with": pref_attrs,
        "relaxable_preferences": relaxable,
    }
    attempt = replan_count + 1
    try:
        decision = await ai_service.propose_replan(intent, opt_dict, attempt)
    except AIServiceError:
        return {}, "No safe replan available", "completed", None

    to_relax = [k for k in decision.soft_preferences_to_relax if k in relaxable]
    if not decision.should_replan or not to_relax:
        return {}, "No safe replan available", "completed", None

    relaxed_labels = [f"{k}: {pref_attrs[k]}" for k in to_relax]
    for k in to_relax:
        pref_attrs.pop(k, None)
    updated_intent = intent.model_copy(update={"preferred_attributes": pref_attrs})

    new_log = list(state.get("replan_log", []))
    new_log.append(
        {
            "attempt": attempt,
            "relaxed_preferences": relaxed_labels,
            "reason": decision.reason,
        }
    )

    sessionmaker = get_sessionmaker()
    async with sessionmaker() as s:
        await repo.update_shopping_request(
            s,
            UUID(state["user_id"]),
            UUID(state["request_id"]),
            replan_count=attempt,
        )
        await s.commit()

    first_key = to_relax[0]
    first_val = relaxed_labels[0].split(": ", 1)[1]
    return (
        {
            "intent": updated_intent,
            "replan_count": attempt,
            "replan_log": new_log,
            "relaxed_keys": list(state.get("relaxed_keys", [])) + to_relax,
        },
        f"Relaxing soft preference {first_key}: {first_val} (attempt {attempt} of 2)",
        "replanning",
        attempt,
    )


@traced("search_alternatives", "Searching all brands, keeping required size and colour")
async def search_alternatives(state: ShoppingState) -> tuple[dict[str, Any], str]:
    pass_no = int(state.get("replan_count", 1)) + 1
    offers, pass_map = await _merge_candidates(state, brand=None, pass_no=pass_no)
    return (
        {"candidate_offers": offers, "offer_pass_map": pass_map},
        f"Found {len(offers)} matching offers",
    )


@traced("explain_result", "Writing the explanation")
async def explain_result(state: ShoppingState) -> tuple[dict[str, Any], str]:
    opt = state.get("optimizer_result")
    applied_ids = set(state.get("applied_memory_ids", []))
    approved = state.get("approved_memories", [])
    applied_mems = [m for m in approved if m["id"] in applied_ids]
    mem_labels = [
        memory_service.memory_label(m["memory_key"], m["value"], m["constraint_type"])
        for m in applied_mems
    ]
    relaxed_labels: list[str] = []
    for entry in state.get("replan_log", []):
        relaxed_labels.extend(entry.get("relaxed_preferences", []))

    selected_dict = None
    if opt and opt.selected_offer_id:
        for o, total in opt.valid:
            if o.offer_id == opt.selected_offer_id:
                selected_dict = catalog_service.offer_to_dict(
                    o, total, 1, opt.is_feasible
                )
                break

    unbounded = bool(state.get("unbounded_budget", False))
    verified_totals = {
        "item_subtotal": f"{opt.totals.item_subtotal:.2f}" if opt and opt.totals else None,
        "delivery_total": f"{opt.totals.delivery_total:.2f}" if opt and opt.totals else None,
        "grand_total": f"{opt.totals.grand_total:.2f}" if opt and opt.totals else None,
        "budget_limit": None if unbounded else (f"{opt.budget_limit:.2f}" if opt else None),
        "shortfall": f"{opt.shortfall:.2f}" if opt and opt.shortfall is not None else None,
        "is_feasible": opt.is_feasible if opt else False,
        "currency": "EGP",
    }

    pref_lang = (state.get("profile") or {}).get("preferred_language")
    try:
        expl = await ai_service.explain_result(
            state["intent"],
            applied_mems,
            selected_dict,
            verified_totals,
            state.get("replan_log", []),
            preferred_language=pref_lang,
        )
        expl_dict = expl.model_dump()
    except AIServiceError:
        is_ar = pref_lang == "ar" or getattr(state.get("intent"), "language", None) == "ar"
        expl_dict = {
            "summary": (
                (
                    "لقيتلك أنسب اختيار في كل الأسعار المتاحة."
                    if unbounded
                    else "لقيتلك اختيار مناسب تحت ميزانيتك."
                )
                if (is_ar and opt and opt.is_feasible)
                else (
                    "للأسف مفيش عروض مناسبة تحت الميزانية دي."
                    if is_ar
                    else (
                        "Found matching options across all available prices."
                        if unbounded and opt and opt.is_feasible
                        else (
                            "Found a matching option within your budget."
                            if opt and opt.is_feasible
                            else "No matching option fits your current budget."
                        )
                    )
                )
            ),
            "selected_offer_reason": (
                ("أرخص اختيار مناسب بالمواصفات المطلوبة." if is_ar else "Cheapest valid option meeting your required criteria.")
                if selected_dict
                else ("مفيش عروض متاحة دلوقتي." if is_ar else "No valid offer available.")
            ),
            "memory_used": mem_labels,
            "relaxed_preferences": relaxed_labels,
            "uncertainty": "AI explanation unavailable; facts below are verified by the system.",
        }
    return {"explanation": expl_dict}, "Explanation ready"


@traced("persist_result", "Saving the result")
async def persist_result(state: ShoppingState) -> tuple[dict[str, Any], str]:
    user_id = UUID(state["user_id"])
    request_id = UUID(state["request_id"])
    conv_id = UUID(state["conversation_id"])
    intent = state.get("intent")
    opt = state.get("optimizer_result")
    budget = state.get("budget") or {}

    res = dict(EMPTY_RESULT)
    res["ai_mode"] = "mock" if get_settings().ai_mock_mode else "live"
    res["intent_summary"] = getattr(intent, "summary", None)
    if state.get("ui_actions"):
        res["ui_actions"] = state["ui_actions"]

    settings = get_settings()
    allow_any = settings.allow_any_category or settings.catalog_provider in (
        "web",
        "serpapi",
        "rapidapi",
    )
    clarification = getattr(intent, "clarification_question", None)
    if clarification or (
        not allow_any
        and getattr(intent, "intent_type", None) == "shopping"
        and getattr(intent, "product_type", None) not in (None, "running_shoe")
    ):
        q = clarification or "In this demo I can only search running shoes."
        res["clarification_question"] = q
        final_status = "completed"
        approval_status = "not_needed"
        assistant_msg = q
        done_event_msg = "Done"
    elif getattr(intent, "intent_type", None) == "remember":
        proposals = state.get("memory_proposals", [])
        res["memory_proposals"] = proposals
        final_status = "completed"
        approval_status = "not_needed"
        assistant_msg = (
            f"I prepared {len(proposals)} memory proposals — nothing is saved until you accept them."
        )
        done_event_msg = "Memory proposals ready"
    else:
        approved = state.get("approved_memories", [])
        applied_set = set(state.get("applied_memory_ids", []))
        res["applied_memories"] = [
            {
                "id": m["id"],
                "memory_key": m["memory_key"],
                "label": memory_service.memory_label(
                    m["memory_key"], m["value"], m["constraint_type"]
                ),
                "constraint_type": m["constraint_type"],
            }
            for m in approved
            if m["id"] in applied_set
        ]
        res["ignored_memories"] = [
            {
                "id": m["id"],
                "memory_key": m["memory_key"],
                "label": memory_service.memory_label(
                    m["memory_key"], m["value"], m["constraint_type"]
                ),
                "constraint_type": m["constraint_type"],
            }
            for m in approved
            if m["id"] not in applied_set
        ]

        pass_map = state.get("offer_pass_map", {})
        rank_map = {
            str(r["offer_id"]): r for r in state.get("ranked_offers", [])
        }
        unbounded = bool(state.get("unbounded_budget", False))
        if opt is not None:
            res["candidate_offers"] = [
                catalog_service.offer_to_dict(
                    o,
                    total,
                    pass_map.get(str(o.offer_id), 1),
                    True if unbounded else total <= opt.budget_limit,
                    rank_map.get(str(o.offer_id)),
                )
                for o, total in opt.valid
            ]
            res["selected_offer"] = (
                {"offer_id": str(opt.selected_offer_id)}
                if opt.selected_offer_id
                else None
            )
            res["replan_log"] = state.get("replan_log", [])
            res["explanation"] = state.get("explanation")
            if opt.totals is not None:
                res["item_subtotal"] = f"{opt.totals.item_subtotal:.2f}"
                res["delivery_total"] = f"{opt.totals.delivery_total:.2f}"
                res["grand_total"] = f"{opt.totals.grand_total:.2f}"
            res["budget_amount"] = None if unbounded else budget.get("amount")
            res["budget_spent"] = None if unbounded else budget.get("spent_amount")
            res["budget_limit"] = None if unbounded else f"{opt.budget_limit:.2f}"
            res["budget_remaining_before_order"] = (
                None if unbounded else budget.get("remaining_amount")
            )
            if not unbounded and opt.totals is not None and opt.is_feasible and budget:
                rem_after = Decimal(budget.get("remaining_amount", "0.00")) - opt.totals.grand_total
                res["projected_remaining_after_order"] = f"{rem_after:.2f}"
            res["shortfall"] = (
                f"{opt.shortfall:.2f}" if opt.shortfall is not None else None
            )
            res["is_feasible"] = opt.is_feasible
            res["currency"] = "EGP"

        if opt and opt.is_feasible:
            final_status = "awaiting_approval"
            approval_status = "pending"
            done_event_msg = "Basket ready — waiting for your approval"
        else:
            final_status = "infeasible"
            approval_status = "not_needed"
            done_event_msg = "No basket fits your budget"
        assistant_msg = (state.get("explanation") or {}).get("summary", done_event_msg)

    sessionmaker = get_sessionmaker()
    async with sessionmaker() as s:
        await repo.update_shopping_request(
            s,
            user_id,
            request_id,
            status=final_status,
            approval_status=approval_status,
            result=res,
            applied_memory_ids=state.get("applied_memory_ids", []),
            replan_count=int(state.get("replan_count", 0)),
        )
        await repo.add_message(s, user_id, conv_id, "assistant", assistant_msg)
        applied_uuids = [UUID(mid) for mid in state.get("applied_memory_ids", [])]
        if applied_uuids:
            await repo.mark_memories_used(s, user_id, applied_uuids)
        # Upgrade generic greeting conversation titles once a real shopping summary exists
        summary_txt = (getattr(intent, "summary", None) or "").strip()
        if summary_txt and summary_txt.lower() not in (
            "greeting",
            "clarification requested",
            "unsupported product",
        ):
            conv_obj = await repo.get_conversation(s, user_id, conv_id)
            if conv_obj is not None and conv_obj.title.strip().lower() in (
                "new shopping chat",
                "محادثة تسوق جديدة",
                "hi",
                "hello",
                "hey",
                "اهلا",
                "أهلا",
                "سلام",
            ):
                await repo.rename_conversation(s, user_id, conv_id, summary_txt[:60])
        await s.commit()

    return {"final_result": res}, done_event_msg


def route_after_parse(state: ShoppingState) -> str:
    intent = state.get("intent")
    if getattr(intent, "clarification_question", None):
        return "persist_result"
    if getattr(intent, "intent_type", None) == "remember":
        return "extract_memory_proposals"
    return "load_approved_memories"


def build_graph():
    builder = StateGraph(ShoppingState)
    builder.add_node("load_context", load_context)
    builder.add_node("parse_intent", parse_intent)
    builder.add_node("extract_memory_proposals", extract_memory_proposals)
    builder.add_node("load_approved_memories", load_approved_memories)
    builder.add_node("apply_memory_defaults", apply_memory_defaults)
    builder.add_node("search_preferred_brand", search_preferred_brand)
    builder.add_node("rank_offers", rank_offers)
    builder.add_node("optimize_basket", optimize_basket)
    builder.add_node("decide_replan", decide_replan)
    builder.add_node("search_alternatives", search_alternatives)
    builder.add_node("explain_result", explain_result)
    builder.add_node("persist_result", persist_result)

    builder.add_edge(START, "load_context")
    builder.add_edge("load_context", "parse_intent")
    builder.add_conditional_edges(
        "parse_intent",
        route_after_parse,
        {
            "persist_result": "persist_result",
            "extract_memory_proposals": "extract_memory_proposals",
            "load_approved_memories": "load_approved_memories",
        },
    )
    builder.add_edge("extract_memory_proposals", "persist_result")
    builder.add_edge("load_approved_memories", "apply_memory_defaults")
    builder.add_edge("apply_memory_defaults", "search_preferred_brand")
    builder.add_edge("search_preferred_brand", "rank_offers")
    builder.add_edge("rank_offers", "optimize_basket")
    builder.add_edge("optimize_basket", "decide_replan")
    builder.add_conditional_edges(
        "decide_replan",
        lambda s: (
            "search_alternatives"
            if (
                s.get("optimizer_result") is not None
                and not s["optimizer_result"].is_feasible
                and len(s.get("replan_log", [])) > 0
                and s.get("replan_log", [])[-1].get("attempt") == s.get("replan_count", 0)
                and int(s.get("replan_count", 0)) <= 2
                and len(s.get("offer_pass_map", {})) >= 0
                and any(
                    v > 1 for v in (s.get("offer_pass_map") or {}).values()
                ) is False
                and int(s.get("replan_count", 0)) == 1
                or (
                    int(s.get("replan_count", 0)) == 2
                    and max((s.get("offer_pass_map") or {}).values(), default=1) < 3
                )
            )
            else "explain_result"
        ),
        {
            "search_alternatives": "search_alternatives",
            "explain_result": "explain_result",
        },
    )
    builder.add_edge("search_alternatives", "rank_offers")
    builder.add_edge("explain_result", "persist_result")
    builder.add_edge("persist_result", END)
    return builder.compile()
