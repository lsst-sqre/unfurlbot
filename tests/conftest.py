"""Test fixtures for unfurlbot tests."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest_asyncio
from asgi_lifespan import LifespanManager
from faststream_fastapi import FastStreamAPI
from httpx2 import ASGITransport, AsyncClient
from structlog import get_logger

from unfurlbot import main
from unfurlbot.factory import Factory, ProcessContext


@pytest_asyncio.fixture
async def app() -> AsyncIterator[FastStreamAPI]:
    """Return a configured test application.

    Wraps the application in a lifespan manager so that startup and shutdown
    events are sent during test execution. This also starts and stops the
    Kafka broker, inside the app's own lifespan.
    """
    async with LifespanManager(main.app, startup_timeout=30):
        yield main.app


@pytest_asyncio.fixture
async def client(app: FastStreamAPI) -> AsyncIterator[AsyncClient]:
    """Return an ``httpx2.AsyncClient`` configured to talk to the test app."""
    async with AsyncClient(
        base_url="https://example.com/", transport=ASGITransport(app=app)
    ) as client:
        yield client


@pytest_asyncio.fixture
async def factory() -> AsyncIterator[Factory]:
    """Return a factory on a process context of its own.

    The process context is the one the application creates, so the services
    and storage clients that the factory builds send their requests with the
    application's own HTTP client. Mock those requests with the
    ``httpx2_mock`` fixture.
    """
    process_context = await ProcessContext.create()
    try:
        yield Factory(
            logger=get_logger("unfurlbot"), process_context=process_context
        )
    finally:
        await process_context.aclose()
