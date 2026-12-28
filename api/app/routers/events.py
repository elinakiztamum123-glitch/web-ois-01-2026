from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.auth import CurrentUser, OptionalUser
from app.deps import EventServiceDep
from app.schemas import ErrorResponse, EventCreate, EventPage, EventRead, EventUpdate

router = APIRouter(prefix="/api/events", tags=["Мероприятия"])

NOT_FOUND = {404: {"model": ErrorResponse, "description": "Мероприятие не найдено"}}
CONFLICT = {409: {"model": ErrorResponse, "description": "Нарушено бизнес-правило (BR-1, BR-6)"}}
FORBIDDEN = {
    401: {"model": ErrorResponse, "description": "Не выполнен вход"},
    403: {"model": ErrorResponse, "description": "Нет прав на мероприятия этого клуба (BR-8)"},
}


@router.get("", response_model=EventPage, summary="Афиша",
            description="Опубликованные мероприятия по времени начала. Фильтры можно сочетать.",
            responses={422: {"model": ErrorResponse, "description": "Некорректные параметры поиска"}})
def list_events(
        service: EventServiceDep,
        club_id: Annotated[int | None, Query(description="Только мероприятия этого клуба")] = None,
        room_id: Annotated[int | None, Query(title="Аудитория", description="Только мероприятия указанной аудитории")] = None,
        q: Annotated[
            str | None,
            Query(min_length=2, max_length=50, title="Поиск по названию",
                  description="Подстрока в названии мероприятия без учёта регистра"),
        ] = None,
        date_from: Annotated[date | None, Query(description="Начиная с даты, включительно")] = None,
        date_to: Annotated[date | None, Query(description="По дату, включительно")] = None,
        page: Annotated[int, Query(ge=1, description="Номер страницы")] = 1,
        size: Annotated[int, Query(ge=1, le=100, description="Мероприятий на странице")] = 20,
):
    items, total = service.list_published(
        club_id=club_id, room_id=room_id, q=q, date_from=date_from, date_to=date_to, page=page, size=size
    )
    return {"items": items, "total": total, "page": page, "size": size}


@router.get("/{event_id}", response_model=EventRead, responses=NOT_FOUND, summary="Одно мероприятие")
def get_event(event_id: int, user: OptionalUser, service: EventServiceDep):
    return service.get_visible(user, event_id)


@router.post(
    "",
    response_model=EventRead,
    status_code=status.HTTP_201_CREATED,
    responses={**CONFLICT, **FORBIDDEN},
    summary="Создать мероприятие",
)
def create_event(payload: EventCreate, user: CurrentUser, service: EventServiceDep):
    return service.create(user, payload.model_dump())


@router.patch(
    "/{event_id}",
    response_model=EventRead,
    responses={**NOT_FOUND, **CONFLICT, **FORBIDDEN},
    summary="Изменить мероприятие",
)
def update_event(event_id: int, payload: EventUpdate, user: CurrentUser, service: EventServiceDep):
    return service.update(user, event_id, payload.model_dump(exclude_unset=True))


@router.delete(
    "/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={**NOT_FOUND, **FORBIDDEN},
    summary="Удалить мероприятие",
)
def delete_event(event_id: int, user: CurrentUser, service: EventServiceDep):
    service.delete(user, event_id)


@router.post("/{event_id}/cancel", status_code=204, summary="Отменить мероприятие",
             responses={**FORBIDDEN, **NOT_FOUND, 409: {"description": "Статус или время не допускают отмену"}})
def cancel_event(event_id: int, user: CurrentUser, service: EventServiceDep):
    service.cancel(user, event_id)
