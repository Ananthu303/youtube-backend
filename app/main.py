from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.api_paths import API_PREFIX
from app.core.database import engine, get_db
from app.routers.auth import router as auth_router
from app.routers.users import router as users_router


@asynccontextmanager
async def lifespan(app: FastAPI):

    # Startup logic
    print("Application started")

    yield

    # Shutdown logic
    await engine.dispose()
    print("Application stopped")


app = FastAPI(title="YouTube Backend", version="1.0.0", lifespan=lifespan)
app.include_router(auth_router, prefix=API_PREFIX)
app.include_router(users_router, prefix=API_PREFIX)


@app.get("/")
async def root():
    return {"message": "YouTube Backend Running"}


@app.get("/health/db")
async def database_health(db: AsyncSession = Depends(get_db)):
    await db.execute(text("SELECT 1"))

    return {"database": "connected"}
