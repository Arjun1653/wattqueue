FROM ghcr.io/astral-sh/uv:0.14.0 AS tooling
FROM python:3.12-slim
COPY --from=tooling /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --no-editable
ENTRYPOINT ["/app/.venv/bin/wattqueue"]
CMD ["demo"]

