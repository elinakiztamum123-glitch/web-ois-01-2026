from fastapi import APIRouter, HTTPException

from app.auth import CurrentUser
from app.db import SessionDep
from app.outbox import stats

router = APIRouter(prefix="/api", tags=["Служебное"])


@router.get("/health", summary="Проверка работоспособности")
def health():
    return {"status": "ok"}


@router.get("/admin/outbox-stats", summary="Состояние очереди писем")
def outbox_stats(user: CurrentUser, session: SessionDep):
    if user.role != "admin":
        raise HTTPException(403, "Доступно только администратору")
    return stats(session)
