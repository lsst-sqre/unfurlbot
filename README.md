# Unfurlbot

Unfurlbot is a [Squarebot](https://squarebot.lsst.io) backend that provides links to tokens like Jira issue keys in Slack.

Unfurlbot is developed with [FastAPI](https://fastapi.tiangolo.com), [FastStream](https://faststream.airt.ai/latest/), and [Safir](https://safir.lsst.io) and is deployed with [Phalanx](https://phalanx.lsst.io) to Rubin Observatory's Roundtable cluster for internal developer services.

## Development

Unfurlbot targets **Python 3.14** and uses [uv](https://docs.astral.sh/uv/) for dependency management, with a single committed `uv.lock`. The uv version that CI and the Docker image build install is pinned in `UV_VERSION` in the workflows and in the uv image tag in the `Dockerfile`.

### Environment set up

```bash
make init
```

`make init` runs `uv sync --frozen --all-groups` from the committed `uv.lock` and installs the Git hooks with prek. A dev container is also provided under `.devcontainer/` (Python 3.14 + uv).

### Testing and linting

```bash
make lint     # prek hooks (Ruff, uv-lock, file checks) on all files
make typing   # mypy via nox
make test     # pytest via nox (stands up Kafka with testcontainers; needs Docker)
```

These delegate to nox; you can also run the sessions directly, e.g. `uv run --only-group=nox nox -s test`. The `test` session stands up a Kafka broker via [testcontainers](https://testcontainers-python.readthedocs.io/), so Docker must be available. Run `uv run --only-group=nox nox` to run lint, typing, and test together, or `uv run --only-group=nox nox -l` to list all sessions.

### Running the app

```bash
make run
```

### Updating dependencies

```bash
make update-deps
```

`make update-deps` regenerates `uv.lock`, updates the prek hooks (see below), and runs `./scripts/update-uv-version.sh`. Use `make update` to do that and re-run `make init`.

`./scripts/update-uv-version.sh` looks up the newest uv release that is at least seven days old and writes it to `UV_VERSION` in the workflows under `.github/workflows/` and to the uv image tag in the `Dockerfile` (every `Dockerfile*` in the repository root). The script takes no version argument. It doesn't change `.devcontainer/Dockerfile`, which has its own uv pin.

### Lint hooks

prek runs the hooks in `.pre-commit-config.yaml`: on each commit once `make init` has installed them, with `make lint`, and in the `lint` job of CI.

Each hook repository is pinned to a commit, with the tag in a comment:

```yaml
rev: 3e8a8703264a2f4a69428a0aa4dcb512790b2c8c  # frozen: v6.0.0
```

The pin protects against a tag that is moved in the hook repository. A pinned hook still installs its tool from PyPI.

`make update-deps` runs `prek autoupdate --freeze --cooldown-days 7`, which moves each hook to its newest tag that is at least seven days old and updates the commit and the comment together. It also passes the tag patterns in the `PREK_EXCLUDE_TAGS` variable of the `Makefile` as `--exclude-tag` options, so that a hook doesn't move to a pre-release tag such as `v4.0.0-alpha.8` or `10.0.0b4`. Don't run a plain `prek autoupdate`: it replaces the commits with tags and takes a pre-release when it is the newest tag.

The seven-day wait applies to the hooks only. `make update-deps` moves the packages in `uv.lock` to their newest release right away.

### Dependabot

Dependabot opens a grouped pull request each month for each of:

- the GitHub Actions in the workflows;
- the Docker base image in the `Dockerfile` (patch releases of Python only);
- the hooks in `.pre-commit-config.yaml`, where it updates the commit and the comment of each pin together.

Each of these updates waits seven days before it takes a release. Dependabot security updates don't wait. Dependabot has no version updates for the Python dependencies in `uv.lock`; `make update-deps` updates them.
