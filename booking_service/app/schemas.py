import uuid
from datetime import datetime
from pydantic import BaseModel


class VenueCreate(BaseModel):
    name: str
    address: str


class VenueOut(BaseModel):
    id: uuid.UUID
    name: str
    address: str
    organizer_id: uuid.UUID

    class Config:
        from_attributes = True


class VenueSeatCreate(BaseModel):
    labels: list[str]


class EventCreate(BaseModel):
    venue_id: uuid.UUID
    name: str
    starts_at: datetime


class EventOut(BaseModel):
    id: uuid.UUID
    venue_id: uuid.UUID
    name: str
    starts_at: datetime
    organizer_id: uuid.UUID

    class Config:
        from_attributes = True


class EventSeatOut(BaseModel):
    id: uuid.UUID
    label: str          # pulled from the related VenueSeat, not a direct column
    status: str

    class Config:
        from_attributes = True


class ReserveResponse(BaseModel):
    success: bool
    message: str
    expires_in_seconds: int | None = None