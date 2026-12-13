from fastapi import FastAPI

from app.api import (
    admin,
    appointments,
    auth,
    explanations,
    extraction,
    health,
    history,
    icd10,
    journals,
    patients,
    prescriptions,
    schedules,
    slots,
    visits,
)
from app.config import get_settings


def create_app() -> FastAPI:
    app = FastAPI(title=get_settings().app_name, version="0.1.0")
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(patients.router)
    app.include_router(prescriptions.router)
    app.include_router(visits.router)
    app.include_router(extraction.router)
    app.include_router(explanations.router)
    app.include_router(schedules.router)
    app.include_router(icd10.router)
    app.include_router(history.router)
    app.include_router(slots.router)
    app.include_router(appointments.router)
    app.include_router(admin.router)
    app.include_router(journals.router)
    return app


app = create_app()
