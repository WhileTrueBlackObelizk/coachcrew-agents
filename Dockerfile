FROM python:3.12-slim

# uv binary from the official image (pinned by the lock file, not by this tag)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1 \
    LLM_PROVIDER=fake

WORKDIR /app

# Run as a non-root user; the run reports go to /app/runs
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /app/runs \
    && chown app:app /app/runs

COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src ./src
RUN uv sync --locked --no-dev

USER app

EXPOSE 8000

CMD ["uv", "run", "--no-dev", "uvicorn", "coachcrew.api:app", "--host", "0.0.0.0", "--port", "8000"]
