from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.audit.router import router as audit_router
from app.auth.router import router as auth_router
from app.collections.router import router as collections_router
from app.core.config import settings
from app.core.errors import ErrorResponse, register_error_handlers
from app.core.logs import log_requests, setup_logging
from app.dashboards.router import router as dashboards_router
from app.datasources.router import router as datasources_router
from app.fields.router import router as fields_router
from app.files.router import router as files_router
from app.health.router import router as health_router
from app.jobs.router import router as jobs_router
from app.query.router import router as query_router
from app.questions.router import router as questions_router
from app.search.router import router as search_router
from app.users.router import router as users_router

_DOCS_PATHS = ("/docs", "/redoc", "/openapi.json")


def create_app() -> FastAPI:
    setup_logging(settings.LOG_LEVEL)
    app = FastAPI(
        title=settings.PROJECT_NAME,
        version=settings.VERSION,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        responses={
            422: {"model": ErrorResponse, "description": "So'rov ma'lumotlari noto'g'ri"},
            "default": {"model": ErrorResponse, "description": "Xato"},
        },
    )

    register_error_handlers(app)

    if settings.CORS_ORIGINS:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.CORS_ORIGINS,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
        )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        if settings.is_production:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        # Swagger UI CDN'dan yuklanadi, shuning uchun /docs'ga qat'iy CSP qo'yilmaydi
        if not request.url.path.startswith(_DOCS_PATHS):
            response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        return response

    # Oxirida qo'shiladi, shunda eng tashqi middleware bo'ladi va butun so'rovni o'lchaydi
    app.middleware("http")(log_requests)

    app.include_router(health_router, prefix=settings.API_PREFIX)
    app.include_router(auth_router, prefix=settings.API_PREFIX)
    app.include_router(users_router, prefix=settings.API_PREFIX)
    app.include_router(audit_router, prefix=settings.API_PREFIX)
    app.include_router(datasources_router, prefix=settings.API_PREFIX)
    app.include_router(files_router, prefix=settings.API_PREFIX)
    app.include_router(jobs_router, prefix=settings.API_PREFIX)
    app.include_router(query_router, prefix=settings.API_PREFIX)
    app.include_router(questions_router, prefix=settings.API_PREFIX)
    app.include_router(collections_router, prefix=settings.API_PREFIX)
    app.include_router(dashboards_router, prefix=settings.API_PREFIX)
    app.include_router(search_router, prefix=settings.API_PREFIX)
    app.include_router(fields_router, prefix=settings.API_PREFIX)
    return app


app = create_app()
