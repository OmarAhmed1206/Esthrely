"""Async SQLAlchemy engine and session management."""

from __future__ import annotations

import os
from functools import lru_cache

from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool


def get_database_url() -> str:
    """Load .env (without overriding shell vars) and return DATABASE_URL."""
    load_dotenv(override=False)
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "DATABASE_URL environment variable is not set. "
            "Copy .env.example to .env and configure DATABASE_URL."
        )
    return url


@lru_cache(maxsize=1)
def get_engine() -> AsyncEngine:
    """Return a cached AsyncEngine, using NullPool when DB_USE_NULLPOOL == '1'."""
    url = get_database_url()
    if os.environ.get("DB_USE_NULLPOOL") == "1":
        return create_async_engine(url, pool_pre_ping=True, poolclass=NullPool)
    return create_async_engine(url, pool_pre_ping=True)


@lru_cache(maxsize=1)
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    """Return a cached async_sessionmaker bound to the cached engine."""
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def dispose_engine() -> None:
    """Dispose the cached engine (if any) and clear both caches."""
    if get_engine.cache_info().currsize > 0:
        engine = get_engine()
        await engine.dispose()
    get_sessionmaker.cache_clear()
    get_engine.cache_clear()
