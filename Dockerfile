FROM python:3.11-slim

WORKDIR /app

COPY pyproject.toml ./
COPY ai ./ai
COPY backend ./backend
COPY database ./database
COPY future ./future

RUN pip install --no-cache-dir --default-timeout=60 --retries=5 -e .

EXPOSE 8000

CMD ["sh", "-c", "alembic -c database/alembic.ini upgrade head && python -m database.seed && uvicorn backend.main:app --host 0.0.0.0 --port 8000"]
