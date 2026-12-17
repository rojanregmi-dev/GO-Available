FROM python:3.10-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PORT=8000

WORKDIR /app

RUN useradd --create-home --shell /usr/sbin/nologin appuser

COPY requirements.txt .
RUN python -m pip install --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt

COPY --chown=appuser:appuser services/messaging ./services/messaging

USER appuser
WORKDIR /app/services/messaging

EXPOSE 8000

CMD ["sh", "-c", "exec python -m uvicorn config.asgi:application --host 0.0.0.0 --port ${PORT} --ws-max-size 16384"]
