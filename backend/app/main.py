from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    admin,
    appointments,
    auth,
    drugs,
    explanations,
    extraction,
    health,
    history,
    icd10,
    journals,
    patient_list,
    patients,
    prescriptions,
    schedules,
    slots,
    visits,
)
from app.api.deps import SESSION_HEADER
from app.config import get_settings
from app.security import check_secret


@asynccontextmanager
async def _startup(app: FastAPI):
    check_secret()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=_startup)
    # Sessions travel in the Authorization header, so no cookies are allowed across origins.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
        # Without this the frontend could not read the refreshed token or a file name.
        expose_headers=[SESSION_HEADER, "Content-Disposition"],
    )
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(patient_list.router)
    app.include_router(patients.router)
    app.include_router(prescriptions.router)
    app.include_router(visits.router)
    app.include_router(extraction.router)
    app.include_router(explanations.router)
    app.include_router(schedules.router)
    app.include_router(icd10.router)
    app.include_router(drugs.router)
    app.include_router(history.router)
    app.include_router(slots.router)
    app.include_router(appointments.router)
    app.include_router(admin.router)
    app.include_router(journals.router)
    return app


app = create_app()
