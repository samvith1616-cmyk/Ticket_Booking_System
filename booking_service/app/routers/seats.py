import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.database import get_db
from app.dependencies import CurrentUser, get_current_user
from app.models import Event, EventSeat, VenueSeat
from app.schemas import EventSeatOut

router = APIRouter(prefix="/events/{event_id}/seats", tags=["seats"])


@router.get("", response_model=list[EventSeatOut])
async def get_seat_map(
    event_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    event = await db.get(Event, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")

    result = await db.execute(
        select(EventSeat)
        .join(VenueSeat, EventSeat.venue_seat_id == VenueSeat.id)
        .options(joinedload(EventSeat.venue_seat))
        .where(EventSeat.event_id == event_id)
        .order_by(VenueSeat.label)
    )
    event_seats = result.scalars().all()

    return [
        EventSeatOut(id=es.id, label=es.venue_seat.label, status=es.status.value)
        for es in event_seats
    ]