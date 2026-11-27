import uuid

from fastapi import APIRouter, Depends
from sse_starlette.sse import EventSourceResponse

from app.dependencies import CurrentUser, get_current_user
from app.services.event_bus import subscribe

router = APIRouter(tags=["live-updates"])


@router.get("/events/{event_id}/stream")
async def seat_updates_stream(
    event_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
):
    pubsub, channel = subscribe(str(event_id))
    await pubsub.subscribe(channel)

    async def event_generator():
        try:
            async for message in pubsub.listen():#.listen() keeps the connection open for everyone to get live updates.
                if message["type"] != "message":
                    continue
                yield {"event": "seat_update", "data": message["data"]}#Updates the view of the users in that event connection yeild doesn't terminate unlike return.
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()

    return EventSourceResponse(event_generator())