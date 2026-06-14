"""Privacy endpoint: delete all locally stored user data."""

from __future__ import annotations

from fastapi import APIRouter

from app.profile import repository

router = APIRouter(tags=["data"])


@router.delete("/data")
def delete_all() -> dict:
    repository.clear_all()
    return {"status": "deleted"}
