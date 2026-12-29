import logging

from fastapi import APIRouter, HTTPException, status

from app.auth import CurrentUser, OptionalUser
from app.deps import RegistrationServiceDep
from app.schemas import ErrorResponse, Participant, RegistrationRead

logger = logging.getLogger("app.registrations")
router = APIRouter(prefix="/api/events/{event_id}/registrations", tags=["Записи"])

UNAUTHORIZED = {401: {"model": ErrorResponse, "description": "Не выполнен вход"}}
NOT_FOUND = {404: {"model": ErrorResponse, "description": "Мероприятие не найдено"}}


@router.post(
    "",
    response_model=RegistrationRead,
    status_code=status.HTTP_201_CREATED,
    responses={
        **UNAUTHORIZED,
        **NOT_FOUND,
        409: {"model": ErrorResponse, "description": "Нет мест, уже записан или запись закрыта (BR-2, BR-3, BR-4)"},
    },
    summary="Записаться на мероприятие",
)
def register(event_id: int, user: OptionalUser, service: RegistrationServiceDep):
    if user is None:
        logger.warning(
            "Отказ в записи event_id=%s user_id=None reason=unauthorized", event_id,
            extra={"action": "register_rejected", "event_id": event_id, "user_id": None, "reason": "unauthorized"},
        )
        raise HTTPException(401, "Нужно войти в систему")
    return service.register(user, event_id)


@router.get(
    "",
    response_model=list[Participant],
    responses={
        **UNAUTHORIZED,
        **NOT_FOUND,
        403: {"model": ErrorResponse, "description": "Список видят только организаторы клуба и администратор (BR-10)"},
    },
    summary="Участники мероприятия",
)
def list_participants(event_id: int, user: CurrentUser, service: RegistrationServiceDep):
    return service.participants(user, event_id)


@router.delete("/me", status_code=204, responses={
    **UNAUTHORIZED, 404: {"model": ErrorResponse, "description": "Активной записи нет"},
    409: {"model": ErrorResponse, "description": "Мероприятие уже началось"},
}, summary="Отменить свою запись")
def cancel_registration(event_id: int, user: CurrentUser, service: RegistrationServiceDep):
    service.cancel(user, event_id)
