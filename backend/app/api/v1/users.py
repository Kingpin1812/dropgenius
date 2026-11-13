"""/api/v1/users — user administration (admin only)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.api.deps import DbSession, require_roles
from app.models import User
from app.schemas.auth import UserOut
from app.schemas.users import UserCreate
from app.services.users import EmailAlreadyExists, create_user, list_users

router = APIRouter(prefix="/users", tags=["users"])

AdminUser = Annotated[User, Depends(require_roles("admin"))]


@router.post("", status_code=status.HTTP_201_CREATED)
def create(body: UserCreate, request: Request, db: DbSession, admin: AdminUser) -> UserOut:
    try:
        user = create_user(
            db,
            email=body.email,
            password=body.password,
            role=body.role,
            actor_user_id=admin.id,
            request_id=getattr(request.state, "request_id", None),
        )
    except EmailAlreadyExists:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="A user with this email already exists"
        ) from None
    db.commit()
    return UserOut.model_validate(user)


@router.get("")
def list_(
    db: DbSession,
    admin: AdminUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[UserOut]:
    return [UserOut.model_validate(u) for u in list_users(db, limit=limit, offset=offset)]
