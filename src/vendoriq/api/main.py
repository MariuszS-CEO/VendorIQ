"""FastAPI application factory."""

import logging
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

import vendoriq.api.models  # noqa: F401 - registers tables on Base.metadata
from vendoriq import __version__
from vendoriq.api.config import get_settings
from vendoriq.api.db import Base, get_engine
from vendoriq.api.routers import auth, portfolio, reports, vendors

DESCRIPTION = """
VendorIQ automates third-party vendor risk assessments: a vendor risk register, an explainable
scoring framework (criticality, country, privacy, contract and control gaps -> inherent and residual
risk), a versioned rules engine, heat maps, executive reports and a GRC export.

Scores use the VendorIQ internal methodology. They are management estimates, not an audit opinion,
a certification or legal advice.
"""

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    if settings.auto_create_schema:
        Base.metadata.create_all(get_engine())

    application = FastAPI(
        title="VendorIQ API",
        version=__version__,
        description=DESCRIPTION,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @application.middleware("http")
    async def security_headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        response: Response = await call_next(request)
        for key, value in SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)
        return response

    @application.get("/healthz", tags=["ops"], include_in_schema=False)
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/readyz", tags=["ops"], include_in_schema=False)
    def readyz() -> dict[str, str]:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ready"}

    for module in (auth, vendors, portfolio, reports):
        application.include_router(module.router)
    return application


app = create_app()
