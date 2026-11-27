import os

import jwt
from fastapi import HTTPException, Request

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")

# (method, path) pairs that can be called without a token.
PUBLIC_ROUTES = {
    ("POST", "/auth/signup"),
    ("POST", "/auth/login"),
    ("POST", "/auth/refresh"),
}


def is_public(method: str, path: str) -> bool:
    return (method.upper(), path) in PUBLIC_ROUTES


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=401,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def verify_access_token(request: Request) -> dict[str, str]:
    """
    Validates the Bearer token on the request and returns the identity
    headers to inject when forwarding: {"X-User-Id": ..., "X-User-Role": ...}.
    Raises a 401 if anything is wrong.
    """
    auth_header = request.headers.get("authorization")
    if not auth_header:
        raise _unauthorized("Missing Authorization header")

    scheme, _, token = auth_header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise _unauthorized("Authorization header must be 'Bearer <token>'")

    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise _unauthorized("Access token expired")
    except jwt.InvalidTokenError:
        raise _unauthorized("Invalid access token")

    if payload.get("type") != "access":
        raise _unauthorized("Not an access token")

    user_id = payload.get("sub")
    role = payload.get("role")
    if not user_id or not role:
        raise _unauthorized("Token is missing required claims")

    return {"X-User-Id": user_id, "X-User-Role": role}