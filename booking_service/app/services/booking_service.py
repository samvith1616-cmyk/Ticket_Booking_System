import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload
import logging

logger = logging.getLogger(__name__)

from app.models import EventSeat, VenueSeat, Booking, SeatStatus
from app.services import lock_manager
from app.services.event_bus import publish_seat_update


async def _get_event_seat(db: AsyncSession, event_id: uuid.UUID, seat_label: str) -> EventSeat | None:
    """
    The one place the event_id + seat_label -> EventSeat join lives.
    joinedload eager-loads venue_seat in the same query, so callers can
    safely read event_seat.venue_seat.label without a second query or
    a lazy-load error (we're in async SQLAlchemy — lazy loads outside
    an active session context raise, they don't silently fetch).
    """
    result = await db.execute(
        select(EventSeat)
        .join(VenueSeat, EventSeat.venue_seat_id == VenueSeat.id)
        .options(joinedload(EventSeat.venue_seat))
        .where(EventSeat.event_id == event_id, VenueSeat.label == seat_label)
    )
    return result.scalar_one_or_none()


async def reserve_seat(db: AsyncSession, event_id: uuid.UUID, seat_label: str, user_id: str) -> tuple[bool, str]:
    event_seat = await _get_event_seat(db, event_id, seat_label)
    if event_seat is None:
        return False, "Seat does not exist"
    if event_seat.status != SeatStatus.available:
        return False, "Seat is not available"

    locked = await lock_manager.acquire_lock(str(event_id), seat_label, user_id)
    if not locked:
        return False, "Seat was just taken by someone else"

    try:
        event_seat.status = SeatStatus.held
        event_seat.version += 1
        await db.commit()
    except Exception:
        # Postgres write failed after we already won the Redis lock.
        # Undo the lock now so the seat isn't dead for the full TTL.
        logger.exception("Failed to persist hold for %s/%s", event_id, seat_label)
        await db.rollback()
        await lock_manager.release_lock(str(event_id), seat_label, user_id)
        return False, "Could not reserve the seat, please try again"

    await publish_seat_update(str(event_id), seat_label, "held")
    return True, "Seat held for 10 minutes"


async def confirm_booking(db: AsyncSession, event_id: uuid.UUID, seat_label: str, user_id: str) -> tuple[bool, str]:
    owner = await lock_manager.get_lock_owner(str(event_id), seat_label)
    if owner != user_id:
        return False, "You don't currently hold this seat (hold may have expired)"

    event_seat = await _get_event_seat(db, event_id, seat_label)
    if event_seat is None:
        return False, "Seat does not exist"

    booking = Booking(event_seat_id=event_seat.id, user_id=uuid.UUID(user_id))
    event_seat.status = SeatStatus.booked
    event_seat.version += 1
    db.add(booking)
    await db.commit()

    await lock_manager.release_lock(str(event_id), seat_label, user_id)
    await publish_seat_update(str(event_id), seat_label, "booked")
    return True, "Booking confirmed"


async def release_hold(db: AsyncSession, event_id: uuid.UUID, seat_label: str, user_id: str) -> tuple[bool, str]:
    owner = await lock_manager.get_lock_owner(str(event_id), seat_label)
    if owner != user_id:
        return False, "You don't currently hold this seat"

    event_seat = await _get_event_seat(db, event_id, seat_label)
    if event_seat and event_seat.status == SeatStatus.held:
        event_seat.status = SeatStatus.available
        event_seat.version += 1
        await db.commit()

    await lock_manager.release_lock(str(event_id), seat_label, user_id)
    await publish_seat_update(str(event_id), seat_label, "available")
    return True, "Hold released"


async def handle_expired_hold(db: AsyncSession, event_id: str, seat_label: str) -> None:
    event_seat = await _get_event_seat(db, uuid.UUID(event_id), seat_label)
    if event_seat and event_seat.status == SeatStatus.held:
        event_seat.status = SeatStatus.available
        event_seat.version += 1
        await db.commit()
        await publish_seat_update(event_id, seat_label, "available")