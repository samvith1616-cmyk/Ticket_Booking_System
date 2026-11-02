import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import CurrentUser, get_current_user, require_organizer
from app.models import Event, EventSeat, Venue, VenueSeat
from app.schemas import EventCreate, EventOut, VenueCreate, VenueOut, VenueSeatCreate

router = APIRouter(tags=["venues-and-events"])


async def _get_owned_venue(db: AsyncSession, venue_id: uuid.UUID, user: CurrentUser) -> Venue:
    venue = await db.get(Venue, venue_id)
    if venue is None:
        raise HTTPException(status_code=404, detail="Venue not found")
    if venue.organizer_id != user.id:
        raise HTTPException(status_code=403, detail="You don't own this venue")
    return venue


@router.post("/venues", response_model=VenueOut, status_code=status.HTTP_201_CREATED)
async def create_venue(
    body: VenueCreate,
    user: CurrentUser = Depends(require_organizer),
    db: AsyncSession = Depends(get_db),
):
    venue = Venue(name=body.name, address=body.address, organizer_id=user.id)
    db.add(venue)
    await db.commit()
    await db.refresh(venue)
    return venue


@router.post("/venues/{venue_id}/seats", status_code=status.HTTP_201_CREATED)
async def add_venue_seats(
    venue_id: uuid.UUID,
    body: VenueSeatCreate,
    user: CurrentUser = Depends(require_organizer),
    db: AsyncSession = Depends(get_db),
):
    venue = await _get_owned_venue(db, venue_id, user)

    labels = [label.strip() for label in body.labels]
    if not labels or any(not l or len(l) > 10 for l in labels):
        raise HTTPException(status_code=400, detail="Labels must be 1-10 characters")
    if len(set(labels)) != len(labels):
        raise HTTPException(status_code=400, detail="Duplicate labels in request")

    db.add_all([VenueSeat(venue_id=venue.id, label=label) for label in labels])
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="One or more seat labels already exist")

    return {"venue_id": venue.id, "seats_added": len(labels)}


@router.post("/events", response_model=EventOut, status_code=status.HTTP_201_CREATED)
async def create_event(
    body: EventCreate,
    user: CurrentUser = Depends(require_organizer),
    db: AsyncSession = Depends(get_db),
):
    venue = await _get_owned_venue(db, body.venue_id, user)

    result = await db.execute(select(VenueSeat.id).where(VenueSeat.venue_id == venue.id))
    venue_seat_ids = result.scalars().all()
    if not venue_seat_ids:
        raise HTTPException(status_code=400, detail="Venue has no seats defined yet")

    event = Event(
        venue_id=venue.id,
        name=body.name,
        starts_at=body.starts_at,
        organizer_id=user.id,
    )
    db.add(event)
    await db.flush()  # assigns event.id without committing yet

    db.add_all([EventSeat(event_id=event.id, venue_seat_id=vs_id) for vs_id in venue_seat_ids])
    await db.commit()
    await db.refresh(event)
    return event


@router.get("/events", response_model=list[EventOut])
async def list_events(
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Event).order_by(Event.starts_at))
    return result.scalars().all()


@router.get("/events/{event_id}", response_model=EventOut)
async def get_event(
    event_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    event = await db.get(Event, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return event