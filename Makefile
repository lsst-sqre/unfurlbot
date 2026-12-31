.PHONY: help
help:
	@echo "Make targets for unfurlbot"
	@echo "make init - Set up dev environment"
	@echo "make run - Start a local development instance"
	@echo "make update - Update pinned dependencies and run make init"
	@echo "make update-deps - Update pinned dependencies"
	@echo "make update-uv UV_VERSION=<version> - Update uv version in all config files"
	@echo "make lint - Lint the code with prek"
	@echo "make typing - Run mypy"
	@echo "make test - Run the test suite (requires Docker for Kafka)"

.PHONY: init
init:
	uv sync --frozen --all-groups
	uv run --only-group=lint prek install

.PHONY: run
run:
	uv run uvicorn unfurlbot.main:app --reload

.PHONY: update
update: update-deps init

# Tag patterns for pre-releases, such as v4.0.0-alpha.8, 10.0.0b4, 1.0rc1 and
# 1.0.dev1. "make update-deps" does not move a prek hook to a tag that
# matches one of these patterns.
PREK_EXCLUDE_TAGS = '*-{alpha,beta,rc}*' '*[0-9]{a,b,rc}[0-9]*' '*.dev[0-9]*'

# Updates every package in uv.lock to its newest release, and every prek hook
# to its newest tag that is at least seven days old. The hooks wait seven
# days, like the Dependabot updates in .github/dependabot.yml. The packages
# in uv.lock do not wait.
#
# "--freeze" keeps each prek hook pinned to a commit in
# .pre-commit-config.yaml. Without it, "prek autoupdate" replaces the commits
# with tags.
#
# The "--exclude-tag" options keep the hooks off pre-release tags. Without
# them, "prek autoupdate" takes a pre-release when it is the newest tag.
.PHONY: update-deps
update-deps:
	uv lock --upgrade
	uv run --only-group=lint prek autoupdate --freeze --cooldown-days 7 \
	    $(foreach tag,$(PREK_EXCLUDE_TAGS),--exclude-tag $(tag))
	./scripts/update-uv-version.sh

.PHONY: update-uv
update-uv:
	./scripts/update-uv-version.sh $(UV_VERSION)

.PHONY: lint
lint:
	uv run --only-group=lint prek run --all-files

.PHONY: typing
typing:
	uv run --only-group=nox nox -s typing

.PHONY: test
test:
	uv run --only-group=nox nox -s test
