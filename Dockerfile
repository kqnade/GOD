FROM ghcr.io/astral-sh/uv:0.13.13 AS uv
FROM python:3.15-slim

# Janome ships its dictionary as about 110 MB of Python source. Without
# bytecode in the image it is recompiled on every start, which costs
# roughly 450 MB of resident memory and a 1.2 GB peak. Compile at build time.
ENV UV_COMPILE_BYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

COPY --from=uv /uv /uvx /bin/
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project

COPY src ./src
RUN uv sync --locked --no-dev --no-editable

COPY corpus ./corpus

RUN mkdir -p /app/data
VOLUME ["/app/data"]

CMD ["god-bot"]
