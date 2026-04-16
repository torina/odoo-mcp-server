FROM python:3.11-slim AS base

WORKDIR /app

# Install uv for fast dependency resolution
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

COPY pyproject.toml README.md LICENSE ./
COPY src/ src/

RUN uv pip install --system --no-cache .

ENTRYPOINT ["mcp-odoo"]
CMD ["--transport", "streamable-http", "--host", "0.0.0.0", "--port", "8000"]

EXPOSE 8000
