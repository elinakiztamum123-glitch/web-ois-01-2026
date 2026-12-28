from fastapi import APIRouter

from app.auth import CurrentUser
from app.deps import RegistrationServiceDep
from app.schemas import ErrorResponse, MyRegistration

router = APIRouter(prefix="/api/me", tags=["Записи"])


@router.get(
    "/registrations",
    response_model=list[MyRegistration],
    responses={401: {"model": ErrorResponse, "description": "Не выполнен вход"}},
    summary="Мои записи",
)
def my_registrations(user: CurrentUser, service: RegistrationServiceDep):
    return service.of_user(user)
