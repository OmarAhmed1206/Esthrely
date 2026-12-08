"""Pytest fixtures for backend tests."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv(override=False)

_TEST_DB_URL = os.environ.get("TEST_DATABASE_URL", "")
_DB_NAME = _TEST_DB_URL.rsplit("/", 1)[-1].split("?", 1)[0]
if not _TEST_DB_URL or not _DB_NAME.endswith("_test"):
    pytest.exit(
        f"TEST_DATABASE_URL must point to a database ending in '_test' (got: {_TEST_DB_URL!r})",
        returncode=1,
    )

os.environ["DATABASE_URL"] = _TEST_DB_URL
os.environ["AI_MOCK_MODE"] = "true"
os.environ["ALLOW_ANY_CATEGORY"] = "false"
os.environ["CATALOG_PROVIDER"] = "seed"
os.environ["DB_USE_NULLPOOL"] = "1"
os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-secret-key-at-least-32-characters-long",
)

from backend.main import app  # noqa: E402
from database.connection import dispose_engine, get_sessionmaker  # noqa: E402
from database.seed import seed_all  # noqa: E402


@pytest_asyncio.fixture(scope="session", autouse=True)
async def migrate_and_seed_test_db() -> AsyncIterator[None]:
    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "database/alembic.ini", "upgrade", "head"],
        check=True,
    )
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as session:
        await seed_all(session)
        await session.commit()
    await dispose_engine()
    yield
    await dispose_engine()


@pytest_asyncio.fixture(autouse=True)
async def clean_user_tables() -> AsyncIterator[None]:
    yield
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as session:
        await session.execute(text("TRUNCATE TABLE users RESTART IDENTITY CASCADE"))
        await session.commit()
    await dispose_engine()


@pytest_asyncio.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac


async def register_user(
    client: httpx.AsyncClient,
    email: str = "omar@example.com",
    password: str = "secret1234",
    display_name: str = "Omar",
) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "display_name": display_name,
            "email": email,
            "password": password,
        },
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
