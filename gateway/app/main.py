from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request

from app.auth_verify import is_public, verify_access_token
from app.proxy import forward_request


@asynccontextmanager
async def lifespan(app: FastAPI):
    # read=None: the SSE stream is a response that stays open indefinitely,
    # so a read timeout would kill live updates.
    app.state.client = httpx.AsyncClient(
        timeout=httpx.Timeout(connect=5.0, read=None, write=10.0, pool=5.0)
    )
    yield
    await app.state.client.aclose()


app = FastAPI(title="Gateway", lifespan=lifespan)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def gateway(request: Request, path: str):
    identity_headers: dict[str, str] = {}
    if not is_public(request.method, request.url.path):
        identity_headers = verify_access_token(request)

    return await forward_request(request, app.state.client, identity_headers)