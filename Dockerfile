# Multi-stage: dependencias (con hashes) -> imagen de ejecución (prod) -> dev (con herramientas).
FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1

FROM base AS deps-prod
COPY requirements.txt .
RUN python -m venv /opt/venv && /opt/venv/bin/pip install --require-hashes -r requirements.txt

FROM base AS deps-dev
COPY requirements-dev.txt .
RUN python -m venv /opt/venv && /opt/venv/bin/pip install --require-hashes -r requirements-dev.txt

FROM base AS runtime-base
ENV PATH="/opt/venv/bin:$PATH"
RUN useradd --uid 1000 --create-home --shell /usr/sbin/nologin app \
    && mkdir -p /app/staticfiles /app/data && chown -R app:app /app
WORKDIR /app
COPY --chown=app:app . /app
USER app
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3"]

FROM runtime-base AS prod
COPY --from=deps-prod /opt/venv /opt/venv

FROM runtime-base AS dev
COPY --from=deps-dev /opt/venv /opt/venv
