"""A device payload the caller can fix must come back as a client error, not a 500."""
import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from backend.database.db import Base
from backend.main import app  # noqa: F401 - register related models
from backend.routers.sensor_ingest import ingest_single_device


def test_missing_or_empty_ip_address_is_rejected_without_a_server_error(tmp_path):
    async def check():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'ingest.db'}")
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            async with async_sessionmaker(engine, expire_on_commit=False)() as db:
                user = SimpleNamespace(id=1)
                for payload in ({}, {"ip_address": ""}, {"ip_address": "   "}, {"ip_address": 12345}):
                    with pytest.raises(HTTPException) as error:
                        await ingest_single_device(payload, current_user=user, db=db)
                    assert error.value.status_code == 400
                    assert "ip_address" in error.value.detail
        finally:
            await engine.dispose()
    asyncio.run(check())


def test_a_device_with_an_ip_address_is_still_ingested(tmp_path):
    async def check():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'ingest-ok.db'}")
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            async with async_sessionmaker(engine, expire_on_commit=False)() as db:
                result = await ingest_single_device(
                    {"ip_address": "192.0.2.9", "hostname": "probe-1", "device_type": "plc"},
                    current_user=SimpleNamespace(id=1), db=db,
                )
                assert result["status"] == "success"
                assert result["device_id"]
        finally:
            await engine.dispose()
    asyncio.run(check())
