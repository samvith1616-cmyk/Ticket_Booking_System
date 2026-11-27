import asyncio
import contextlib
from contextlib import asynccontextmanager #To async the sse , setup and cleanup around yeild.

from fastapi import FastAPI

from app import models  # noqa: F401  (imported so Base.metadata knows every table) and noqa is just letting know this is not a unneccasary import
from app.database import Base, engine #Manages databse conectivity
from app.routers import events, events_sse, reservations, seats
from app.services.keyspace_listener import run_expiry_listener


@asynccontextmanager
async def lifespan(app: FastAPI): 
    # Dev convenience until Alembic is introduced.
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all) #run_sync-Runs synchronous sql_alchemy asynchronously.This part creates tables if not created yet

    listener_task = asyncio.create_task(run_expiry_listener())#code that runs before startup

    yield

    listener_task.cancel() #code that runs after it ends.
    with contextlib.suppress(asyncio.CancelledError): #catches/supresses Cancelled error exception concisely.
        await listener_task


app = FastAPI(title="Booking Service", lifespan=lifespan)

app.include_router(events.router)
app.include_router(seats.router)
app.include_router(reservations.router)
app.include_router(events_sse.router)


@app.get("/health")
async def health():  #checks the status of fastapi , useful during testing
    return {"status": "ok"}

#One thing to know: if the listener task crashes (say Redis drops the connection), nothing restarts it,
#  and expired holds would stop being cleaned up without any visible error. 
# That’s fine for now, but it’s worth a line in the README as a known limitation, or a reconnect loop later.