import json
from app.redis_client import redis_client

CHANNEL_PREFIX = "seat_updates"


def _channel(event_id: str) -> str:
    return f"{CHANNEL_PREFIX}:{event_id}"


async def publish_seat_update(event_id: str, seat_label: str, status: str) -> None:
    payload = json.dumps({"seat_label": seat_label, "status": status})
    await redis_client.publish(_channel(event_id), payload)


def subscribe(event_id: str):
    pubsub = redis_client.pubsub()
    return pubsub, _channel(event_id)