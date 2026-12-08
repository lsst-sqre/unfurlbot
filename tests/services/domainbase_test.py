"""Tests for the DomainUnfurler base class."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock

import httpx2
import pytest
from pydantic import SecretStr
from rubin.squarebot.models.kafka import SquarebotSlackMessageValue
from rubin.squarebot.models.slack import SlackChannelType, SlackMessageType
from structlog import get_logger
from structlog.testing import capture_logs

from unfurlbot.config import config
from unfurlbot.services.jiraunfurler import JiraUnfurler
from unfurlbot.storage.jiraissues import JiraIssueClient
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


@pytest.mark.asyncio
async def test_rejected_post_does_not_log_the_slack_token(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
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
    slack_requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url == CHAT_POST_MESSAGE_URL:
            slack_requests.append(request)
            return httpx2.Response(200, json=rejection)
        assert request.url == ISSUE_URL
        return httpx2.Response(200, json=ISSUE_DATA)

    unfurl_event_store = AsyncMock(spec=SlackUnfurlEventStore)
    unfurl_event_store.has_event.return_value = False
    message = SquarebotSlackMessageValue(
        type=SlackMessageType.message,
        channel=CHANNEL,
        channel_type=SlackChannelType.channel,
        user="U0123456789",
        ts=str(datetime.now(tz=UTC).timestamp()),
        thread_ts=THREAD_TS,
        text="Working on DM-42877",
        slack_event="{}",
    )
    async with httpx2.AsyncClient(
        transport=httpx2.MockTransport(handler)
    ) as http_client:
        unfurler = JiraUnfurler(
            jira_client=JiraIssueClient(
                proxy_url=config.jira_proxy_url,
                http_client=http_client,
                token=config.gafaelfawr_token.get_secret_value(),
            ),
            http_client=http_client,
            logger=get_logger("unfurlbot"),
            unfurl_event_store=unfurl_event_store,
        )
        with capture_logs() as logs:
            await unfurler.process_slack(message)

    # Neither the structlog events nor the standard library log records
    # (HTTPX2 logs each request) contain the token.
    assert token not in repr(logs)
    assert token not in caplog.text

    # The request authenticates with the header alone. Slack does not accept
    # a token as an attribute of a JSON body.
    assert len(slack_requests) == 1
    request = slack_requests[0]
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
