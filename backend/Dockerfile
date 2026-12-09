FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY migrations ./migrations
COPY alembic.ini ./
COPY data ./data
RUN pip install --no-cache-dir .

RUN useradd --create-home appuser
USER appuser

EXPOSE 8000
# Hosts such as Render choose the port through $PORT. Pending migrations are applied first
# (a no-op when the schema is current), then the API starts.
CMD ["sh", "-c", "safeshift-ingest migrate && exec uvicorn safeshift.api.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
