"""LLM balances — OpenRouter, NanoGPT and the ChatGPT plan, for Personal's
Balances tab: the last figures, and their history for its charts.

The asking is done every minute by the public-IP loop (see
api/services/balances.py); the route only reports what it last heard.
Opt-in: only users with `permissions.balances` see it.
"""
from fastapi import APIRouter, Depends, Query

from api.auth import require_permission
from api.services import balances

router = APIRouter(prefix="/api/balances", tags=["balances"])

VERSION_NAMES = ["balances"]


def init() -> None:
    balances.init_db()


def versions(user: str | None) -> dict[str, int]:
    return {"balances": balances.version()}


@router.get("")
def status(days: int = Query(30, ge=1, le=365), _user: str = Depends(require_permission("balances"))):
    return {"now": balances.status(), **balances.history(days)}
