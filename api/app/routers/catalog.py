from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, status

from app import storage
from app.schemas import Club, ClubCreate, ErrorResponse, Room

router = APIRouter(prefix="/api", tags=["Справочники"])


ClubId = Annotated[int, Path(title="ID клуба", description="Числовой идентификатор клуба")]
NOT_FOUND = {404: {"model": ErrorResponse, "description": "Клуб не найден"}}
INVALID = {422: {"model": ErrorResponse, "description": "Некорректные данные запроса"}}
NAME_CONFLICT = {409: {"model": ErrorResponse, "description": "Название клуба уже занято"}}


def check_club_name(name: str, club_id: int | None = None) -> None:
    for club in storage.CLUBS.values():
        if club["id"] != club_id and club["name"].casefold() == name.casefold():
            raise HTTPException(status.HTTP_409_CONFLICT, "Название клуба уже занято")


@router.get("/clubs", response_model=list[Club], summary="Клубы")
def list_clubs():
    return list(storage.CLUBS.values())


@router.get(
    "/clubs/{club_id}",
    response_model=Club,
    responses=NOT_FOUND,
    summary="Один клуб",
)
def get_club(club_id: ClubId):
    club = storage.CLUBS.get(club_id)
    if club is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Клуб не найден")
    return club


@router.post(
    "/clubs", response_model=Club, status_code=status.HTTP_201_CREATED,
    responses={**NAME_CONFLICT, **INVALID}, summary="Создать клуб",
)
async def create_club(payload: ClubCreate):
    """Создаёт клуб с уникальным названием. Регистр букв не влияет на проверку."""
    check_club_name(payload.name)
    club = {"id": storage.next_club_id(), "name": payload.name}
    storage.CLUBS[club["id"]] = club
    return club


@router.patch(
    "/clubs/{club_id}", response_model=Club,
    responses={**NOT_FOUND, **NAME_CONFLICT, **INVALID}, summary="Переименовать клуб",
)
async def rename_club(club_id: ClubId, payload: ClubCreate):
    """Меняет название клуба. Название другого клуба использовать нельзя."""
    club = get_club(club_id)
    check_club_name(payload.name, club_id)
    club["name"] = payload.name
    return club


@router.delete(
    "/clubs/{club_id}", status_code=status.HTTP_204_NO_CONTENT,
    responses={**NOT_FOUND, **INVALID, 409: {"model": ErrorResponse, "description": "У клуба есть мероприятия"}},
    summary="Удалить клуб",
)
async def delete_club(club_id: ClubId):
    """Удаляет клуб без мероприятий. При отказе сообщает число связанных мероприятий."""
    get_club(club_id)
    total = sum(event["club_id"] == club_id for event in storage.EVENTS.values())
    if total:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Нельзя удалить клуб. Связанных мероприятий: {total}")
    del storage.CLUBS[club_id]


@router.get("/rooms", response_model=list[Room], summary="Аудитории")
def list_rooms():
    return list(storage.ROOMS.values())
