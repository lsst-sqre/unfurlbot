# Change log

unfurlbot is versioned with [semver](https://semver.org/).
Dependencies are updated to the latest available version during each release, and aren't noted here.

Find changes for the upcoming release in the project's [changelog.d directory](https://github.com/lsst-sqre/unfurlbot/tree/main/changelog.d/).

<!-- scriv-insert-here -->

<a id='changelog-0.5.6'></a>
## 0.5.6 (2026-12-08)

### Bug fixes

- Unfurlbot no longer writes its Slack bot token to its log. When Slack rejected a `chat.postMessage` request (a response with `ok` set to false), the "Failed to send Slack message" error log recorded the token as its `reply_message` field. That field now holds the message that was posted, as intended. The token is also no longer added to the JSON body of the request, where Slack does not accept it. It is sent only in the `Authorization` header.

### Other changes

- Unfurlbot now uses [HTTPX2](https://pydantic.dev/docs/httpx2/get-started/) instead of HTTPX for its requests to the Jira Data Proxy and to Slack, following Safir 16.0.0, which switched all of its interfaces to HTTPX2 because HTTPX is no longer publicly maintained. Safir 16.0.0 or later is now required. Apart from the bug fix above, Unfurlbot sends the same requests and handles the responses in the same way, but there are a few differences that operators may notice. On requests to the Jira Data Proxy and to Slack, the `User-Agent` is now `python-httpx2/<version>` rather than `python-httpx/<version>` and `Accept-Encoding` also offers `zstd`. HTTPX2 verifies TLS certificates against the operating system's trust store, which in the Docker image is the Debian `ca-certificates` package, rather than the certifi bundle. Its loggers are named `httpx2` and `httpcore2` rather than `httpx` and `httpcore`.

- The requests to the Jira Data Proxy and to Slack's `chat.postMessage` method are now covered by the test suite.

- Update pinned dependencies, including FastAPI 0.165.2, Uvicorn 0.56.0, faststream 0.7.9, faststream-fastapi 1.5.0, aiokafka 0.15.0, redis 8.2.0, and uv 0.13.13 (in the Dockerfile, CI, and pre-commit configuration as well as `uv.lock`).

<a id='changelog-0.5.5'></a>
## 0.5.5 (2026-11-19)

### Other changes

- Update pinned dependencies, including FastAPI 0.165, Starlette 1.10, Pydantic 2.14, faststream 0.7.8, faststream-fastapi 1.4.0, Safir 15.2.3, and uv 0.13.9 (in the Dockerfile, CI, and pre-commit configuration as well as `uv.lock`). This also picks up the security fixes proposed by Dependabot for soupsieve (now 4.1.2) and tornado (now 6.6.1). Both are only installed through the `docs` dependency group and are not part of the Docker image.

<a id='changelog-0.5.4'></a>
## 0.5.4 (2026-10-21)

### Other changes

- Update to faststream 0.7.5 and faststream-fastapi 1.3.1. Kafka consumers now learn which message they are handling from a broker middleware, `MessageContextMiddleware`, instead of from `faststream_fastapi.Context("message")`, which resolves to nothing under faststream 0.7.5 and made every consumer fail with `AttributeError: 'EmptyPlaceholder' object has no attribute 'raw_message'`. faststream-fastapi 1.3.1 also now starts the broker inside the application lifespan rather than around it, so nothing in Unfurlbot's startup may rely on a connected broker (nothing did).

- Update to faststream 0.7.6. That release gives `KafkaBroker` a broker-config type argument that faststream-fastapi 1.3.1's `FastStreamAPI` signature does not accept yet, so the `FastStreamAPI(...)` call in `unfurlbot.main` now carries a documented `# type: ignore[arg-type,unused-ignore]`. This is a type-checking accommodation only; there is no change in behavior.

- Update certifi to 2026.10.19 and uv to 0.13.4 ([GHSA-6q48-6c7w-9gw2](https://github.com/advisories/GHSA-6q48-6c7w-9gw2), [GHSA-hq85-5cpj-mr62](https://github.com/advisories/GHSA-hq85-5cpj-mr62)). Earlier versions of both trust the `emSign ECC Root CA - G3` root certificate, whose intermediate CAs have compromised private keys. uv is updated in the Dockerfile, CI, and pre-commit configuration as well as `uv.lock`. The rebuilt image also picks up Debian's `ca-certificates` security update ([DSA-6572-1](https://security-tracker.debian.org/tracker/DSA-6572-1)), which removes the same root from the system trust store.

- Include the Dependabot security updates for PyJWT 2.15.0.

- The Docker base image is now `python:3.14.7-slim-trixie` (Debian 13).

<a id='changelog-0.5.3'></a>
## 0.5.3 (2026-08-13)

### Other changes

- Adopted [`faststream_fastapi`](https://faststream-community.github.io/faststream_fastapi/) in place of FastStream's now-deprecated built-in FastAPI plugin (`faststream.kafka.fastapi.KafkaRouter`), which FastStream will remove in 1.0.0. The Kafka subscriber now hangs off a plain `KafkaBroker`, and `FastStreamAPI` wraps the FastAPI app to start and stop the broker around its lifespan. `fastapi.Depends` continues to work inside Kafka handlers, so the `ConsumerContext` injection is unchanged.

- Re-synced the vendored `ruff-shared.toml` with the `lsst/templates` `fastapi_safir_app` copy to ignore `CPY001` (`missing-copyright-notice`), which ruff 0.16 stabilized out of preview and which would otherwise fire on every source file under `select = ["ALL"]`.

- Use [prek](https://github.com/j178/prek) in place of `pre-commit` to run the hooks, in the `lint` dependency group, the `Makefile`, the noxfile `lint` session, and CI. `.pre-commit-config.yaml` is unchanged — prek consumes it as-is — so the hook set and its revisions are the same.

<a id='changelog-0.5.2'></a>
## 0.5.2 (2026-07-20)

### Other changes

- The CI `build` job now also runs for Dependabot pull requests, building the Docker image for both `linux/amd64` and `linux/arm64` without pushing it. This reports the required `build / manifest` status check (as a passing `skipped` conclusion) so Dependabot PRs can satisfy the `main` branch ruleset and auto-merge. Release and ticket-branch builds are unchanged and still push images.

- Update pinned dependencies and pre-commit hooks.

<a id='changelog-0.5.1'></a>
## 0.5.1 (2026-06-19)

### Other changes

- Unfurlbot now requires Python 3.14.

- Container images are now built for both `linux/amd64` and `linux/arm64`.

- Modernized the application infrastructure to the current SQuaRE app archetype. This includes upgrading FastStream from 0.5 to 0.7 (keeping the `KafkaRouter` + AsyncAPI design), bumping Safir to 15 and rubin-squarebot to 0.10 along with the FastAPI, uvicorn, pydantic, and starlette floors, pinning uv to 0.11.21, refreshing the pre-commit hooks and ruff configuration, and rebuilding the GitHub Actions CI for multiplatform image builds.

<a id='changelog-0.5.0'></a>

## 0.5.0 (2025-01-28)

### New features

- Unfurlbot now ignores trigger messages if they are older than `UNFURLBOT_SLACK_TRIGGER_MESSAGE_TTL` (a time in seconds). This prevents unfurling messages that are no longer relevant and mitigates circumstances where Unfurlbot may be processing old messages.

### Other changes

- Refactored the `DomainUnfurler` base class so that the `process_slack` method now calls two hooks that subclasses need to implement: `extract_tokens` and `create_slack_message`. With this structure the pipeline for processing Slack messages is more consistent and easier to implement for new unfurling domains.

- Improved logging. All log messages for a given token include context about the token, token type (e.g. `jira`), the channel ID, and the timestamps of the triggering message and thread (if applicable). Log messages are sent for `Sent unfurl` events, and warnings are logged for `Ignoring stale trigger message` events.

<a id='changelog-0.4.0'></a>

## 0.4.0 (2024-12-05)

### New features

- Allow configuration of the timeout when making requests to the Jira server instead of only using the 20s default.

<a id='changelog-0.3.2'></a>

## 0.3.2 (2024-12-02)

### Bug fixes

- Require Jira ticket references start at a word boundary so that, for example, `LDM-1234` is not detected as ticket `DM-1234`.

<a id='changelog-0.3.1'></a>

## 0.3.1 (2024-10-10)

### Bug fixes

- Fix processing of bot messages by updating to the latest Kafka models.

<a id='changelog-0.3.0'></a>

## 0.3.0 (2024-07-25)

### New features

- Unfurlbot now processes messages from other bots.

<a id='changelog-0.2.2'></a>

## 0.2.2 (2024-07-22)

### Bug fixes

- Make `description` optional in the JiraIssueSummmary model. Rubin epics typically do not have descriptions in the same manner as regular issues. Since we don't use the description field in the unfurl, we can safely make it optional.
- Normalize dates in the JiraIssueSummary so that they are consistently converted to the UTC timezone.
- Updated `ProcessContext` to call `aclose` rather than `close` on the Redis client.

### Other changes

- Unfurlbot is now formatted with Ruff.
- Adopt uv and tox-uv for package installation and dependency resolution.

<a id='changelog-0.2.1'></a>

## 0.2.1 (2024-04-03)

### Bug fixes

- Stop using the mrkdwn quote in the main unfurled content because it down't present well in mobile views.

<a id='changelog-0.2.0'></a>

## 0.2.0 (2024-03-04)

### New features

- Unfurlbot now uses Redis to store unfurl events and debounce unfurls to the same channel or thread. By default, Unfurlbot won't unfurl the same Jira issue to the same channel or thread more than once every 5 minutes. This can be configured with the `UNFURLBOT_SLACK_DEBOUNCE_TIME` environment variable.

<a id='changelog-0.1.0'></a>

## 0.1.0 (2024-02-29)

### New features

- This is the first release of Unfurlbot. Unfurlbot listens to messages from [Squarebot](https://github.com/lsst-sqre/squarebot) over Kafka and unfurls information about identifiers back to the conversation. At release, Unfurlbot supports unfurling Jira issue keys mentioned in Slack. Unfurlbot works with the [Jira Data Proxy](https://github.com/lsst-sqre/jira-data-proxy) to fetch Jira issue information. On release, Unfurlbot is missing the following features:

  - Unfurls are not debounced, so Unfurlbot will respond with the same unfurl message in a conversation if its mentioned several times.

  - Attachments are not scanned for content.
