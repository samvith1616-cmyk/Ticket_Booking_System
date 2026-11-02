import uuid
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException


@dataclass
class CurrentUser:
    id: uuid.UUID
    role: str


async def get_current_user(
    x_user_id: str = Header(...),
    x_user_role: str = Header(...),
) -> CurrentUser:
    try:
        user_id = uuid.UUID(x_user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid X-User-Id header")
    return CurrentUser(id=user_id, role=x_user_role)


async def require_organizer(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if user.role != "organizer":
        raise HTTPException(status_code=403, detail="Organizer role required")
    return user