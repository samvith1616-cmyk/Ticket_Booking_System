import os

import httpx
from fastapi import HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

# Path prefix -> backend base URL. First match wins.
ROUTES = [
    ("/auth", os.getenv("AUTH_SERVICE_URL")),
    ("/events", os.getenv("BOOKING_SERVICE_URL")),
    ("/venues", os.getenv("BOOKING_SERVICE_URL")),
]

HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailers", "transfer-encoding", "upgrade",
}

# Never forwarded to a backend, even if the client sent them.
STRIPPED_REQUEST_HEADERS = HOP_BY_HOP | {
    "host", "content-length", "authorization", "x-user-id", "x-user-role",
}


def resolve_upstream(path: str) -> str | None:
    for prefix, base_url in ROUTES:
        if path == prefix or path.startswith(prefix + "/"):
            return base_url
    return None


async def forward_request(
    request: Request,
    client: httpx.AsyncClient,
    identity_headers: dict[str, str],
) -> Response:
    upstream_base = resolve_upstream(request.url.path)
    if upstream_base is None:
        raise HTTPException(status_code=404, detail="Route not found")

    url = upstream_base + request.url.path
    if request.url.query:
        url += "?" + request.url.query

    headers = {
        k: v for k, v in request.headers.items()
        if k.lower() not in STRIPPED_REQUEST_HEADERS
    }
    headers.update(identity_headers)  # only verified values, set by the gateway

    body = await request.body()

    try:
        upstream_request = client.build_request(request.method, url, headers=headers, content=body)
        upstream_response = await client.send(upstream_request, stream=True)
    except httpx.ConnectError:
        raise HTTPException(status_code=502, detail="Upstream service unavailable")
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Upstream service timed out")

    response_headers = {
        k: v for k, v in upstream_response.headers.items()
        if k.lower() not in HOP_BY_HOP
    }

    return StreamingResponse(
        upstream_response.aiter_raw(),
        status_code=upstream_response.status_code,
        headers=response_headers,
        background=BackgroundTask(upstream_response.aclose),
    )