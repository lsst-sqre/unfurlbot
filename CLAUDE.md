# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Unfurlbot is a Squarebot backend that provides link unfurling for tokens like Jira issue keys in Slack messages. It's deployed with Phalanx to Rubin Observatory's Roundtable cluster.

**Tech Stack:**
- Python 3.14 (pinned via `.python-version`; `requires-python = ">=3.14"`)
- uv for dependency management (a single committed `uv.lock`); the uv version that CI and the Docker image build install is `UV_VERSION` in the workflows and the uv image tag in the `Dockerfile`
- FastAPI for HTTP endpoints
- FastStream for Kafka message consumption
- Safir library for Rubin Observatory infrastructure patterns
- Redis for caching/deduplication
- Pydantic for configuration and validation

## Development Commands

### Initial Setup
```bash
make init
```
Sets up the development environment by installing dependencies with uv and installing the Git hooks with prek.

### Running the Application
```bash
make run
# Or directly:
uv run uvicorn unfurlbot.main:app --reload
```
Starts the development server with auto-reload enabled via uvicorn.

### Testing

**Note:** Always run nox with `uv run --only-group=nox nox` to ensure nox uses the correct dependency group. The `test` session stands up Kafka via testcontainers (Docker must be running) and sets the required `UNFURLBOT_*` / `KAFKA_*` env vars, so run focused tests through nox rather than `uv run pytest` directly.

```bash
# Run the test suite (convenience target)
make test

# Run all default sessions (lint, typing, test)
uv run --only-group=nox nox

# Run all tests with coverage
uv run --only-group=nox nox -s test

# Run a specific test through the nox test session
uv run --only-group=nox nox -s test -- tests/services/jiraunfurler_test.py

# Run a specific test by node id
uv run --only-group=nox nox -s test -- tests/services/jiraunfurler_test.py::test_name

# View coverage report
uv run --only-group=nox nox -s test-coverage
```

### Type Checking
```bash
make typing
# Or directly:
uv run --only-group=nox nox -s typing
```
Runs mypy on the noxfile, src, and tests.

### Linting
```bash
make lint
# Or directly:
uv run --only-group=lint prek run --all-files
# (nox session equivalent:)
uv run --only-group=nox nox -s lint
```
Runs the hooks in `.pre-commit-config.yaml` with prek: Ruff for formatting and linting, `uv-lock`, and the file checks from pre-commit-hooks.

### Dependency Management
```bash
# Update all dependencies and re-run make init
make update

# Update only dependency pins: uv.lock, the prek hook pins and the pinned uv
# version, each to the newest release that is at least seven days old
make update-deps

# Run only ./scripts/update-uv-version.sh (the script takes no version
# argument)
make update-uv
```
Uses uv to manage dependencies via `uv.lock`. Dependencies are defined in `pyproject.toml` using PEP 735 dependency groups. `make update-deps` also runs `./scripts/update-uv-version.sh`, which looks up the newest uv release that is at least seven days old and writes it to the `UV_VERSION` env in the GitHub Actions workflows and to the uv image tag in the production `Dockerfile` (every `Dockerfile*` in the repository root). The script takes no version argument, and it does not change `.devcontainer/Dockerfile`, which has its own uv pin.

**Hooks:** each hook repository in `.pre-commit-config.yaml` is pinned to a commit SHA with a `# frozen: <tag>` comment. Update the pins with `make update-deps` (`prek autoupdate --freeze --cooldown-days 7`, with the `--exclude-tag` patterns in `PREK_EXCLUDE_TAGS` that skip pre-release tags); **never run a plain `prek autoupdate`**, which puts tags back and takes pre-releases. The hooks wait seven days before they take a release, like the packages in `uv.lock`. A pinned hook still installs its tool from PyPI, so the pin covers the hook repository only.

**Dependency updates:** Dependabot opens monthly grouped pull requests for the GitHub Actions, the Docker base image, `uv` (the dependencies that `pyproject.toml` names, together with `uv.lock`) and `pre-commit` (the hook pins, where it updates the commit and the `# frozen:` comment together). Each of these updates waits seven days before it takes a release; security updates do not wait. `make update-deps` waits the same seven days (`uv lock --upgrade --exclude-newer "7 days"`, then a plain `uv lock` that removes the cutoff uv records in `uv.lock`), except for the packages in `UV_COOLDOWN_EXEMPT` in the `Makefile` (the ones Rubin publishes: documenteer, rubin-squarebot, safir, safir-logging; add a name there to exempt another). A package that is only in `uv.lock` moves with `make update-deps` or a Dependabot security update. `UV_VERSION` in the workflows and the uv image in the `Dockerfile` move **only** with `make update-deps`; nothing compares them with the `uv` pin in `uv.lock` or the `uv-lock` hook, which Dependabot can raise on its own. `make update-deps` moves a locked release that is less than seven days old back to an older one unless the package is exempt; `uv lock --upgrade-package <name>` takes it again. When `make update-deps` stops with "No solution found", or moves back a release that has to stay, follow "When the wait blocks a release you need" in `README.md` (a temporary exemption together with a pin). Don't set `exclude-newer` under `[tool.uv]`: it would also apply to Dependabot's uv runs and to every `uv sync`.

### Available Nox Sessions

The project uses nox for test automation. Available sessions (defined in `noxfile.py`):

- **lint**: Run the prek hooks on all files
- **typing**: Run mypy type checking on src and tests
- **test**: Run pytest with Kafka testcontainers (includes coverage)
- **test-coverage**: Run tests and display coverage report
- **docs**: Build Sphinx documentation
- **docs-linkcheck**: Check documentation links

Default sessions (run with `uv run --only-group=nox nox`): lint, typing, test

## Architecture

### Request Flow

1. **Kafka Message Ingestion**: Kafka messages from Squarebot arrive on various topics (message.channels, message.groups, message.im, message.mpim)
2. **Consumer Processing**: The `handle_slack_message` function in `handlers/kafka.py` receives messages
3. **Context Creation**: `ConsumerContextDependency` creates a `ConsumerContext` with logger and factory for each message
4. **Unfurling Pipeline**: The `SlackUnfurlService` orchestrates domain-specific unfurlers (currently just Jira)
5. **Token Detection**: Domain unfurlers extract tokens from message text (e.g., "DM-12345")
6. **Deduplication**: Redis-backed `SlackUnfurlEventStore` prevents duplicate unfurls
7. **Message Posting**: Unfurlers post Block Kit messages to Slack via the chat.postMessage API

### Key Components

**Factory Pattern** (`factory.py`):
- `ProcessContext`: Holds singleton resources (HTTP client, Redis) shared across all requests
- `Factory`: Creates service instances with proper dependency injection and logger binding

**Consumer Context** (`dependencies/consumercontext.py`):
- Provides per-message context to Kafka consumers
- Binds Kafka metadata (topic, partition, offset) to structured logger
- Manages Factory lifecycle with logger rebinding

**Domain Unfurlers** (`services/`):
- `DomainUnfurler`: Abstract base class defining the unfurler contract
  - `extract_tokens()`: Extract domain tokens from Slack message text
  - `create_slack_message()`: Generate Block Kit message for a token
  - Built-in debouncing and staleness checking
- `JiraUnfurler`: Detects Jira issue keys, fetches issue data, formats as Slack blocks
- `SlackUnfurlService`: Coordinates multiple domain unfurlers

**Storage Layers** (`storage/`):
- `JiraIssueClient`: Fetches issue data from Jira Data Proxy via Gafaelfawr authentication
- `SlackUnfurlEventStore`: Redis-based deduplication (key: channel+thread+token, TTL: slack_debounce_time)
- `SlackBlockKitMessage`: Type-safe Slack Block Kit message builder

### Configuration

All configuration is environment-based via Pydantic settings with `UNFURLBOT_` prefix. See `config.py` for the full schema. Key settings:

- `UNFURLBOT_ENVIRONMENT_URL`: Base URL for the environment
- `UNFURLBOT_GAFAELFAWR_TOKEN`: Token for accessing Jira Data Proxy
- `UNFURLBOT_SLACK_TOKEN`: Slack bot token
- `UNFURLBOT_JIRA_PROJECTS`: Comma-separated Jira project keys to recognize (e.g., "DM,RFC")
- `UNFURLBOT_SLACK_DEBOUNCE_TIME`: Seconds before same token can be unfurled again (default: 300)
- `UNFURLBOT_SLACK_TRIGGER_MESSAGE_TTL`: Max age of trigger message to process (default: 60)

### Testing Patterns

Tests use pytest with async support via pytest-asyncio. The `conftest.py` provides:
- `app` fixture: FastAPI app with lifespan management
- `client` fixture: HTTPX2 `AsyncClient` for API testing
- `factory` fixture: a `Factory` on a `ProcessContext` of its own, so the services it builds send requests with the application's own HTTP client

Mock external services (Slack API, Jira Data Proxy) in tests. The `ConsumerContextDependency` can be overridden for testing specific scenarios.

The application's HTTP client is an `httpx2.AsyncClient` (HTTPX2 is the maintained successor to HTTPX, and Safir uses it too). Keep `src/` and `tests/` on `httpx2` only:

- Mock outbound requests with the `httpx2_mock` fixture from `pytest-httpx2`, never `respx_mock` or a bare `respx.mock`. Those patch HTTPX only, so they would not intercept the application's requests, which would then go to the real network.
- `httpx2_mock` is a `respx` router. Set responses with `route.respond(...)`, and raise errors with HTTPX2 exception instances (`side_effect=httpx2.ConnectError("...")`). It fails a test that registers a route it never calls, and it refuses any request that no route matches.
- `httpx` and `httpx2` classes are unrelated: an `except httpx.HTTPError` never matches an HTTPX2 error, and mypy does not flag that. `httpx` is still installed as a dependency of Safir and respx, so a stray `import httpx` would not fail on import.
- The test suite runs without Redis. `tests/services/slackunfurler_test.py` replaces `Factory.get_slack_unfurl_event_store` with an in-memory store.

## Adding a New Domain Unfurler

1. Create a new class inheriting from `DomainUnfurler` in `services/`
2. Set `unfurler_domain` class variable to a unique identifier
3. Implement `extract_tokens()` to detect your tokens in Slack message text
4. Implement `create_slack_message()` to format Block Kit messages
5. Register the unfurler in `Factory.get_slack_unfurler()`
6. Add tests in `tests/services/`

## Code Style

- Uses Ruff for formatting and linting (configuration in `ruff-shared.toml`)
- Strict mypy settings: all functions must have type annotations
- docstrings follow Google/NumPy style (see existing code for examples)
- Use structured logging with bound loggers from structlog

## Dependencies

Dependencies are defined in `pyproject.toml` using PEP 735 dependency groups:
- `dependencies`: Runtime dependencies (FastAPI, Safir, FastStream, etc.)
- `dev`: Development and testing dependencies (pytest, pytest-httpx2, respx, etc.)
- `docs`: Documentation dependencies (Sphinx, documenteer, etc.)
- `lint`: Linting dependencies (ruff, prek)
- `nox`: Nox testing framework dependencies
- `typing`: Type checking dependencies (mypy, type stubs, etc.)

After editing dependencies in `pyproject.toml`, run `uv lock` to update the `uv.lock` file. `make update-deps` also upgrades every other pin (see "Dependency Management" above).
