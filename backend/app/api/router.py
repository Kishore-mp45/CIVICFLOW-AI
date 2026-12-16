from fastapi import APIRouter, Depends

from app.api.deps import verify_origin
from app.api.routes import (
    admin_audit,
    admin_policies,
    admin_users,
    analytics,
    auth,
    complaints,
    geo,
    geo_complaints,
    health,
    notifications,
    reference,
    reviews,
    work_orders,
    workflow,
)

api_router = APIRouter(prefix="/api/v1", dependencies=[Depends(verify_origin)])
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(admin_users.router)
api_router.include_router(admin_audit.router)
api_router.include_router(admin_policies.admin_router)
api_router.include_router(admin_policies.public_router)
api_router.include_router(reference.public_router)
api_router.include_router(reference.admin_router)
api_router.include_router(complaints.router)
api_router.include_router(geo.router)
api_router.include_router(geo_complaints.router)
api_router.include_router(reviews.router)
api_router.include_router(work_orders.router)
api_router.include_router(workflow.router)
api_router.include_router(analytics.router)
api_router.include_router(notifications.router)
