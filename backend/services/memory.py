"""Memory validation, sanitization, label formatting, and use cases."""

from __future__ import annotations

import json
import re
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

try:
    from ai.service import looks_sensitive
except ImportError:
    _SENSITIVE_RE = re.compile(
        r"(\b\d{13,19}\b|\bcvv\b|\bcvc\b|\bpassword\b|\bpasscode\b|"
        r"\bapi[_\s-]?key\b|\bsecret\b|\btoken\b|\biban\b|\bssn\b)",
        re.IGNORECASE,
    )

    def looks_sensitive(text: str) -> bool:
        return bool(_SENSITIVE_RE.search(text or ""))
from backend.schemas import ActiveMemoryOut, MemoryProposalOut, MemoryUpdate
from database import repositories as repo

_ALLOWED_KEYS = {"footwear.size", "footwear.color", "footwear.preferred_brand"}
_ALLOWED_SIZE_SYSTEMS = {"EU", "US", "UK"}
_ALLOWED_COLORS = {"black", "white"}
_ALLOWED_BRANDS = {"Adidas", "Puma", "New Balance"}


def memory_label(
    memory_key: str, value: dict[str, Any], constraint_type: str
) -> str:
    if memory_key == "footwear.size":
        return f"{value.get('system', '')} {value.get('value', '')}".strip()
    val = str(value.get("value", ""))
    if constraint_type == "preferred":
        return f"{val} preferred"
    return val.capitalize()


def validate_memory_payload(
    memory_key: str,
    category: str,
    value: dict[str, Any],
    constraint_type: str,
) -> dict[str, Any]:
    if category != "footwear" or memory_key not in _ALLOWED_KEYS:
        raise ValueError("Unsupported memory category or key")
    if constraint_type not in {"required", "preferred"}:
        raise ValueError("Invalid constraint_type")
    if not isinstance(value, dict):
        raise ValueError("Memory value must be a JSON object")
    if len(json.dumps(value)) > 500:
        raise ValueError("Memory value JSON exceeds 500 characters")

    if memory_key == "footwear.size":
        if set(value.keys()) != {"value", "system"}:
            raise ValueError("Size memory must have exactly 'value' and 'system'")
        val = value.get("value")
        sys_val = value.get("system")
        if not isinstance(val, str) or not re.fullmatch(r"[0-9]{1,3}", val):
            raise ValueError("Size value must be 1-3 digits")
        if sys_val not in _ALLOWED_SIZE_SYSTEMS:
            raise ValueError("Size system must be EU, US, or UK")
        return {"value": val, "system": sys_val}

    if memory_key == "footwear.color":
        if set(value.keys()) != {"value"} or value.get("value") not in _ALLOWED_COLORS:
            raise ValueError("Color must be 'black' or 'white'")
        return {"value": value["value"]}

    if set(value.keys()) != {"value"} or value.get("value") not in _ALLOWED_BRANDS:
        raise ValueError("Preferred brand must be Adidas, Puma, or New Balance")
    return {"value": value["value"]}


def sanitize_candidates(candidates: list[Any]) -> list[dict[str, Any]]:
    clean: list[dict[str, Any]] = []
    for cand in candidates:
        data = cand.model_dump() if hasattr(cand, "model_dump") else dict(cand)
        try:
            validated_val = validate_memory_payload(
                data.get("memory_key", ""),
                data.get("category", ""),
                data.get("value", {}),
                data.get("constraint_type", ""),
            )
        except ValueError:
            continue

        evidence = str(data.get("evidence_text", ""))
        reason = str(data.get("reason", ""))
        if (
            looks_sensitive(evidence)
            or looks_sensitive(reason)
            or looks_sensitive(json.dumps(validated_val))
        ):
            continue

        clean.append(
            {
                "memory_key": data["memory_key"],
                "category": data["category"],
                "value": validated_val,
                "constraint_type": data["constraint_type"],
                "evidence_text": evidence,
                "reason": reason,
            }
        )
    return clean


def validate_applied_ids(
    applied_ids: list[str], approved_memories: list[dict[str, Any]]
) -> list[UUID]:
    valid_set = {str(m["id"]) for m in approved_memories}
    result: list[UUID] = []
    seen: set[str] = set()
    for mid in applied_ids:
        s = str(mid)
        if s in valid_set and s not in seen:
            seen.add(s)
            result.append(UUID(s))
    return result


async def store_proposals(
    session: AsyncSession,
    user_id: UUID,
    conversation_id: UUID | None,
    candidates: list[dict[str, Any]],
) -> list[MemoryProposalOut]:
    rows = await repo.create_memory_proposals(
        session, user_id, conversation_id, candidates
    )
    await session.commit()
    return [MemoryProposalOut.model_validate(r) for r in rows]


async def list_active(
    session: AsyncSession, user_id: UUID
) -> list[ActiveMemoryOut]:
    rows = await repo.list_active_memories(session, user_id)
    return [
        ActiveMemoryOut(
            id=r.id,
            memory_key=r.memory_key,
            category=r.category,
            value=r.value,
            constraint_type=r.constraint_type,
            label=memory_label(r.memory_key, r.value, r.constraint_type),
            source=r.source,
            consented_at=r.consented_at,
            last_used_at=r.last_used_at,
        )
        for r in rows
    ]


async def list_proposals(
    session: AsyncSession, user_id: UUID
) -> list[MemoryProposalOut]:
    rows = await repo.list_pending_memory_proposals(session, user_id)
    return [MemoryProposalOut.model_validate(r) for r in rows]


async def accept(
    session: AsyncSession, user_id: UUID, proposal_id: UUID
) -> dict[str, Any]:
    mem = await repo.accept_memory_proposal(session, user_id, proposal_id)
    await session.commit()
    return {
        "proposal_id": proposal_id,
        "memory_id": mem.id,
        "status": "active",
    }


async def reject(
    session: AsyncSession, user_id: UUID, proposal_id: UUID
) -> dict[str, Any]:
    await repo.reject_memory_proposal(session, user_id, proposal_id)
    await session.commit()
    return {"proposal_id": proposal_id, "status": "rejected"}


async def edit(
    session: AsyncSession,
    user_id: UUID,
    memory_id: UUID,
    body: MemoryUpdate,
) -> ActiveMemoryOut:
    existing = [
        m for m in await repo.list_active_memories(session, user_id) if m.id == memory_id
    ]
    if not existing:
        raise repo.NotFoundError("Active memory not found")
    target = existing[0]
    validated_val = validate_memory_payload(
        target.memory_key, target.category, body.value, body.constraint_type
    )
    updated = await repo.update_memory(
        session, user_id, memory_id, validated_val, body.constraint_type
    )
    await session.commit()
    return ActiveMemoryOut(
        id=updated.id,
        memory_key=updated.memory_key,
        category=updated.category,
        value=updated.value,
        constraint_type=updated.constraint_type,
        label=memory_label(
            updated.memory_key, updated.value, updated.constraint_type
        ),
        source=updated.source,
        consented_at=updated.consented_at,
        last_used_at=updated.last_used_at,
    )


async def delete(
    session: AsyncSession, user_id: UUID, memory_id: UUID
) -> dict[str, Any]:
    await repo.deactivate_memory(session, user_id, memory_id)
    await session.commit()
    return {"memory_id": memory_id, "status": "deleted"}
