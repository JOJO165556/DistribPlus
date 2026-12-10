FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN groupadd --system --gid 1001 app \
    && useradd --system --uid 1001 --gid app --home-dir /app app

COPY pyproject.toml README.md ./
COPY src ./src

RUN pip install .

COPY dbt ./dbt
COPY infra ./infra

RUN dbt --version \
    && chown -R app:app /app

USER app

CMD ["python", "-m", "src.orchestration"]
