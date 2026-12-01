"""Version 1 of the public API, mounted at /api/v1."""

from fastapi import APIRouter

from app.api.v1 import (
    ai,
    analytics,
    auth,
    cache,
    evals,
    listings,
    marketing,
    offers,
    products,
    research,
    store,
    suppliers,
    users,
    validation,
    workflows,
)
from app.api.v1.observer import router as observer_router

api_v1 = APIRouter()
api_v1.include_router(auth.router)
api_v1.include_router(users.router)
api_v1.include_router(products.router)
api_v1.include_router(suppliers.router)
api_v1.include_router(offers.router)
api_v1.include_router(validation.router)
api_v1.include_router(workflows.router)
api_v1.include_router(store.router)
api_v1.include_router(listings.router)
api_v1.include_router(marketing.router)
api_v1.include_router(ai.router)
api_v1.include_router(research.router)
api_v1.include_router(analytics.router)  # Phase 11a: sales analytics
api_v1.include_router(cache.router)  # Phase 10: research cache status and clearing
api_v1.include_router(evals.router)  # Phase 9: evaluation datasets and runs
api_v1.include_router(observer_router)  # Phase 8: traces of a run, Observer incidents
