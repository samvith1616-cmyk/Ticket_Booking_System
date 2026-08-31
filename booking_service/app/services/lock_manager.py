from app.redis_client import redis_client

HOLD_TTL_SECONDS = 600  # 10 minutes


def _lock_key(event_id: str, seat_label: str) -> str:
    return f"seat_lock:{event_id}:{seat_label}"


async def acquire_lock(event_id: str, seat_label: str, user_id: str) -> bool:
    key = _lock_key(event_id, seat_label)
    result = await redis_client.set(key, user_id, nx=True, ex=HOLD_TTL_SECONDS)
    return result is True


async def release_lock(event_id: str, seat_label: str, user_id: str) -> bool:
    key = _lock_key(event_id, seat_label)
    script = """
    if redis.call("GET", KEYS[1]) == ARGV[1] then
        return redis.call("DEL", KEYS[1])
    else
        return 0
    end
    """
    result = await redis_client.eval(script, 1, key, user_id)
    return result == 1


async def get_lock_owner(event_id: str, seat_label: str) -> str | None:
    return await redis_client.get(_lock_key(event_id, seat_label))