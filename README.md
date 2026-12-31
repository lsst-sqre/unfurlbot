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

`make update-deps` updates every package in `uv.lock` and every prek hook (see below), and runs `./scripts/update-uv-version.sh`. Use `make update` to do that and re-run `make init`.

The command takes the newest release that is at least seven days old, for the packages, the hooks and uv itself. The packages that Rubin Observatory publishes are exempt from this wait, so the command takes their newest release. They are listed in the `UV_COOLDOWN_EXEMPT` variable in the `Makefile`: documenteer, rubin-squarebot, safir, and safir-logging. To exempt another package for good, add its name to that variable; to exempt one for a few days, see [below](#when-the-wait-blocks-a-release-you-need).

`./scripts/update-uv-version.sh` looks up the newest uv release that is at least seven days old and writes it to `UV_VERSION` in the workflows under `.github/workflows/` and to the uv image tag in the `Dockerfile` (every `Dockerfile*` in the repository root). After `make update-deps` this is the uv release that `uv.lock` pins. Nothing else changes those two, so CI and the image build use a new uv release only after a pull request made with `make update-deps`. The script takes no version argument. It doesn't change `.devcontainer/Dockerfile`, which has its own uv pin.

#### When the wait blocks a release you need

`make update-deps` can't take a release that is less than seven days old unless the package is exempt. You see that in two ways:

- `pyproject.toml` requires such a release, because you or a Dependabot security update raised a requirement. `make update-deps` stops with "No solution found", and the scheduled `Periodic CI` workflow, which runs it, fails the same way, until the release is seven days old.
- `uv.lock` holds such a release and `pyproject.toml` doesn't require it, for example after a Dependabot security update of a package that only the lock names. `make update-deps` moves the package back to an older release. `uv lock --upgrade-package <name>` after `make update-deps` takes the newer release again, but only until the next `make update-deps`.

To keep the release, exempt the package for now and pin it, in one commit:

1. In the `Makefile`, below the `UV_COOLDOWN_EXEMPT` list:

   ```make
   # Temporary: example-package 1.2.3 (released 2027-01-05).
   # Remove with its constraint in pyproject.toml after 2027-01-12:
   # https://github.com/lsst-sqre/unfurlbot/issues/<number>
   UV_COOLDOWN_EXEMPT += example-package
   ```

2. In `pyproject.toml`, under `[tool.uv]` (add the table if it isn't there yet):

   ```toml
   [tool.uv]
   # Temporary: see UV_COOLDOWN_EXEMPT in the Makefile.
   constraint-dependencies = ["example-package==1.2.3"]
   ```

   The pin is needed. An exempt package gets its newest release with no wait, so without the pin a later `make update-deps` could take a release that is newer than the one you checked.

3. Run `uv lock` and commit `uv.lock` with the two files. `uv.lock` records the constraint, and `uv lock --check` and `uv sync --locked` fail until it does.

4. Open an issue to remove both, and link it in the `Makefile` comment.

When the release is seven days old, delete the `+=` line and the constraint, and run `make update-deps`.

### Lint hooks

prek runs the hooks in `.pre-commit-config.yaml`: on each commit once `make init` has installed them, with `make lint`, and in the `lint` job of CI.

Each hook repository is pinned to a commit, with the tag in a comment:

```yaml
rev: 3e8a8703264a2f4a69428a0aa4dcb512790b2c8c  # frozen: v6.0.0
```

The pin protects against a tag that is moved in the hook repository. A pinned hook still installs its tool from PyPI.

`make update-deps` runs `prek autoupdate --freeze --cooldown-days 7`, which moves each hook to its newest tag that is at least seven days old and updates the commit and the comment together. It also passes the tag patterns in the `PREK_EXCLUDE_TAGS` variable of the `Makefile` as `--exclude-tag` options, so that a hook doesn't move to a pre-release tag such as `v4.0.0-alpha.8` or `10.0.0b4`. Don't run a plain `prek autoupdate`: it replaces the commits with tags and takes a pre-release when it is the newest tag.

### Dependabot

Dependabot opens a grouped pull request each month for each of:

- the GitHub Actions in the workflows;
- the Docker base image in the `Dockerfile` (patch releases of Python only);
- the dependencies that `pyproject.toml` names, which it updates together with `uv.lock` (the `uv` updates);
- the hooks in `.pre-commit-config.yaml`, where it updates the commit and the comment of each pin together (the `pre-commit` updates).

Each of these updates waits seven days before it takes a release, like `make update-deps`. Dependabot security updates don't wait.

Dependabot doesn't update these:

- A package that is only in `uv.lock`, and not named in `pyproject.toml`. It changes with `make update-deps` or with a Dependabot security update.
- `UV_VERSION` in the workflows and the uv image in the `Dockerfile`. A Dependabot pull request can raise the `uv` pin in `uv.lock`, or the version of the `uv-lock` hook, past the uv version that the workflows install. Nothing compares these versions, and the next `make update-deps` updates all of them.
