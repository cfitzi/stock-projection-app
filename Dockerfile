# syntax=docker/dockerfile:1
#
# One image: the FastAPI process serves the JSON API under /api and the built
# React bundle on every other path (docs/adr/0001). Build from the repo root:
#   docker build -t app .
#
# The two Python stages must share a base image: the virtual environment
# records the interpreter path, so it only runs where that path exists.
ARG PYTHON_IMAGE=python:3.14-slim-trixie
ARG NODE_IMAGE=node:24-alpine

# ---- frontend: compile the React app to static files --------------------
FROM ${NODE_IMAGE} AS frontend-build
WORKDIR /frontend
# Manifests first: the dependency layer is reused until they change.
COPY frontend/package.json frontend/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm \
    npm ci
COPY frontend/ ./
RUN npm run build

# ---- backend: resolve the locked dependencies into a virtualenv ---------
FROM ${PYTHON_IMAGE} AS backend-build
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /bin/uv
# Bytecode is compiled at build time (faster cold start, read-only rootfs);
# copy mode because the cache mount lives on another filesystem; never let
# uv download an interpreter that the runtime stage would not have.
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_DEV=1 \
    UV_PYTHON_DOWNLOADS=0
WORKDIR /app
# Dependencies first, without the project: this layer is reused until the
# lockfile changes, however often the source does.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=backend/uv.lock,target=uv.lock \
    --mount=type=bind,source=backend/pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project
COPY backend/pyproject.toml backend/uv.lock ./
COPY backend/src ./src
# Non-editable: the package is copied into the virtualenv, so the runtime
# stage needs nothing but /app/.venv.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-editable

# ---- runtime: interpreter + virtualenv + static files, nothing else -----
FROM ${PYTHON_IMAGE} AS runtime
RUN groupadd --system --gid 999 app \
    && useradd --system --gid 999 --uid 999 --no-create-home app
COPY --from=backend-build /app/.venv /app/.venv
COPY --from=frontend-build /frontend/dist /app/static

# The image tag or commit that built this image; shown by /api/v1/health.
ARG APP_VERSION=0.0.0-dev
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    APP_STATIC_DIR=/app/static \
    APP_VERSION=${APP_VERSION}

# Files stay owned by root and the process runs unprivileged, so a
# compromised process cannot rewrite the code it is running.
USER app
WORKDIR /app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=2)"]
# One process per container: scale by adding replicas, not worker processes.
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
