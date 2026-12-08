"""Tests for unfurling a Slack message through the SlackUnfurlService."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path

import httpx2
import pytest
import respx
from pydantic import SecretStr
from rubin.squarebot.models.kafka import SquarebotSlackMessageValue
from rubin.squarebot.models.slack import SlackChannelType, SlackMessageType
from structlog.testing import capture_logs

from unfurlbot.config import config
from unfurlbot.factory import Factory
from unfurlbot.storage.unfurleventstore import SlackUnfurlEventStore

CHAT_POST_MESSAGE_URL = "https://slack.com/api/chat.postMessage"
ISSUE_URL = f"{config.jira_proxy_url}/rest/api/2/issue/DM-42877"
ISSUE_DATA = json.loads(
    (
        Path(__file__).parent.parent / "storage" / "data" / "DM-42877.json"
    ).read_text()
)
CHANNEL = "C0123456789"
THREAD_TS = "1700000000.000100"


class InMemoryUnfurlEventStore(SlackUnfurlEventStore):
    """An unfurl event store that keeps its events in memory, not in Redis."""

    def __init__(self) -> None:
        self.events: list[tuple[str, str, str | None]] = []

    async def add_event(
        self, channel: str, token: str, thread_ts: str | None = None
    ) -> None:
        self.events.append((channel, token, thread_ts))

    async def has_event(
        self, channel: str, token: str, thread_ts: str | None = None
    ) -> bool:
        return (channel, token, thread_ts) in self.events


@pytest.fixture
def unfurl_event_store(
    monkeypatch: pytest.MonkeyPatch,
) -> InMemoryUnfurlEventStore:
    """Replace the Redis-backed unfurl event store with one in memory.

    The tests run without Redis. Everything else that the factory builds,
    including the HTTP client, is what the application uses.
    """
    store = InMemoryUnfurlEventStore()
    monkeypatch.setattr(
        Factory, "get_slack_unfurl_event_store", lambda _: store
    )
    return store


def make_message(text: str) -> SquarebotSlackMessageValue:
    """Create a message that was just sent in a Slack thread."""
    return SquarebotSlackMessageValue(
        type=SlackMessageType.message,
        channel=CHANNEL,
        channel_type=SlackChannelType.channel,
        user="U0123456789",
        ts=str(datetime.now(tz=UTC).timestamp()),
        thread_ts=THREAD_TS,
        text=text,
        slack_event="{}",
    )


@pytest.mark.asyncio
async def test_unfurl_posts_the_issue_to_slack(
    factory: Factory,
    httpx2_mock: respx.MockRouter,
    unfurl_event_store: InMemoryUnfurlEventStore,
) -> None:
    """A Jira issue key is unfurled with one ``chat.postMessage`` request,
    authenticated with the Slack token and threaded onto the message.
    """
    jira_route = httpx2_mock.get(ISSUE_URL).respond(json=ISSUE_DATA)
    slack_route = httpx2_mock.post(CHAT_POST_MESSAGE_URL).respond(
        json={"ok": True}
    )

    unfurler = factory.get_slack_unfurler()
    await unfurler.process_message(make_message("Working on DM-42877"))

    assert jira_route.call_count == 1
    assert slack_route.call_count == 1
    request = slack_route.calls.last.request
    token = config.slack_token.get_secret_value()
    assert request.headers["Authorization"] == f"Bearer {token}"
    assert request.headers["Content-Type"] == "application/json; charset=utf-8"
    body = json.loads(request.content)
    summary = (
        "unfurlbot: Create a ticket/identifier unfurler for squarebot/Slack"
    )
    assert body["channel"] == CHANNEL
    assert body["thread_ts"] == THREAD_TS
    assert body["text"] == f"DM-42877 (In Progress) {summary}"
    assert body["blocks"][0]["text"]["text"] == (
        f"<{config.jira_root_url}/browse/DM-42877|*DM-42877*> {summary}"
    )
    assert unfurl_event_store.events == [(CHANNEL, "DM-42877", THREAD_TS)]


@pytest.mark.asyncio
async def test_unfurl_logs_a_message_that_slack_rejects(
    factory: Factory,
    httpx2_mock: respx.MockRouter,
    unfurl_event_store: InMemoryUnfurlEventStore,
) -> None:
    """Slack reports a rejected message in a 200 response with ``ok`` set to
    false. That is logged as an error rather than raised to the consumer.
    """
    rejection = {"ok": False, "error": "channel_not_found"}
    httpx2_mock.get(ISSUE_URL).respond(json=ISSUE_DATA)
    slack_route = httpx2_mock.post(CHAT_POST_MESSAGE_URL).respond(
        json=rejection
    )

    unfurler = factory.get_slack_unfurler()
    with capture_logs() as logs:
        await unfurler.process_message(make_message("Working on DM-42877"))

    assert slack_route.call_count == 1
    errors = [log for log in logs if log["log_level"] == "error"]
    assert len(errors) == 1
    assert errors[0]["event"] == "Failed to send Slack message"
    assert errors[0]["response"] == rejection
    assert errors[0]["status_code"] == httpx2.codes.OK
    assert errors[0]["token"] == "DM-42877"


@pytest.mark.asyncio
async def test_rejected_post_does_not_log_the_slack_token(
    factory: Factory,
    httpx2_mock: respx.MockRouter,
    unfurl_event_store: InMemoryUnfurlEventStore,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """When Slack rejects a ``chat.postMessage`` request, the error log
    carries the message that was posted and not the Slack bot token, which
    is sent only in the ``Authorization`` header.
    """
    # A value that cannot be mistaken for anything else in a log record.
    monkeypatch.setattr(
        config, "slack_token", SecretStr("dummy-slack-bot-token")
    )
    token = config.slack_token.get_secret_value()
    caplog.set_level(logging.DEBUG)
    rejection = {"ok": False, "error": "channel_not_found"}
    httpx2_mock.get(ISSUE_URL).respond(json=ISSUE_DATA)
    slack_route = httpx2_mock.post(CHAT_POST_MESSAGE_URL).respond(
        json=rejection
    )

    unfurler = factory.get_slack_unfurler()
    with capture_logs() as logs:
        await unfurler.process_message(make_message("Working on DM-42877"))

    # Neither the structlog events nor the standard library log records
    # (HTTPX2 logs each request) contain the token.
    assert token not in repr(logs)
    assert token not in caplog.text

    # The request authenticates with the header alone. Slack does not accept
    # a token as an attribute of a JSON body.
    assert slack_route.call_count == 1
    request = slack_route.calls.last.request
    assert request.headers["Authorization"] == f"Bearer {token}"
    assert token not in request.content.decode()
    body = json.loads(request.content)
    assert "token" not in body
    assert body["channel"] == CHANNEL
    assert body["thread_ts"] == THREAD_TS

    # The error log carries Slack's response and the message that was posted.
    errors = [log for log in logs if log["log_level"] == "error"]
    assert len(errors) == 1
    assert errors[0]["event"] == "Failed to send Slack message"
    assert errors[0]["response"] == rejection
    assert errors[0]["status_code"] == httpx2.codes.OK
    assert errors[0]["reply_message"] == body


@pytest.mark.asyncio
async def test_unfurl_raises_when_slack_cannot_be_reached(
    factory: Factory,
    httpx2_mock: respx.MockRouter,
    unfurl_event_store: InMemoryUnfurlEventStore,
) -> None:
    """A failure to connect to Slack is raised to the consumer, and the
    unfurl is not recorded as sent.
    """
    httpx2_mock.get(ISSUE_URL).respond(json=ISSUE_DATA)
    slack_route = httpx2_mock.post(CHAT_POST_MESSAGE_URL).mock(
        side_effect=httpx2.ConnectError("All connection attempts failed")
    )

    unfurler = factory.get_slack_unfurler()
    with pytest.raises(httpx2.ConnectError):
        await unfurler.process_message(make_message("Working on DM-42877"))

    assert slack_route.call_count == 1
    assert unfurl_event_store.events == []
