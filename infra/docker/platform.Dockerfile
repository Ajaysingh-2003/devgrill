# One image for the Python side of DevGrill: the API, the worker and the gateway (and the
# one-shot migrate/seed job). Each compose service picks its command. Built from the repo root:
#   docker build -f infra/docker/platform.Dockerfile -t devgrill/platform:local .
# No dev dependencies, no auto-reload, bytecode compiled at build time. The extras are
# OpenTelemetry (traces to the observability service) and Sentry (off unless SENTRY_DSN).

FROM ghcr.io/astral-sh/uv:0.13.0 AS uv
# The Docker CLI and BuildKit: the worker builds each drill's images (devgrill/sandbox/images.py).
FROM docker:29.9.2-cli AS docker

FROM python:3.14-slim AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
# Dependencies first (a layer that changes only with the lockfile), then the workspace itself.
COPY pyproject.toml uv.lock ./
COPY packages/py-core/pyproject.toml packages/py-core/
COPY packages/py-content/pyproject.toml packages/py-content/
COPY apps/api/pyproject.toml apps/api/
COPY apps/worker/pyproject.toml apps/worker/
COPY apps/gateway/pyproject.toml apps/gateway/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --all-packages --all-extras --no-install-workspace
COPY packages/py-core packages/py-core
COPY packages/py-content packages/py-content
COPY apps/api apps/api
COPY apps/worker apps/worker
COPY apps/gateway apps/gateway
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --all-packages --all-extras --no-editable

FROM python:3.14-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH=/app/.venv/bin:$PATH \
    DEVGRILL_ENV=prod LOG_FORMAT=json
WORKDIR /app
# Security updates for the base, and git: seeding checks that every drill's patches apply
# (`git apply --check`). The base image's own pip goes: the app runs from its venv, and pip's
# vendored copies (urllib3, msgpack) are what the image scan flags otherwise.
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && (python -m pip uninstall -y pip setuptools wheel || true)
COPY --from=build /app/.venv /app/.venv
COPY --from=docker /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker /usr/local/libexec/docker/cli-plugins/docker-buildx /usr/local/libexec/docker/cli-plugins/docker-buildx
# What runs from the checkout at run time: migrations, scenario content, the probe's build.
COPY apps/api/alembic.ini apps/api/alembic.ini
COPY apps/api/migrations apps/api/migrations
COPY content content
COPY infra/sandbox infra/sandbox
# The API runs as this user; the worker and gateway drive Docker, so compose runs them as root
# with the Docker socket (the platform's own containers only, never a sandbox: ADR 020).
RUN useradd --system --uid 10001 --home /nonexistent devgrill
USER devgrill
EXPOSE 8000 8100
CMD ["python", "-m", "devgrill_api"]
