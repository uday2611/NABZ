from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from nabz import __version__
from nabz.asha import create_asha_router
from nabz.assist.routes import create_assist_router
from nabz.config import Settings
from nabz.database import AppMetadata, build_engine
from nabz.request_guard import RequestGuard
from nabz.research.provider import DifferentialResearchProvider
from nabz.research.routes import create_research_router
from nabz.schemas import Degraded, HealthResponse, Healthy
from nabz.triage.arbitration import SignalProvider
from nabz.triage.routes import create_triage_router
from nabz.triage.rules import load_rules
from nabz.triage.scenarios import load_scenarios


def create_app(
    settings: Settings | None = None,
    *,
    ml_provider: SignalProvider | None = None,
    llm_provider: SignalProvider | None = None,
    assist_transport: httpx.BaseTransport | None = None,
    research_provider: DifferentialResearchProvider | None = None,
) -> FastAPI:
    settings = settings or Settings()
    engine = build_engine(settings)
    rules = load_rules()
    scenarios = load_scenarios()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(
        title="NABZ API",
        version=__version__,
        description=(
            "SnowCode 2026 research prototype. Structured fictional demonstrations only. "
            "NABZ has no clinical validation."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(RequestGuard, settings=settings)
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=settings.allowed_hosts,
    )

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, __: RequestValidationError) -> JSONResponse:
        # Avoid returning raw values, arbitrary field names, or free-form instructions.
        return JSONResponse(
            status_code=422,
            content={"detail": "Invalid request; use documented fictional structured inputs"},
            headers={"Cache-Control": "no-store"},
        )

    app.include_router(
        create_triage_router(
            engine, rules, scenarios, ml_provider=ml_provider, llm_provider=llm_provider
        )
    )
    app.include_router(create_assist_router(settings, assist_transport))
    app.include_router(create_asha_router(engine, rules, scenarios))
    app.include_router(create_research_router(research_provider or DifferentialResearchProvider()))

    @app.get(
        "/health",
        response_model=HealthResponse,
        responses={503: {"model": Degraded, "description": "Database unavailable"}},
        tags=["system"],
    )
    def health(response: Response) -> HealthResponse:
        response.headers["Cache-Control"] = "no-store"
        try:
            with engine.connect() as connection:
                connection.execute(select(AppMetadata.key).limit(1))
        except SQLAlchemyError:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return Degraded(version=__version__)
        return Healthy(version=__version__)

    return app


app = create_app()
