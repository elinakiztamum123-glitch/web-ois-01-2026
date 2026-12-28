import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.errors import Conflict, DomainError, Invalid, NotFound

from app.live import hub
from app.notifier import LogNotifier
from app.outbox import run_outbox
from app.logs import RequestLogMiddleware, setup_logging
from app.routers import auth, registrations, catalog, events, me, system, live
from app.admin import setup_admin

TAGS = [
    {"name": "Мероприятия", "description": "Афиша: создание, просмотр, изменение и удаление."},
    {"name": "Записи", "description": "Запись студентов на мероприятия."},
    {"name": "Вход", "description": "Регистрация, вход и выход. Сессия хранится в cookie `session`."},
    {"name": "Реальное время", "description": "Потоки Server-Sent Events."},
    {"name": "Справочники", "description": "Клубы и аудитории."},
    {"name": "Служебное", "description": "Проверка, что сервис жив."},
]

@asynccontextmanager
async def lifespan(app: FastAPI):
    listener = asyncio.create_task(hub.listen())
    delivery = asyncio.create_task(run_outbox(LogNotifier()))
    try:
        yield
    finally:
        listener.cancel()
        delivery.cancel()
        await asyncio.gather(listener, delivery, return_exceptions=True)

app = FastAPI(
    lifespan=lifespan,
    title="WEB-ОИС API",
    description="API студенческой афиши мероприятий. Правило публикации BR-11 описано в docs/tz.md.",
    version="0.5.0",
    openapi_tags=TAGS,
)

setup_logging()
app.add_middleware(RequestLogMiddleware)


@app.exception_handler(DomainError)
async def domain_error(request: Request, exc: DomainError):
    codes = {NotFound: 404, Conflict: 409, Invalid: 422}
    return JSONResponse({"detail": exc.args[0]}, status_code=codes[type(exc)])


app.include_router(system.router)
app.include_router(catalog.router)
app.include_router(events.router)
app.include_router(auth.router)
app.include_router(registrations.router)
app.include_router(me.router)
app.include_router(live.router)

setup_admin(app)