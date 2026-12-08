"""Tests for the JiraIssues storage service."""

from __future__ import annotations

import json
from pathlib import Path

import httpx2
import pytest
import respx

from unfurlbot.config import config
from unfurlbot.factory import Factory
from unfurlbot.storage.jiraissues import JiraIssueSummary


def issue_url(issue_key: str) -> str:
    """Return the URL of an issue in the Jira Data Proxy."""
    return f"{config.jira_proxy_url}/rest/api/2/issue/{issue_key}"


@pytest.mark.asyncio
async def test_get_issue_requests_the_jira_data_proxy(
    factory: Factory, httpx2_mock: respx.MockRouter
) -> None:
    """An issue is fetched from the Jira Data Proxy with the Gafaelfawr
    token, within the configured timeout.
    """
    data = json.loads(
        (Path(__file__).parent / "data" / "DM-42877.json").read_text()
    )
    route = httpx2_mock.get(issue_url("DM-42877")).respond(json=data)

    issue = await factory.get_jira_client().get_issue("DM-42877")

    assert route.call_count == 1
    request = route.calls.last.request
    token = config.gafaelfawr_token.get_secret_value()
    assert request.headers["Authorization"] == f"Bearer {token}"
    timeout = config.jira_timeout.total_seconds()
    assert request.extensions["timeout"] == {
        "connect": timeout,
        "read": timeout,
        "write": timeout,
        "pool": timeout,
    }
    assert issue.key == "DM-42877"
    assert issue.status_label == "In Progress"


@pytest.mark.asyncio
async def test_get_issue_raises_for_an_error_response(
    factory: Factory, httpx2_mock: respx.MockRouter
) -> None:
    """An error status from the Jira Data Proxy is raised to the caller."""
    httpx2_mock.get(issue_url("DM-0")).respond(
        404, json={"errorMessages": ["Issue does not exist."], "errors": {}}
    )

    with pytest.raises(httpx2.HTTPStatusError) as exc_info:
        await factory.get_jira_client().get_issue("DM-0")

    assert exc_info.value.response.status_code == httpx2.codes.NOT_FOUND


@pytest.mark.asyncio
async def test_get_issue_raises_for_a_timeout(
    factory: Factory, httpx2_mock: respx.MockRouter
) -> None:
    """A request that times out is raised to the caller, not retried."""
    route = httpx2_mock.get(issue_url("DM-42877")).mock(
        side_effect=httpx2.ReadTimeout("timed out")
    )

    with pytest.raises(httpx2.ReadTimeout):
        await factory.get_jira_client().get_issue("DM-42877")

    assert route.call_count == 1


def test_parsing_dm_42877() -> None:
    """Test that the DM-42877 issue can be parsed into a JiraIssueSummary."""
    p = Path(__file__).parent / "data" / "DM-42877.json"
    issue = JiraIssueSummary.from_json(json.loads(p.read_text()))

    assert issue.key == "DM-42877"
    assert issue.summary == (
        "unfurlbot: Create a ticket/identifier unfurler for squarebot/Slack"
    )
    assert issue.status_label == "In Progress"
    assert issue.date_created.isoformat() == "2024-02-13T16:23:06+00:00"
    assert issue.description is not None
    assert issue.description.startswith(
        "This backend for Squarebot will replace",
    )
    assert issue.reporter_name == "Jonathan Sick"
    assert issue.assignee_name == "Jonathan Sick"
    assert issue.date_resolved is None
    assert issue.homepage == "https://jira.lsstcorp.org/browse/DM-42877"


def test_parsing_dm_42711() -> None:
    """Test parsing DM-42711 into a JiraIssueSummary."""
    p = Path(__file__).parent / "data" / "DM-42711.json"
    issue = JiraIssueSummary.from_json(json.loads(p.read_text()))
    assert issue.key == "DM-42711"
    assert issue.summary == (
        "Technote: Wrap code samples that don't have captions"
    )
    assert issue.status_label == "Done"
    assert issue.date_created.isoformat() == "2024-01-29T23:08:48+00:00"
    assert issue.reporter_name == "Jonathan Sick"
    assert issue.assignee_name == "Jonathan Sick"
    assert issue.date_resolved is not None
    assert issue.date_resolved.isoformat() == "2024-01-30T23:11:11+00:00"
    assert issue.homepage == "https://jira.lsstcorp.org/browse/DM-42711"


def test_parsing_rfc_880() -> None:
    """Test parsing RFC-880 into a JiraIssueSummary."""
    p = Path(__file__).parent / "data" / "RFC-880.json"
    issue = JiraIssueSummary.from_json(json.loads(p.read_text()))
    assert issue.key == "RFC-880"
    assert (
        issue.summary == "Allow package docstrings in python automodapi docs."
    )
    assert issue.status_label == "Withdrawn"
    assert issue.date_created.isoformat() == "2022-09-23T21:50:08+00:00"
    assert issue.reporter_name == "John Parejko"
    assert issue.assignee_name == "John Parejko"
    assert issue.date_resolved is not None
    assert issue.date_resolved.isoformat() == "2024-01-31T23:21:23+00:00"
    assert issue.homepage == "https://jira.lsstcorp.org/browse/RFC-880"


def test_parsing_dm_37782() -> None:
    """Test parsing DM-37782 (an epic) into a JiraIssueSummary."""
    p = Path(__file__).parent / "data" / "DM-37782.json"
    issue = JiraIssueSummary.from_json(json.loads(p.read_text()))
    assert issue.key == "DM-37782"
    assert issue.summary == (
        "Documentation services and front end development and support"
    )
    assert issue.status_label == "In Progress"
    assert issue.date_created.isoformat() == "2023-01-30T21:20:55+00:00"
    assert issue.assignee_name == "Jonathan Sick"
    assert issue.reporter_name == "frossie"
    assert issue.date_resolved is None
    assert issue.homepage == "https://jira.lsstcorp.org/browse/DM-37782"
