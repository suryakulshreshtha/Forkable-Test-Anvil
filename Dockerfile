# One image, three jobs: the web app, the background worker, and (optionally) the
# demo shop. docker-compose.yml picks the job with each service's `command:`.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    ANVIL_DATA_DIR=/data \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

WORKDIR /app

# Dependencies first, so `docker build` only re-installs them when requirements change.
COPY requirements.txt requirements-postgres.txt ./
RUN pip install -r requirements.txt -r requirements-postgres.txt

# Chromium's system libraries need root and apt; the browser binary itself does not,
# and is installed after switching users below so the non-root user owns its cache.
# Playwright's bundled Node.js links libatomic.so.1, which the slim image leaves out,
# and install-deps runs that Node.js, so libatomic1 has to be there first.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 \
    && python -m playwright install-deps chromium \
    && rm -rf /var/lib/apt/lists/*

COPY . .
RUN chmod +x docker-entrypoint.sh

# Chromium's sandbox refuses to run as root in a container ("No usable sandbox!"), so
# the app runs as an ordinary user, which also means it cannot be root by mistake.
RUN useradd --create-home --uid 1000 --shell /bin/sh appuser \
    && mkdir -p /data /ms-playwright \
    && chown -R appuser:appuser /app /data /ms-playwright
USER appuser

RUN python -m playwright install chromium

VOLUME ["/data"]
EXPOSE 8000 8765

ENTRYPOINT ["./docker-entrypoint.sh"]
CMD ["web"]
