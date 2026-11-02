import logging

from app.redis_client import redis_client
from app.database import async_session
from app.services.booking_service import handle_expired_hold

logger = logging.getLogger(__name__)

EXPIRY_CHANNEL = "__keyevent@0__:expired"


async def run_expiry_listener() -> None:
    pubsub = redis_client.pubsub()
    await pubsub.subscribe(EXPIRY_CHANNEL)

    async for message in pubsub.listen():
        if message["type"] != "message":
            continue

        expired_key: str = message["data"]
        try:
            _, event_id, seat_label = expired_key.split(":", 2)
        except ValueError:
            continue

        async with async_session() as db:
            try:
                await handle_expired_hold(db, event_id, seat_label)
            except Exception:
                logger.exception("Failed to handle expired hold for %s", expired_key)