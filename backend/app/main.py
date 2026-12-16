import logging
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.database import engine, SessionLocal
from app.routers.auth import router as auth_router
from app.routers.residents import router as residents_router
from app.routers.medications import router as medications_router
from app.routers.prescriptions import router as prescriptions_router
from app.routers.ocr import router as ocr_router

from app.routers.schedules import router as schedules_router
from app.routers.administrations import router as administrations_router
from app.services.scheduling import generate
from app.routers.inventory import router as inventory_router
from app.routers.dashboard import router as dashboard_router
from app.routers.notifications import router as notifications_router
from app.services.notifications import reconcile
from app.routers.reports import router as reports_router

from app.routers.family import router as family_router

logger = logging.getLogger(__name__)


def scheduler_tick():
    try:
        with SessionLocal() as db:
            generate(db)
            db.commit()
    except Exception:
        logger.exception('Scheduling cycle failed; will retry')
    # Independent transaction: alert failure must not roll back generated schedules.
    try:
        with SessionLocal() as db:
            reconcile(db)
            db.commit()
    except Exception:
        logger.exception('Notification cycle failed; will retry')


async def scheduler_loop(stop: asyncio.Event):
    while not stop.is_set():
        await asyncio.to_thread(scheduler_tick)
        try:
            await asyncio.wait_for(stop.wait(), timeout=30)
        except TimeoutError:
            pass


@asynccontextmanager
async def lifespan(app):
    # Unit tests use isolated SQLite databases; production/demo uses PostgreSQL.
    stop = asyncio.Event()
    task = asyncio.create_task(scheduler_loop(stop)) if engine.dialect.name == 'postgresql' else None
    try:
        yield
    finally:
        stop.set()
        if task is not None:
            await task


app = FastAPI(title="ElderMed API", version="0.1.0", lifespan=lifespan)


@app.get("/api/health", tags=["System"])
def health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.warning("Database health check failed")
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "database": "unavailable"},
        )
    return {"status": "healthy", "database": "connected"}


app.include_router(auth_router)
app.include_router(residents_router)
app.include_router(medications_router)
app.include_router(prescriptions_router)
app.include_router(ocr_router)
app.include_router(schedules_router)
app.include_router(administrations_router)
app.include_router(inventory_router)
app.include_router(dashboard_router)
app.include_router(notifications_router)
app.include_router(reports_router)
app.include_router(family_router)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Do not return submitted passwords or other raw request values.
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": list(error["loc"]), "msg": error["msg"], "type": error["type"]}
        for error in exc.errors()
    ]})


@app.middleware("http")
async def protect_api_responses(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith('/api/'):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
    return response
