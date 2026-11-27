import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import jwt

from app.database import get_db
from app.models import User
from app.schemas import UserCreate, UserOut, TokenPair, RefreshRequest
from app.auth import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
    REFRESH_TOKEN_EXPIRE_DAYS,
)
from app.redis_client import redis_client

router = APIRouter(prefix="/auth", tags=["auth"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def _refresh_key(user_id: str, refresh_token: str) -> str:
    return f"refresh_token:{user_id}:{refresh_token}"


@router.post("/signup", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def signup(body: UserCreate, db: AsyncSession = Depends(get_db)):
    #check if anyone can set the role to whatever they need.
    existing = await db.execute(select(User).where(User.email == body.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email already registered")

    user = User(email=body.email, hashed_password=hash_password(body.password), role=body.role)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@router.post("/login", response_model=TokenPair)
async def login(body: UserCreate, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()

    if not user or not verify_password(body.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    access_token = create_access_token(user.id, user.role.value)
    refresh_token = create_refresh_token(user.id, user.role.value)
    #whitelist method to store the refresh token , safer than blacklisting if redis fails.
    #key value pair can be userid and token , if we follow that approach then only one device can have a valid login session as redis stores the latest one,
    #Can use the above mentioned architecture for banking application, here we use refresh token alongside userid in key to allow multiple device login by same user.
    await redis_client.set(
        _refresh_key(str(user.id), refresh_token),#The key contains both the userID and refreshtoken concatinated as a string(since redis keys are strings)
        "valid",
        ex=REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
    )

    return TokenPair(access_token=access_token, refresh_token=refresh_token)


@router.post("/refresh", response_model=TokenPair)
async def refresh(body: RefreshRequest, db: AsyncSession = Depends(get_db)):
    try:
        payload = decode_token(body.refresh_token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Refresh token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Not a refresh token")

    user_id = payload["sub"]
    key = _refresh_key(user_id, body.refresh_token)

    if not await redis_client.get(key):
        raise HTTPException(status_code=401, detail="Refresh token revoked or unknown")

    await redis_client.delete(key)

    # Re-fetch the user so a role change since the original login is
    # reflected in the new tokens, instead of trusting the old payload's role.
    result = await db.execute(select(User).where(User.id == uuid.UUID(user_id)))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    new_access = create_access_token(user.id, user.role.value)
    new_refresh = create_refresh_token(user.id, user.role.value)
    await redis_client.set(
        _refresh_key(user_id, new_refresh), "valid", ex=REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60
    )

    return TokenPair(access_token=new_access, refresh_token=new_refresh)