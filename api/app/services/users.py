from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import violated_constraint
from app.errors import Conflict
from app.models import User
from app.schemas import RegisterRequest
from app.security import hash_password


def register_student(session: Session, payload: RegisterRequest) -> User:
    user = User(
        email=payload.email,
        role="student",
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if violated_constraint(exc) == "users_email_key":
            raise Conflict("Этот email уже зарегистрирован") from exc
        raise
    return user
