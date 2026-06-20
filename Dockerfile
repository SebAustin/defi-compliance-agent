# defi-compliance-agent — production image.
FROM python:3.12-slim AS base

# uv for reproducible, locked installs.
COPY --from=ghcr.io/astral-sh/uv:0.11.18 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Install dependencies first (cached layer), then the project.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .
RUN uv sync --frozen --no-dev

# Synthetic data is committed and deterministic; confirm it on build.
RUN uv run python -m defi_agent.data.generate_graph --verify

EXPOSE 8000
# create_app() builds the graph + in-memory rulebook index at startup.
CMD ["defi-agent"]
