from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import models  # noqa: F401  (so Base.metadata knows the users table)
from app.database import Base, engine
from app.routers import auth


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


app = FastAPI(title="Auth Service", lifespan=lifespan)

app.include_router(auth.router)


@app.get("/health")
async def health():
    return {"status": "ok"}