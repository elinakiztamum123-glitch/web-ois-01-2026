from typing import Annotated

from fastapi import Depends

from app.db import SessionDep
from app.uow import UnitOfWork
from app.services.events import EventService, utc_now
from app.services.registrations import RegistrationService


def get_event_service(session: SessionDep) -> EventService:
    return EventService(UnitOfWork(session), now=utc_now)


def get_registration_service(session: SessionDep) -> RegistrationService:
    return RegistrationService(UnitOfWork(session), now=utc_now)


EventServiceDep = Annotated[EventService, Depends(get_event_service)]
RegistrationServiceDep = Annotated[RegistrationService, Depends(get_registration_service)]
