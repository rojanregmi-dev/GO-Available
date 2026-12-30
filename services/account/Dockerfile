FROM python:3.10-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PORT=8000

WORKDIR /app

RUN useradd --create-home --shell /usr/sbin/nologin appuser

COPY requirements.txt .
RUN python -m pip install --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt

COPY --chown=appuser:appuser services/goa_runtime ./services/goa_runtime
COPY --chown=appuser:appuser services/account ./services/account

RUN mkdir -p /app/services/account/media/avatars \
    && chown -R appuser:appuser /app/services/account/media

USER appuser
WORKDIR /app/services/account

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=4s --start-period=15s --retries=3 \
    CMD ["python", "-m", "goa_runtime.healthcheck"]

ENV PYTHONPATH=/app/services
CMD ["sh", "-c", "exec python -m gunicorn config.wsgi:application --bind 0.0.0.0:\"$PORT\" --workers \"${WEB_CONCURRENCY:-2}\" --threads \"${GUNICORN_THREADS:-2}\" --graceful-timeout \"${GRACEFUL_TIMEOUT:-30}\""]
