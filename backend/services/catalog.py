"""Catalogue search wrapper (seed, SerpAPI, RapidAPI) and offer dictionary builder."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import NAMESPACE_URL, uuid5

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import get_settings
from database import repositories as repo
from database.repositories import OfferRow

_NUM_RE = re.compile(r"([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)")


def _parse_egp_decimal(raw: Any) -> Decimal | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float, Decimal)):
        try:
            val = Decimal(str(raw)).quantize(Decimal("0.01"))
            return val if val >= Decimal("0.00") else None
        except InvalidOperation:
            return None
    text = str(raw).strip()
    if not text:
        return None
    m = _NUM_RE.search(text)
    if not m:
        return None
    try:
        return Decimal(m.group(1).replace(",", "")).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def _build_query(intent: Any, brand: str | None) -> str:
    parts: list[str] = []
    search_text = getattr(intent, "search_text", None) or "running shoes"
    parts.append(search_text.strip())
    lowered = search_text.lower()
    req = dict(getattr(intent, "required_attributes", {}) or {})
    for val in req.values():
        s = str(val).strip()
        if s and s.lower() not in lowered:
            parts.append(s)
    if brand and brand.strip().lower() not in lowered:
        parts.append(brand.strip())
    return " ".join(parts)


async def _search_serpapi(intent: Any, brand: str | None) -> list[OfferRow]:
    settings = get_settings()
    if not settings.serpapi_api_key:
        raise RuntimeError("SERPAPI_API_KEY is required when CATALOG_PROVIDER=serpapi")

    q = _build_query(intent, brand)
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            "https://serpapi.com/search.json",
            params={
                "engine": "google_shopping",
                "q": q,
                "gl": "eg",
                "hl": "en",
                "api_key": settings.serpapi_api_key,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    now = datetime.now(UTC)
    req_attrs = dict(getattr(intent, "required_attributes", {}) or {})
    category = getattr(intent, "category", None) or "footwear"
    product_type = getattr(intent, "product_type", None) or "running_shoe"
    rows: list[OfferRow] = []

    for item in data.get("shopping_results", []):
        price = _parse_egp_decimal(item.get("extracted_price") or item.get("price"))
        if price is None:
            continue
        delivery_raw = item.get("delivery") or item.get("shipping") or ""
        delivery_fee = (
            Decimal("0.00")
            if not delivery_raw or "free" in str(delivery_raw).lower()
            else (_parse_egp_decimal(delivery_raw) or Decimal("0.00"))
        )
        url = str(item.get("link") or item.get("product_link") or "")
        seed_key = str(item.get("product_id") or url or item.get("title") or "")
        oid = uuid5(NAMESPACE_URL, f"serpapi:{seed_key}")
        store_name = str(item.get("source") or "Google Shopping")
        rows.append(
            OfferRow(
                offer_id=oid,
                product_id=uuid5(NAMESPACE_URL, f"serpapi:prod:{seed_key}"),
                product_name=str(item.get("title") or "Product"),
                brand=brand or str(item.get("brand") or store_name),
                category=category,
                product_type=product_type,
                store_id=uuid5(NAMESPACE_URL, f"serpapi:store:{store_name}"),
                store_name=store_name,
                is_simulated=False,
                price=price,
                currency="EGP",
                delivery_fee=delivery_fee,
                stock_status="in_stock",
                variant=req_attrs,
                product_url=url,
                checked_at=now,
                offer_active=True,
                product_active=True,
                store_active=True,
            )
        )
    return rows


async def _search_rapidapi(intent: Any, brand: str | None) -> list[OfferRow]:
    settings = get_settings()
    if not settings.rapidapi_key:
        raise RuntimeError("RAPIDAPI_KEY is required when CATALOG_PROVIDER=rapidapi")

    q = _build_query(intent, brand)
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            f"https://{settings.rapidapi_host}/search",
            headers={
                "X-RapidAPI-Key": settings.rapidapi_key,
                "X-RapidAPI-Host": settings.rapidapi_host,
            },
            params={"q": q, "country": "eg", "language": "en", "limit": "15"},
        )
        resp.raise_for_status()
        payload = resp.json()

    raw_data = payload.get("data", {})
    items = raw_data.get("products", []) if isinstance(raw_data, dict) else raw_data
    now = datetime.now(UTC)
    req_attrs = dict(getattr(intent, "required_attributes", {}) or {})
    category = getattr(intent, "category", None) or "footwear"
    product_type = getattr(intent, "product_type", None) or "running_shoe"
    rows: list[OfferRow] = []

    for item in items or []:
        offer_obj = item.get("offer") or {}
        price = _parse_egp_decimal(
            offer_obj.get("price") or item.get("product_price") or item.get("price")
        )
        if price is None:
            continue
        shipping = offer_obj.get("shipping") or ""
        delivery_fee = (
            Decimal("0.00")
            if not shipping or "free" in str(shipping).lower()
            else (_parse_egp_decimal(shipping) or Decimal("0.00"))
        )
        url = str(
            offer_obj.get("offer_page_url")
            or item.get("product_page_url")
            or item.get("link")
            or ""
        )
        seed_key = str(item.get("product_id") or url or item.get("product_title") or "")
        oid = uuid5(NAMESPACE_URL, f"rapidapi:{seed_key}")
        store_name = str(offer_obj.get("store_name") or item.get("store_name") or "Online Store")
        rows.append(
            OfferRow(
                offer_id=oid,
                product_id=uuid5(NAMESPACE_URL, f"rapidapi:prod:{seed_key}"),
                product_name=str(item.get("product_title") or item.get("title") or "Product"),
                brand=brand or str(item.get("brand") or store_name),
                category=category,
                product_type=product_type,
                store_id=uuid5(NAMESPACE_URL, f"rapidapi:store:{store_name}"),
                store_name=store_name,
                is_simulated=False,
                price=price,
                currency="EGP",
                delivery_fee=delivery_fee,
                stock_status="in_stock",
                variant=req_attrs,
                product_url=url,
                checked_at=now,
                offer_active=True,
                product_active=True,
                store_active=True,
            )
        )
    return rows


async def find_candidates(
    session: AsyncSession, intent: Any, brand: str | None
) -> list[OfferRow]:
    req = dict(getattr(intent, "required_attributes", {}) or {})
    explicit_brand = req.pop("brand", None)
    effective_brand = explicit_brand or brand
    provider = get_settings().catalog_provider

    if provider == "serpapi":
        return await _search_serpapi(intent, effective_brand)
    if provider == "rapidapi":
        return await _search_rapidapi(intent, effective_brand)

    product_type = getattr(intent, "product_type", None) or "running_shoe"
    excluded = dict(getattr(intent, "excluded_attributes", {}) or {})
    return await repo.search_offers(
        session,
        product_type=product_type,
        required_attributes=req,
        brand=effective_brand,
        excluded_attributes=excluded,
    )


def offer_to_dict(
    row: OfferRow,
    total: Decimal,
    search_pass: int,
    within_budget: bool,
    rank: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "offer_id": str(row.offer_id),
        "product_id": str(row.product_id),
        "product_name": row.product_name,
        "brand": row.brand,
        "category": row.category,
        "product_type": row.product_type,
        "store_id": str(row.store_id),
        "store_name": row.store_name,
        "is_simulated": row.is_simulated,
        "price": f"{row.price:.2f}",
        "currency": row.currency,
        "delivery_fee": f"{row.delivery_fee:.2f}",
        "total": f"{total:.2f}",
        "stock_status": row.stock_status,
        "variant": dict(row.variant),
        "product_url": row.product_url,
        "search_pass": search_pass,
        "within_budget": within_budget,
        "relevance_score": rank.get("relevance_score") if rank else None,
        "relevance_reason": rank.get("reason") if rank else None,
    }
