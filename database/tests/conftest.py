"""Pytest fixtures for database tests."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import AsyncIterator
from decimal import Decimal
from uuid import UUID

import pytest
import pytest_asyncio
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import dispose_engine, get_sessionmaker
from database.models import Conversation, ShoppingRequest, User
from database.repositories import (
    create_conversation,
    create_shopping_request,
    create_user,
    update_shopping_request,
)
from database.seed import seed_all

load_dotenv(override=False)

_TEST_DB_URL = os.environ.get("TEST_DATABASE_URL", "")
_DB_NAME = _TEST_DB_URL.rsplit("/", 1)[-1].split("?", 1)[0]
if not _TEST_DB_URL or not _DB_NAME.endswith("_test"):
    pytest.exit(
        f"TEST_DATABASE_URL must point to a database ending in '_test' (got: {_TEST_DB_URL!r})",
        returncode=1,
    )

os.environ["DATABASE_URL"] = _TEST_DB_URL
os.environ["DB_USE_NULLPOOL"] = "1"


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
async def session() -> AsyncIterator[AsyncSession]:
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as db_session:
        yield db_session


@pytest_asyncio.fixture
async def make_user(session: AsyncSession):
    counter = 0

    async def _factory(
        email: str | None = None,
        password_hash: str = "hashed-pw",
        display_name: str = "Test User",
    ) -> User:
        nonlocal counter
        counter += 1
        em = email or f"user{counter}@example.com"
        user = await create_user(session, em, password_hash, display_name)
        await session.commit()
        return user

    return _factory


@pytest_asyncio.fixture
async def make_conversation(session: AsyncSession):
    async def _factory(user: User, title: str = "Test Conversation") -> Conversation:
        conv = await create_conversation(session, user.id, title)
        await session.commit()
        return conv

    return _factory


@pytest_asyncio.fixture
async def make_awaiting_request(session: AsyncSession, make_conversation):
    async def _factory(
        user: User,
        offer_id: UUID = UUID("00000000-0000-4000-8000-000000000103"),
        grand_total: Decimal = Decimal("2070.00"),
    ) -> ShoppingRequest:
        conv = await make_conversation(user)
        req = await create_shopping_request(
            session, user.id, conv.id, "Find running shoes"
        )
        req = await update_shopping_request(
            session,
            user.id,
            req.id,
            status="awaiting_approval",
            approval_status="pending",
            result={
                "selected_offer": {"offer_id": str(offer_id)},
                "grand_total": f"{grand_total:.2f}",
            },
        )
        await session.commit()
        return req

    return _factory
