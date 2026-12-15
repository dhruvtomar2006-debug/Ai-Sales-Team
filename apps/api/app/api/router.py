"""Top-level API v1 router aggregation."""

from fastapi import APIRouter

from app.api.routes import (
    agents,
    auth,
    batch3_phase7_phase8,
    batch5_phase10,
    company_brain,
    control,
    director,
    health,
    phase2_slice,
    phase3_phase4,
    phase5_phase6,
    providers,
    webdev_activation,
    workspace,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(company_brain.router)
api_router.include_router(agents.router)
api_router.include_router(director.router)
api_router.include_router(control.router)
api_router.include_router(providers.router)
api_router.include_router(workspace.router)
api_router.include_router(phase2_slice.router)
api_router.include_router(phase3_phase4.router)
api_router.include_router(phase5_phase6.router)
api_router.include_router(batch3_phase7_phase8.router)
api_router.include_router(batch5_phase10.router)
api_router.include_router(webdev_activation.router)
