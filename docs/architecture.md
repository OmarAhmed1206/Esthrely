# ShopWise AI — Architecture (one page)

Owner: AI Logic · Reviewed by: Backend · Contract: `docs/contracts.md` (P1.5–P1.13) · Demo: 10 Dec 2026

ShopWise AI is an agentic shopping-management **demo**: one natural-language request for one product (running shoes) over a seeded catalogue of three **simulated** stores. Nothing is bought for real; checkout is a simulation that happens only after the user clicks Approve.

## 1. Components

```text
 ┌──────────────┐  REST + SSE   ┌──────────────┐   compiled StateGraph   ┌──────────────────────────────┐
 │ React (Vite) │ ────────────▶ │   FastAPI    │ ──────────────────────▶ │  LangGraph (backend/agent.py) │
 │  frontend/   │ ◀──────────── │  backend/    │   (BackgroundTasks)     └───────┬──────────────────────┘
 └──────────────┘  Bearer JWT   └──────┬───────┘                                 │ calls, node by node
 never prices, never memory             │ repositories                            ▼
 never calls the AI directly            │                  ┌───────────────┬──────────────┬───────────────────┐
                                        │                  │  AI service   │  Catalogue   │ Optimizer (Python) │
                                        │                  │  ai/service.py│ search_offers│ compute_totals,    │
                                        │                  │  6 functions  │ (SQL filters)│ budget, cheapest   │
                                        ▼                  └───────┬───────┴──────┬───────┴─────────┬─────────┘
                                 ┌──────────────┐                  │ Gemini /     │                 │
                                 │ PostgreSQL 16│ ◀────────────────┴──────────────┴─────────────────┘
                                 │  database/   │   (only Backend/Database touch it; ai/ never does)
                                 └──────────────┘
```

`ai/` is a pure library: it never imports `backend` or `database` and never opens a database connection. Backend passes plain dicts and Pydantic objects in and gets validated objects out.

## 2. Request lifecycle

`POST /shopping-requests` stores the user message, creates the request (`queued`) and launches the graph in a FastAPI background task. Every node writes a `running` and a `completed` event to PostgreSQL **before** it is streamed over SSE (`/events`, replayable with `Last-Event-ID`). On `done` the frontend reads the persisted result with `GET /shopping-requests/{id}`.

| Node | AI function | If the AI call fails |
|---|---|---|
| `load_context` | – | – |
| `parse_intent` | `parse_request` | request `failed` |
| `extract_memory_proposals` (remember only) | `extract_memories` | request `failed` |
| `load_approved_memories` | – (database) | – |
| `apply_memory_defaults` | `apply_memories` | deterministic merge (never raises) |
| `search_preferred_brand` / `search_alternatives` | – (SQL) | – |
| `rank_offers` (once per search pass) | `rank_offers` | continue unranked |
| `optimize_basket` | – (Python) | – |
| `decide_replan` (≤ 2 times) | `propose_replan` | "no safe replan" → honest `infeasible` |
| `explain_result` | `explain_result` | template explanation + `uncertainty` note |
| `persist_result` | – | – |

Demo story: required `size=43, size_system=eu, color=black`, preferred `brand=Adidas`, budget EGP 2,300.00. Pass 1 (Adidas only) is infeasible (cheapest total 2520.00, shortfall 220.00); the AI may relax **only** the brand; pass 2 searches all brands and the optimizer picks offer `…0103` at 2070.00. After approval the remaining budget is 230.00.

## 3. Memory lifecycle — three different things

| Concept | Where it lives | Lifetime |
|---|---|---|
| **Short-term context** | the latest 10 messages of the *current* conversation (`messages` table) | one conversation |
| **Long-term memory** | user-approved rows in `user_memories` (PostgreSQL) | until the user edits/deletes it |
| **Graph state** | `ShoppingState`, in memory | one run of the graph (no checkpointer, see A3) |

The model itself is stateless; "remembering" is always real database data.

1. **Propose** — only when the user explicitly says remember/save/store. `extract_memories` returns candidates; a message like "I normally wear 43" is not consent. The model is not even called if the message looks sensitive (card number, password…).
2. **Validate** — a strict three-entry allowlist (`footwear.size` with `EU|US|UK`, `footwear.color` black/white, `footwear.preferred_brand` Adidas/Puma/New Balance). Anything else (e.g. Nike) is rejected; the evidence text must be a verbatim part of the user's message; `looks_sensitive()` is an extra filter.
3. **Consent** — candidates become `pending` proposals. **Only the user's Accept click** creates an active memory. The AI never saves anything.
4. **Apply** — in a *new* conversation Backend supplies the active memories; `apply_memories` fills only **missing** keys. The current message always wins (e.g. "white" ignores the colour memory; a stated size ignores the whole size memory and no size system is inferred). Memory never overrides budget, stock or prices.
5. **Control** — the user can edit or delete memories; rejected and deleted memories are never passed to the AI.

## 4. Boundary: what the AI does and what Python does

| The AI (Gemini, JSON mode) | Python / database (authoritative) |
|---|---|
| Understands the request; separates required, preferred and excluded attributes | Stores and verifies everything; enforces hard constraints after every AI answer |
| Proposes memories (allowlist only) | Activates memories only after the user accepts |
| Ranks supplied offers by relevance | Owns products, offers, stores, prices, delivery fees, stock, IDs, URLs |
| Proposes which **soft** preference to relax | Counts replans (max 2), validates the key, runs the search again |
| Writes the explanation (Arabic or English) | Computes `Decimal` totals, budget limit, shortfall; creates the simulated order |

Every AI answer passes a deterministic guard before use: attribute keys and values are whitelisted; budgets must appear in the message; applied memory IDs must be a subset of those supplied and equal their values; ranking keeps only supplied offer IDs; a replan may name only a relaxable key and `preserved_hard_constraints` is overwritten from the intent; each number in an explanation must exist in the verified facts (else regenerate once, then fall back to Backend's template). No AI schema has a price or total field.

`AI_MOCK_MODE=true` swaps the model for a deterministic rule-based provider (same schemas, same guards). Results then report `"ai_mode":"mock"` and the UI shows an "AI: MOCK" badge. Mock output is never presented as a live model result.

## 5. Decision A3 — no LangGraph checkpointer

We deliberately do **not** use a durable checkpointer (e.g. `AsyncPostgresSaver`). Request status, progress events and the final result are stored in PostgreSQL by Backend. If the server restarts while a run is in progress, that request is marked `failed` and there is no automatic resume; the user simply sends the request again (which creates a new request, A11).
*Why:* a checkpointer needs extra tables, state serialisation, resume semantics and their own tests — more risk than the 10 December deadline allows — while a whole run is targeted at 25 seconds or less, so a restart costs the user one retry, not lost work. Say this plainly in the presentation.

## 6. Decision A4 — one product per request

A request handles **one product, quantity 1**. The pure function `compute_totals()` already supports several lines and quantities (delivery fee charged once per store, unit-tested), but the AI, the graph and the UI deal with a single item. Multi-item baskets and multi-store packing are future work.

## 7. Known limitations and future work

- English is the tested path; Arabic and Egyptian-Franco understanding is best-effort (A9). A message that asks to remember **and** to shop is treated as remember-only (A10).
- The user's message is sent to the model for parsing, even if it contains sensitive text; the model is skipped only for memory extraction. Nothing sensitive is ever stored (strict allowlist plus `looks_sensitive()`).
- JWT in `sessionStorage` and a single-process server are demo-grade choices (A6, A7).
- **Future, not implemented:** image-based product search (`future/image_processing/README.md`), a durable checkpointer, multi-item baskets, monthly budget periods with rollover.
