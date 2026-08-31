import enum
import uuid
from datetime import datetime

from sqlalchemy import String, ForeignKey, Enum, DateTime, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class SeatStatus(str, enum.Enum):
    available = "available"
    held = "held"
    booked = "booked"


class Venue(Base):
    __tablename__ = "venues"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str] = mapped_column(String(300))
    organizer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))

    seats: Mapped[list["VenueSeat"]] = relationship(back_populates="venue")
    events: Mapped[list["Event"]] = relationship(back_populates="venue")


class VenueSeat(Base):
    """The venue's permanent, physical seat layout — created once, reused across every event held there."""
    __tablename__ = "venue_seats"
    __table_args__ = (UniqueConstraint("venue_id", "label", name="uq_venue_seat_label"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    venue_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("venues.id"))
    label: Mapped[str] = mapped_column(String(10))  # e.g. "A12"

    venue: Mapped["Venue"] = relationship(back_populates="seats")


class Event(Base):
    __tablename__ = "events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    venue_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("venues.id"))
    name: Mapped[str] = mapped_column(String(200))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    organizer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))

    venue: Mapped["Venue"] = relationship(back_populates="events")
    seats: Mapped[list["EventSeat"]] = relationship(back_populates="event")


class EventSeat(Base):
    """
    One row per (event, physical seat) — this is what actually gets
    locked/held/booked. The 'status' and 'version' that used to live
    directly on Seat now live here instead, since the same physical
    VenueSeat needs an independent status for every different event.
    """
    __tablename__ = "event_seats"
    __table_args__ = (UniqueConstraint("event_id", "venue_seat_id", name="uq_event_venue_seat"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("events.id"))
    venue_seat_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("venue_seats.id"))
    status: Mapped[SeatStatus] = mapped_column(
        Enum(SeatStatus, name="seat_status"), default=SeatStatus.available
    )
    version: Mapped[int] = mapped_column(Integer, default=0)

    event: Mapped["Event"] = relationship(back_populates="seats")
    venue_seat: Mapped["VenueSeat"] = relationship()


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_seat_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("event_seats.id"), unique=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)