"""FlowPilot AI — FastAPI application entrypoint."""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import RequestContextMiddleware, configure_logging, get_logger
from app.core.rate_limit import RateLimitMiddleware

logger = get_logger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    # Register AI tools (import side effect) and capture the event loop
    # so sync code can push WebSocket events.
    import app.ai.tools.business_tools  # noqa: F401
    from app.ws.manager import ws_manager

    ws_manager.set_loop(asyncio.get_running_loop())
    logger.info("startup", environment=get_settings().environment)
    yield
    logger.info("shutdown")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="FlowPilot AI API",
        version="1.0.0",
        description="AI Business Operations Copilot — REST API",
        lifespan=lifespan,
        docs_url="/docs" if not settings.is_production else None,
        redoc_url=None,
    )

    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["x-request-id"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if settings.is_production:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=63072000; includeSubDomains"
            )
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(_request: Request, exc: AppError):
        return JSONResponse(status_code=exc.status_code, content=exc.to_payload())

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "VALIDATION_FAILED",
                    "message": "Request validation failed",
                    "details": jsonable_encoder(
                        [
                            {k: v for k, v in error.items() if k != "ctx"}
                            for error in exc.errors()[:10]
                        ]
                    ),
                }
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(_request: Request, exc: Exception):
        logger.exception("unhandled_error", error=str(exc))
        return JSONResponse(
            status_code=500,
            content={
                "error": {"code": "INTERNAL_ERROR", "message": "An unexpected error occurred"}
            },
        )

    @app.get("/healthz", tags=["health"])
    def healthz():
        return {"status": "ok"}

    from app.api.v1 import ai, auth, clients, documents, invoices, leads, meetings, projects, tasks
    from app.api.v1.misc_routes import (
        analytics_router,
        audit_router,
        automation_router,
        ml_router,
        notifications_router,
        org_router,
        search_router,
        ws_router,
    )

    prefix = settings.api_v1_prefix
    for router in (
        auth.router,
        leads.router,
        clients.router,
        projects.router,
        tasks.router,
        invoices.router,
        documents.router,
        ai.router,
        meetings.router,
        analytics_router,
        notifications_router,
        audit_router,
        search_router,
        automation_router,
        org_router,
        ml_router,
    ):
        app.include_router(router, prefix=prefix)
    app.include_router(ws_router)
    return app


app = create_app()
