"""Catalogue search wrapper (seed, SerpAPI, RapidAPI) and offer dictionary builder."""

from __future__ import annotations

import asyncio
import html
import json
import logging
import os
import re
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse
from uuid import NAMESPACE_URL, uuid5

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import get_settings
from database import repositories as repo
from database.repositories import OfferRow

logger = logging.getLogger("shopwise.catalog")

_NUM_RE = re.compile(r"([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)")
_MIN_VALID_EGP_PRICE = Decimal("5.00")
_CURRENCY_PRICE_RES = (
    re.compile(
        r"(?:egp|l\.e\.?|le\b|ج\.م\.?|جنيه)\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)",
        re.IGNORECASE,
    ),
    re.compile(
        r"([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)\s*(?:egp|l\.e\.?|le\b|ج\.م\.?|جنيه|egyptian\s+pounds?|pounds?)",
        re.IGNORECASE,
    ),
)
_NON_RETAIL_HOSTS = frozenset(
    {
        "wikipedia.org",
        "en.wikipedia.org",
        "ar.wikipedia.org",
        "youtube.com",
        "youtu.be",
        "wikihow.com",
        "reddit.com",
        "quora.com",
        "facebook.com",
        "instagram.com",
        "tiktok.com",
        "pinterest.com",
        "x.com",
        "twitter.com",
    }
)


_GENERIC_LISTING_PATHS = ("/s", "/search", "/catalogsearch", "/shop", "/products", "/categories")


_HIGH_VALUE_KEYWORDS = frozenset(
    {
        "tv", "television", "oled", "qled", "laptop", "macbook", "notebook",
        "iphone", "smartphone", "ipad", "tablet", "playstation", "ps5", "xbox",
        "monitor", "refrigerator", "fridge", "washing_machine", "air_conditioner",
        "تلفزيون", "شاشة", "لابتوب", "موبايل", "ايفون", "ثلاجة", "غسالة", "تكييف",
    }
)
_ACCESSORY_KEYWORDS = frozenset(
    {
        "case", "cover", "screen protector", "tempered glass", "cable", "charger",
        "adapter", "remote", "wall mount", "stand", "sticker", "skin", "sleeve",
        "جراب", "اسكرينة", "كابل", "شاحن", "ريموت", "حامل", "ستيكر",
    }
)


def _is_legitimate_offer(title: str, price: Decimal, url: str, intent: Any) -> bool:
    if price < _MIN_VALID_EGP_PRICE:
        return False
    if url and not _is_retail_url(url):
        return False
    prod_type = str(getattr(intent, "product_type", "") or "").lower()
    search_txt = str(getattr(intent, "search_text", "") or "").lower()
    combined_q = f"{prod_type} {search_txt}"
    title_low = (title or "").lower()

    is_high_value = any(k in combined_q for k in _HIGH_VALUE_KEYWORDS)
    if is_high_value:
        if price < Decimal("500.00"):
            return False
        user_wants_accessory = any(k in combined_q for k in _ACCESSORY_KEYWORDS)
        if not user_wants_accessory and any(k in title_low for k in _ACCESSORY_KEYWORDS):
            return False
    return True


def _is_retail_url(url: str) -> bool:
    parsed = urlparse(url)
    host = (parsed.netloc or "").lower().removeprefix("www.")
    if not host:
        return False
    if any(host == bad or host.endswith(f".{bad}") for bad in _NON_RETAIL_HOSTS):
        return False
    path = (parsed.path or "").strip().rstrip("/").lower()
    # Reject bare store homepages (e.g. https://amazon.eg/) — require an actual product path
    if not path and not parsed.query:
        return False
    if path in _GENERIC_LISTING_PATHS:
        return False
    return True


def _parse_snippet_currency_price(text: str) -> Decimal | None:
    for regex in _CURRENCY_PRICE_RES:
        m = regex.search(text or "")
        if not m:
            continue
        val = _parse_egp_decimal(m.group(1))
        if val is not None and val >= _MIN_VALID_EGP_PRICE:
            return val
    return None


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
        logger.warning("SERPAPI_API_KEY missing; falling back to web search")
        return await _search_web(intent, brand)

    q = _build_query(intent, brand)
    used_query = q
    lang = "ar" if getattr(intent, "language", "en") == "ar" else "en"
    data: dict[str, Any] = {}
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                "https://serpapi.com/search.json",
                params={
                    "engine": "google_shopping",
                    "q": q,
                    "gl": "eg",
                    "hl": lang,
                    "api_key": settings.serpapi_api_key,
                },
            )
            resp.raise_for_status()
            data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("SerpAPI google_shopping failed (%s)", type(exc).__name__)

    now = datetime.now(UTC)
    req_attrs = dict(getattr(intent, "required_attributes", {}) or {})
    category = getattr(intent, "category", None) or "general"
    product_type = getattr(intent, "product_type", None) or "product"
    rows: list[OfferRow] = []

    for item in data.get("shopping_results", []):
        price = _parse_egp_decimal(item.get("extracted_price") or item.get("price"))
        if price is None:
            continue
        url = str(item.get("link") or item.get("product_link") or "").strip()
        title = str(item.get("title") or "Product").strip()
        if not _is_legitimate_offer(title, price, url, intent):
            continue
        delivery_raw = item.get("delivery") or item.get("shipping") or ""
        delivery_fee = (
            Decimal("0.00")
            if not delivery_raw or "free" in str(delivery_raw).lower()
            else (_parse_egp_decimal(delivery_raw) or Decimal("0.00"))
        )
        seed_key = str(item.get("product_id") or url or title)
        oid = uuid5(NAMESPACE_URL, f"serpapi:{seed_key}")
        store_name = str(item.get("source") or "Online Store").strip()
        variant = dict(req_attrs)
        extensions = item.get("extensions")
        if isinstance(extensions, list) and extensions:
            variant["highlights"] = ", ".join(str(x) for x in extensions[:4] if x)
        rows.append(
            OfferRow(
                offer_id=oid,
                product_id=uuid5(NAMESPACE_URL, f"serpapi:prod:{seed_key}"),
                product_name=title,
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
                variant=variant,
                product_url=url,
                checked_at=now,
                offer_active=True,
                product_active=True,
                store_active=True,
                search_query=used_query,
            )
        )

    if len(rows) >= 3:
        return rows

    # Secondary SerpAPI organic Google search across all web stores if shopping_results is sparse
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            org_resp = await client.get(
                "https://serpapi.com/search.json",
                params={
                    "engine": "google",
                    "q": f"{q} price EGP",
                    "gl": "eg",
                    "hl": lang,
                    "num": "10",
                    "api_key": settings.serpapi_api_key,
                },
            )
            org_resp.raise_for_status()
            org_data = org_resp.json()
            organic = [
                {
                    "title": str(r.get("title") or ""),
                    "url": str(r.get("link") or ""),
                    "snippet": str(r.get("snippet") or ""),
                }
                for r in org_data.get("organic_results", [])
                if r.get("link")
            ]
            if organic:
                org_rows = await _rows_from_search_results(
                    intent, q, f"{q} price EGP", brand, organic
                )
                seen_urls = {r.product_url for r in rows}
                for r in org_rows:
                    if r.product_url not in seen_urls:
                        seen_urls.add(r.product_url)
                        rows.append(r)
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("SerpAPI organic fallback failed (%s)", type(exc).__name__)

    return rows or await _search_web(intent, brand)


async def _search_rapidapi(intent: Any, brand: str | None) -> list[OfferRow]:
    settings = get_settings()
    if not settings.rapidapi_key:
        logger.warning("RAPIDAPI_KEY missing; falling back to web search")
        return await _search_web(intent, brand)

    q = _build_query(intent, brand)
    used_query = q
    try:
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
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("RapidAPI request failed (%s); falling back to web search", type(exc).__name__)
        return await _search_web(intent, brand)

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
                search_query=used_query,
            )
        )
    return rows


_DDG_LINK_RE = re.compile(
    r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.S
)
_DDG_SNIPPET_RE = re.compile(
    r'class="result__snippet"[^>]*>(.*?)</a>', re.S
)
_TAG_RE = re.compile(r"<[^>]+>")


_DDG_LITE_LINK_RE = re.compile(
    r'<a[^>]*href="([^"]+)"[^>]*class=[\'"]result-link[\'"][^>]*>(.*?)</a>|'
    r'<a[^>]*class=[\'"]result-link[\'"][^>]*href="([^"]+)"[^>]*>(.*?)</a>',
    re.S,
)
_DDG_LITE_SNIPPET_RE = re.compile(
    r'<td[^>]*class=[\'"]result-snippet[\'"][^>]*>(.*?)</td>',
    re.S,
)


_SCRIPT_STYLE_RE = re.compile(
    r"<script[^>]*>.*?</script>|<style[^>]*>.*?</style>|<svg[^>]*>.*?</svg>",
    re.S | re.IGNORECASE,
)
_ASIN_RE = re.compile(r"\b(B0[A-Z0-9]{8})\b")
_PRICENA_BTN_RE = re.compile(
    r'data-productname="([^"]+)"[^>]*data-storename="([^"]*)"[^>]*data-src="([^"]+)"',
    re.S,
)
_2B_ITEM_RE = re.compile(
    r'<a[^>]*class="[^"]*product-item-link[^"]*"[^>]*href="([^"]+)"[^>]*>(.*?)</a>.*?data-price-amount="([0-9.]+)"',
    re.S,
)


def _clean_html_text(raw: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAG_RE.sub(" ", raw))).strip()


def _unwrap_search_url(raw_url: str) -> str:
    clean_url = html.unescape(raw_url).strip()
    if clean_url.startswith("//"):
        clean_url = f"https:{clean_url}"
    if "duckduckgo.com/l/" in clean_url and "uddg=" in clean_url:
        uddg = parse_qs(urlparse(clean_url).query).get("uddg", [""])[0]
        if uddg:
            clean_url = unquote(uddg).strip()
    return clean_url


_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,ar;q=0.8",
}


async def _fetch_ddg_results(query: str, limit: int = 8) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    seen_urls: set[str] = set()

    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(4.5, connect=2.5),
            follow_redirects=True,
        ) as client:
            resp = await client.post(
                "https://html.duckduckgo.com/html/",
                data={"q": query},
                headers=_BROWSER_HEADERS,
            )
            if resp.status_code == 200:
                body = resp.text
                links = _DDG_LINK_RE.findall(body)
                snippets = _DDG_SNIPPET_RE.findall(body)
                for idx, (url, title_html) in enumerate(links):
                    clean_url = _unwrap_search_url(url)
                    if not clean_url.startswith(("http://", "https://")) or clean_url in seen_urls:
                        continue
                    seen_urls.add(clean_url)
                    snippet_html = snippets[idx] if idx < len(snippets) else ""
                    results.append(
                        {
                            "title": _clean_html_text(title_html),
                            "url": clean_url,
                            "snippet": _clean_html_text(snippet_html),
                        }
                    )
                    if len(results) >= limit:
                        return results
    except httpx.ConnectTimeout:
        logger.warning("DuckDuckGo HTML search failed (ConnectTimeout)")
        return []
    except httpx.HTTPError as exc:
        logger.warning("DuckDuckGo HTML search failed (%s)", type(exc).__name__)
        return []

    return results


async def _extract_web_offers_with_llm(
    query: str, search_results: list[dict[str, str]], brand: str | None
) -> list[dict[str, Any]]:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    mock_mode = os.environ.get("AI_MOCK_MODE", "false").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    if not api_key or mock_mode or not search_results:
        return []

    try:
        from google import genai
        from google.genai import types
    except ImportError:
        return []

    model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
    prompt = json.dumps(
        {
            "task": (
                "Extract up to 5 legitimate, real purchasable product offers from these live web search results that ACTUALLY MATCH the requested product. "
                "STRICT RELEVANCE: ONLY include products that ARE the exact item requested in 'query' (e.g. if query is tomatoes/طماطم, ONLY include actual tomatoes — NEVER include kitchen scales, charcoal, colanders, or unrelated items that merely share a unit word like 'kg' or 'كيلو'). "
                "ONLY include direct online store/retailer PRODUCT pages (skip Wikipedia, blogs, recipes, social media, news, homepages, or generic search pages). "
                "Each item MUST keep the exact direct product 'url' from search_results (never invent URLs). "
                "Provide price_egp as a realistic Egyptian retail price in EGP (>= 5.00 EGP; convert USD/EUR if needed, or estimate realistic EGP retail price if snippet omits price). "
                "NEVER confuse package size, weight, volume, or fat percentage (such as 1L, 1 kg, 1 pack, 2%) with the price. "
                "Also extract a 'specifications' object with ALL detailed technical specs found or known for the exact product model "
                "(e.g. for TVs: panel_type [OLED/QLED/LED], screen_size, resolution, processor_motherboard, refresh_rate, smart_os, ports; "
                "for electronics: cpu, ram, storage, display, battery; for other products: size, color, material, weight/volume). "
                "Return JSON array of objects with keys: product_name, brand, store_name, price_egp, delivery_fee_egp, url, specifications."
            ),
            "query": query,
            "preferred_brand": brand,
            "search_results": search_results,
        },
        ensure_ascii=False,
    )
    client = genai.Client(api_key=api_key)
    try:
        resp = await client.aio.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.1,
                response_mime_type="application/json",
            ),
        )
        data = json.loads(resp.text or "[]")
        if isinstance(data, dict):
            data = data.get("offers") or data.get("items") or []
        return data if isinstance(data, list) else []
    except Exception:
        return []


async def _rows_from_search_results(
    intent: Any,
    q: str,
    used_query: str,
    brand: str | None,
    search_results: list[dict[str, str]],
) -> list[OfferRow]:
    if not search_results:
        return []
    allowed_urls = {r["url"] for r in search_results}
    extracted = await _extract_web_offers_with_llm(q, search_results, brand)

    now = datetime.now(UTC)
    req_attrs = dict(getattr(intent, "required_attributes", {}) or {})
    category = getattr(intent, "category", None) or "general"
    product_type = getattr(intent, "product_type", None) or "product"
    rows: list[OfferRow] = []

    for item in extracted:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        if url not in allowed_urls or not _is_retail_url(url):
            continue
        price = _parse_egp_decimal(item.get("price_egp"))
        if price is None:
            continue
        product_name = str(item.get("product_name") or q).strip()
        if not _is_legitimate_offer(product_name, price, url, intent):
            continue
        delivery_fee = _parse_egp_decimal(item.get("delivery_fee_egp")) or Decimal("0.00")
        host = urlparse(url).netloc.removeprefix("www.") or "Official Store"
        store_name = str(item.get("store_name") or host).strip()
        item_brand = str(item.get("brand") or brand or store_name).strip()
        oid = uuid5(NAMESPACE_URL, f"web:{url}:{product_name}")
        raw_specs = item.get("specifications")
        merged_variant = dict(req_attrs)
        if isinstance(raw_specs, dict):
            for k, v in raw_specs.items():
                if v is not None and str(v).strip():
                    merged_variant[str(k)] = str(v).strip()
        rows.append(
            OfferRow(
                offer_id=oid,
                product_id=uuid5(NAMESPACE_URL, f"web:prod:{url}"),
                product_name=product_name,
                brand=item_brand,
                category=category,
                product_type=product_type,
                store_id=uuid5(NAMESPACE_URL, f"web:store:{store_name}"),
                store_name=store_name,
                is_simulated=False,
                price=price,
                currency="EGP",
                delivery_fee=delivery_fee,
                stock_status="in_stock",
                variant=merged_variant,
                product_url=url,
                checked_at=now,
                offer_active=True,
                product_active=True,
                store_active=True,
                search_query=used_query,
            )
        )

    if rows:
        return rows

    for sr in search_results[:8]:
        url = sr["url"]
        if not _is_retail_url(url):
            continue
        host = urlparse(url).netloc.removeprefix("www.") or "Online Store"
        price = _parse_snippet_currency_price(sr["snippet"])
        title = sr["title"][:120] or q
        if price is None or not _is_legitimate_offer(title, price, url, intent):
            continue
        oid = uuid5(NAMESPACE_URL, f"web:{url}")
        rows.append(
            OfferRow(
                offer_id=oid,
                product_id=uuid5(NAMESPACE_URL, f"web:prod:{url}"),
                product_name=title,
                brand=brand or host.split(".")[0].capitalize(),
                category=category,
                product_type=product_type,
                store_id=uuid5(NAMESPACE_URL, f"web:store:{host}"),
                store_name=host,
                is_simulated=False,
                price=price,
                currency="EGP",
                delivery_fee=Decimal("0.00"),
                stock_status="in_stock",
                variant=req_attrs,
                product_url=url,
                checked_at=now,
                offer_active=True,
                product_active=True,
                store_active=True,
                search_query=used_query,
            )
        )
    return rows


async def _search_web(intent: Any, brand: str | None) -> list[OfferRow]:
    q = _build_query(intent, brand)
    used_query = f"{q} official store price EGP"
    search_results = await _fetch_ddg_results(used_query, limit=8)
    if not search_results:
        used_query = q
        search_results = await _fetch_ddg_results(used_query, limit=8)
    return await _rows_from_search_results(intent, q, used_query, brand, search_results)


async def find_candidates(
    session: AsyncSession, intent: Any, brand: str | None
) -> list[OfferRow]:
    req = dict(getattr(intent, "required_attributes", {}) or {})
    explicit_brand = req.pop("brand", None)
    effective_brand = explicit_brand or brand
    settings = get_settings()
    provider = settings.catalog_provider

    if provider == "serpapi" or (provider == "web" and settings.serpapi_api_key):
        return await _search_serpapi(intent, effective_brand)
    if provider == "web":
        return await _search_web(intent, effective_brand)
    if provider == "rapidapi":
        return await _search_rapidapi(intent, effective_brand)

    product_type = getattr(intent, "product_type", None) or "running_shoe"
    excluded = dict(getattr(intent, "excluded_attributes", {}) or {})
    seeded = await repo.search_offers(
        session,
        product_type=product_type,
        required_attributes=req,
        brand=effective_brand,
        excluded_attributes=excluded,
    )
    settings = get_settings()
    if (
        not seeded
        and settings.allow_any_category
        and not settings.ai_mock_mode
        and os.environ.get("GEMINI_API_KEY", "").strip()
    ):
        return await _search_web(intent, effective_brand)
    return seeded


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
        "specifications": dict(row.variant),
        "product_url": row.product_url,
        "search_query": row.search_query,
        "search_pass": search_pass,
        "within_budget": within_budget,
        "relevance_score": rank.get("relevance_score") if rank else None,
        "relevance_reason": rank.get("reason") if rank else None,
    }
