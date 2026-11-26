"""Shared test helpers."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from dropshop.services.auth import create_admin

PASSWORD = "correct horse battery"


def admin_headers(
    client: TestClient, db: Session, email: str = "owner@example.com"
) -> dict[str, str]:
    """Create an admin and log in; returns the Authorization header."""
    create_admin(db, email, PASSWORD)
    r = client.post("/api/v1/admin/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}
