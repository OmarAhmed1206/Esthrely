# ShopWise AI — Live Demo Script

## Prerequisites & Setup
- Backend running (`uvicorn backend.main:app --reload --port 8000`)
- Frontend running (`cd frontend; npm run dev` at `http://localhost:5173`)
- PostgreSQL seeded and verified (`python -m database.seed --verify` exits 0)
- Fresh demo account (e.g. `demo1@shopwise-demo.com`)

---

## Step-by-Step Script

1. **Register & Set Budget**
   - Open `http://localhost:5173` → Register `demo1@shopwise-demo.com`.
   - On Dashboard, set a **one-time** budget of **EGP 2,300.00**.

2. **Propose Memories (Consent)**
   - Go to **Shopping** → **New conversation**.
   - Send: *"Remember that my shoe size is EU 43, I only want black shoes, and Adidas is my first choice if the price allows."*
   - Three pending proposals appear (`footwear.size`, `footwear.color`, `footwear.preferred_brand`) with **"Nothing is remembered until you accept"**.

3. **Accept Memories**
   - Accept all three proposals (either inline or on the **Memory** page).
   - **Memory** page now shows `EU 43` (required), `Black` (required), and `Adidas preferred`.
   - *Talking point:* These live in PostgreSQL, not inside the LLM.

4. **Start Shopping Request**
   - Open a **New conversation** on **Shopping**.
   - Send: *"Find running shoes for me under my budget."*

5. **Narrate Live Progress (SSE)**
   - Memories retrieved (3) → Preferred-brand search (Adidas) →
     `"Cheapest valid total: EGP 2520.00 (over your EGP 2300.00 budget)"`
   - Replanning: `"Relaxing soft preference brand: Adidas (attempt 1 of 2)"` → Broadened search →
     `"Cheapest valid total: EGP 2070.00 (within budget)"`

6. **Inspect Result**
   - Memory chips: `EU 43 · Black · Adidas preferred`.
   - Relaxation banner: Adidas relaxed; required size EU 43 and colour black kept.
   - Five compared offers across SportZone / RunnerHub / DemoMart (Adidas offers at **EGP 2,520.00** and **EGP 2,550.00** are over budget).
   - Selected offer: **Puma Flyer Runner** at **SportZone**:
     - Subtotal: **EGP 1,990.00**
     - Delivery: **EGP 80.00**
     - Grand Total: **EGP 2,070.00**
     - Projected remaining after order: **EGP 230.00**
   - AI explanation shown below.

7. **Optional Override Check (Before Approving)**
   - In a **New conversation**, send: *"Show me white running shoes"*.
   - White colour overrides the saved black memory (shown in ignored memories), and **Runfalcon 5** white at **EGP 1,850.00** total is selected.

8. **Approve & Verify**
   - Return to the EU 43 black conversation and click **Approve** (*"Simulated purchase — no real payment"*).
   - Confirmation shows Order ID, total **EGP 2,070.00**, and remaining **EGP 230.00**.
   - **Orders** page shows the simulated order; **Dashboard** shows remaining **EGP 230.00**.

---

## Key Talking Points
- Memory is database-backed and strictly consented.
- The LLM interprets and explains, while Python (`Decimal`) performs every calculation.
- Replanning is bounded to at most 2 attempts.
- Stores, prices, and checkout are simulated; no real payments.
- Image processing is future scope; no LangGraph checkpointer (decision A3).

## Backup & Reset
- **Backup:** If live AI is unavailable, set `AI_MOCK_MODE=true`, restart the backend, and note the visible **`AI: MOCK`** badge in the UI.
- **Reset:** Register a fresh account.
