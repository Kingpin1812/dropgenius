"""/api/v1/pricing/* and product validation. Every role reads settings; only admins
change them."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import DbSession, require_roles
from app.models import User
from app.schemas.validation import AssumptionsIn, AssumptionsOut
from app.services import validation

router = APIRouter(tags=["validation"])

Admin = Annotated[User, Depends(require_roles("admin"))]
Writer = Annotated[User, Depends(require_roles("admin", "operator"))]
Reader = Annotated[User, Depends(require_roles("admin", "operator", "viewer"))]


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


@router.get("/pricing/assumptions")
def get_assumptions(db: DbSession, user: Reader) -> AssumptionsOut:
    """The current pricing settings (the newest saved version)."""
    row = validation.current_assumptions(db)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No pricing settings yet")
    return AssumptionsOut.model_validate(row)


@router.put("/pricing/assumptions")
def put_assumptions(
    body: AssumptionsIn, request: Request, db: DbSession, user: Admin
) -> AssumptionsOut:
    """Admins only: save new pricing settings as a new version (old versions are kept)."""
    row = validation.save_assumptions(db, body, actor=user, request_id=_request_id(request))
    db.commit()
    return AssumptionsOut.model_validate(row)
