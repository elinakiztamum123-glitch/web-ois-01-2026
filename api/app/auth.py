import logging
from datetime import datetime, timedelta, timezone
from math import ceil
from typing import Annotated

from fastapi import Request, HTTPException, status, Depends
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db import SessionDep
from app.models import User, AuthSession, Club, FailedLogin
from app.security import SESSION_COOKIE, token_digest, verify_password

logger = logging.getLogger("app.auth")


def get_optional_user(request: Request, session: SessionDep) -> User | None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        user = session.scalar(select(User).join(AuthSession).where(
            AuthSession.token_hash == token_digest(token),
            AuthSession.expires_at > datetime.now(timezone.utc),
            User.is_active.is_(True),
        ))
        if user is not None:
            return user
    return None


OptionalUser = Annotated[User | None, Depends(get_optional_user)]


def get_current_user(user: OptionalUser) -> User:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Нужно войти в систему")
    return user

CurrentUser = Annotated[User, Depends(get_current_user)]

def can_manage(user: User | None, club: Club) -> bool:
    if user is None:
        return False
    return user.role == "admin" or (user.role == "organizer" and club in user.clubs)


def ensure_can_manage(user: User, club: Club) -> None:
    if can_manage(user, club):
        return
    raise HTTPException(status.HTTP_403_FORBIDDEN, f"Вы не организатор клуба «{club.name}»")

def lock_login(session: Session, email: str) -> None:
    # Один email обрабатывается последовательно во всех экземплярах API.
    session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(email, 0))))


def authenticate_login(session: Session, email: str, password: str, admin_only: bool = False) -> User | None:
    email = email.strip().lower()
    lock_login(session, email)
    now = session.scalar(select(func.clock_timestamp()))
    window = timedelta(minutes=15)
    session.execute(delete(FailedLogin).where(
        FailedLogin.email == email, FailedLogin.created_at <= now - window,
    ))
    count, oldest = session.execute(select(func.count(FailedLogin.id), func.min(FailedLogin.created_at))
                                   .where(FailedLogin.email == email)).one()
    if count >= 5:
        logger.warning("Превышен лимит входа email=%r", email, extra={"email": email})
        minutes = ceil((oldest + window - now).total_seconds() / 60)
        raise HTTPException(429, f"Слишком много попыток, попробуйте через {minutes} минут")
    user = session.scalar(select(User).where(func.lower(User.email) == email))
    valid = verify_password(user.password_hash if user else None, password)
    if valid and user.is_active and (not admin_only or user.role == "admin"):
        return user
    logger.warning("Неудачный вход email=%r", email, extra={"email": email})
    session.add(FailedLogin(email=email))
    session.commit()
    return None
