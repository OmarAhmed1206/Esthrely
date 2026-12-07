# ShopWise AI

Agentic AI shopping-management demo (v3.0).

## Owners
- **Frontend:** `frontend/**`, `docs/demo.md`
- **Backend:** `backend/**` (except `backend/tests/test_demo_flow.py`), `README.md`, `.env.example`, `.gitignore`, `pyproject.toml`, `docs/contracts.md`
- **Database:** `database/**`, `infra/docker-compose.yml`
- **AI Logic:** `ai/**`, `future/image_processing/README.md`, `docs/architecture.md`, `backend/tests/test_demo_flow.py`

## Setup & Run (see Part 1, P1.14 in the owner guides)
1. Create `.venv`, install `pip install -e ".[dev]"`, copy `.env.example` to `.env`.
2. Start PostgreSQL 16 (native or `docker compose --env-file .env -f infra/docker-compose.yml up -d db`).
3. Run migrations & seed:
   - `alembic -c database/alembic.ini upgrade head`
   - `python -m database.seed`
   - `python -m database.seed --verify`
4. Run Backend: `uvicorn backend.main:app --reload --port 8000`
5. Run Frontend: `cd frontend && npm install && npm run dev`
