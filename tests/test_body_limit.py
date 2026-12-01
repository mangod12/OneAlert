"""Oversized request bodies are rejected with 413 before endpoints buffer them."""
import pytest
from fastapi import FastAPI, Request
from httpx import ASGITransport, AsyncClient

from backend.middleware.body_limit import BodyLimitMiddleware


def _app(limit: int) -> FastAPI:
    app = FastAPI()
    app.add_middleware(BodyLimitMiddleware, max_bytes=limit)

    @app.post("/echo")
    async def echo(request: Request):
        return {"size": len(await request.body())}

    return app


@pytest.mark.asyncio
async def test_declared_oversized_body_is_rejected():
    async with AsyncClient(transport=ASGITransport(app=_app(100)), base_url="http://t") as c:
        r = await c.post("/echo", content=b"x" * 101)
    assert r.status_code == 413


@pytest.mark.asyncio
async def test_chunked_oversized_body_is_rejected():
    async def gen():
        for _ in range(5):
            yield b"x" * 30

    async with AsyncClient(transport=ASGITransport(app=_app(100)), base_url="http://t") as c:
        r = await c.post("/echo", content=gen())
    assert r.status_code == 413


@pytest.mark.asyncio
async def test_body_within_limit_passes():
    async with AsyncClient(transport=ASGITransport(app=_app(100)), base_url="http://t") as c:
        r = await c.post("/echo", content=b"x" * 100)
    assert r.status_code == 200 and r.json()["size"] == 100
