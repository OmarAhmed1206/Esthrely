"""FastAPI application entry point for ShopWise AI."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.config import get_settings
from backend.routes import account, auth, cart, memory, orders, shopping
from database.connection import dispose_engine, get_sessionmaker
from database.repositories import ConflictError, NotFoundError, mark_stale_requests_failed


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as session:
        await mark_stale_requests_failed(session)
        await session.commit()
    try:
        yield
    finally:
        await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="ShopWise AI", version="0.1.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(NotFoundError)
    async def not_found_handler(request: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": str(exc)},
        )

    @app.exception_handler(ConflictError)
    async def conflict_handler(request: Request, exc: ConflictError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": str(exc)},
        )

    @app.exception_handler(Exception)
    async def unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error"},
        )

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {
            "status": "ok",
            "ai_mode": "mock" if get_settings().ai_mock_mode else "live",
        }

    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(account.router, prefix="/api/v1")
    app.include_router(memory.router, prefix="/api/v1")
    app.include_router(shopping.router, prefix="/api/v1")
    app.include_router(orders.router, prefix="/api/v1")
    app.include_router(cart.router, prefix="/api/v1")
    return app


app = create_app()
