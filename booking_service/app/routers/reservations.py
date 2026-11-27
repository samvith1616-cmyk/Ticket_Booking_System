import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import CurrentUser, get_current_user
from app.schemas import ReserveResponse
from app.services import booking_service
from app.services.lock_manager import HOLD_TTL_SECONDS

router = APIRouter(prefix="/events/{event_id}/seats/{seat_label}", tags=["reservations"])


@router.post("/reserve", response_model=ReserveResponse)
async def reserve(
    event_id: uuid.UUID,
    seat_label: str,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    success, message = await booking_service.reserve_seat(db, event_id, seat_label, str(user.id))
    return ReserveResponse(
        success=success,
        message=message,
        expires_in_seconds=HOLD_TTL_SECONDS if success else None,
    )


@router.post("/confirm", response_model=ReserveResponse)
async def confirm(
    event_id: uuid.UUID,
    seat_label: str,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    success, message = await booking_service.confirm_booking(db, event_id, seat_label, str(user.id))
    return ReserveResponse(success=success, message=message)


@router.post("/cancel", response_model=ReserveResponse)
async def cancel(
    event_id: uuid.UUID,
    seat_label: str,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    success, message = await booking_service.release_hold(db, event_id, seat_label, str(user.id))
    return ReserveResponse(success=success, message=message)