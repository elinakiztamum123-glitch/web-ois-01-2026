from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Path, status

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db import SessionDep
from app.models import Club as ClubModel, Event, Room as RoomModel
from app.schemas import Club, ClubCreate, ErrorResponse, Room

router = APIRouter(prefix="/api", tags=["Справочники"])


ClubId = Annotated[int, Path(title="ID клуба", description="Числовой идентификатор клуба")]
NOT_FOUND = {404: {"model": ErrorResponse, "description": "Клуб не найден"}}
INVALID = {422: {"model": ErrorResponse, "description": "Некорректные данные запроса"}}
NAME_CONFLICT = {409: {"model": ErrorResponse, "description": "Название клуба уже занято"}}


def check_club_name(session: Session, name: str, club_id: int | None = None) -> None:
    session.execute(text("LOCK TABLE clubs IN SHARE ROW EXCLUSIVE MODE"))
    for existing_id, existing_name in session.execute(select(ClubModel.id, ClubModel.name)):
        if existing_id != club_id and existing_name.casefold() == name.casefold():
            raise HTTPException(status.HTTP_409_CONFLICT, "Название клуба уже занято")


@router.get("/clubs", response_model=list[Club], summary="Клубы")
def list_clubs(session: SessionDep):
    return session.scalars(select(ClubModel).order_by(ClubModel.name)).all()


@router.get(
    "/clubs/{club_id}",
    response_model=Club,
    responses=NOT_FOUND,
    summary="Один клуб",
)
def get_club(club_id: ClubId, session: SessionDep):
    club = session.get(ClubModel, club_id)
    if club is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Клуб не найден")
    return club


@router.post(
    "/clubs", response_model=Club, status_code=status.HTTP_201_CREATED,
    responses={**NAME_CONFLICT, **INVALID}, summary="Создать клуб",
)
def create_club(payload: ClubCreate, session: SessionDep):
    """Создаёт клуб с уникальным названием. Регистр букв не влияет на проверку."""
    check_club_name(session, payload.name)
    club = ClubModel(name=payload.name, slug=uuid4().hex)
    session.add(club)
    session.commit()
    return club


@router.patch(
    "/clubs/{club_id}", response_model=Club,
    responses={**NOT_FOUND, **NAME_CONFLICT, **INVALID}, summary="Переименовать клуб",
)
def rename_club(club_id: ClubId, payload: ClubCreate, session: SessionDep):
    """Меняет название клуба. Название другого клуба использовать нельзя."""
    club = get_club(club_id, session)
    check_club_name(session, payload.name, club_id)
    club.name = payload.name
    session.commit()
    return club


@router.delete(
    "/clubs/{club_id}", status_code=status.HTTP_204_NO_CONTENT,
    responses={**NOT_FOUND, **INVALID, 409: {"model": ErrorResponse, "description": "У клуба есть мероприятия"}},
    summary="Удалить клуб",
)
def delete_club(club_id: ClubId, session: SessionDep):
    """Удаляет клуб без мероприятий. При отказе сообщает число связанных мероприятий."""
    club = session.get(ClubModel, club_id, with_for_update=True)
    if club is None:
        raise HTTPException(404, "Клуб не найден")
    total = session.scalar(select(func.count()).select_from(Event).where(Event.club_id == club_id))
    if total:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Нельзя удалить клуб. Связанных мероприятий: {total}")
    session.delete(club)
    session.commit()


@router.get("/clubs/slug/{slug}", response_model=Club, responses=NOT_FOUND, summary="Клуб по slug")
def get_club_by_slug(slug: str, session: SessionDep):
    club = session.scalar(select(ClubModel).where(ClubModel.slug == slug))
    if club is None:
        raise HTTPException(404, "Клуб не найден")
    return club


@router.get("/rooms", response_model=list[Room], summary="Аудитории")
def list_rooms(session: SessionDep):
    return session.scalars(select(RoomModel).order_by(RoomModel.name)).all()
