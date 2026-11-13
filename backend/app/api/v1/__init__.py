"""Version 1 of the public API, mounted at /api/v1."""

from fastapi import APIRouter

from app.api.v1 import auth, users

api_v1 = APIRouter()
api_v1.include_router(auth.router)
api_v1.include_router(users.router)
