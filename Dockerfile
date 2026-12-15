FROM python:3.11-slim

ARG GIT_SHA=unknown
ENV GIT_SHA=$GIT_SHA \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    LLM_CACHE_DIR=/app/data/llm_cache

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY policies ./policies
COPY sql ./sql
COPY scripts ./scripts
COPY templates ./templates
COPY data/llm_cache ./data/llm_cache
RUN pip install --no-cache-dir .

RUN useradd --create-home appuser
USER appuser

EXPOSE 8000
CMD uvicorn claimguard.api.app:app --host 0.0.0.0 --port ${PORT:-8000}
