# syntax=docker/dockerfile:1

# ---------- Stage 1: install dependencies ----------
# Build tools and pip caches stay in this stage and never reach the final image.
FROM python:3.13-slim AS builder

WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ---------- Stage 2: the runtime image ----------
FROM python:3.13-slim AS runtime

ARG APP_VERSION=dev
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_VERSION=${APP_VERSION}

LABEL org.opencontainers.image.title="tasks-api" \
      org.opencontainers.image.description="Tasks API: Flask + PostgreSQL, production-style container" \
      org.opencontainers.image.version="${APP_VERSION}"

# A dedicated user with no login shell and no home directory.
# pip is removed: the running app never installs anything, and pip's bundled
# libraries were the only Python findings in the Trivy scan.
RUN groupadd --system --gid 10001 app \
 && useradd --system --no-log-init --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app \
 && python -m pip uninstall --yes pip

COPY --from=builder /install /usr/local

WORKDIR /app
COPY --chown=root:root app.py gunicorn.conf.py ./

# Never run as root
USER 10001:10001

EXPOSE 8000

# Docker marks the container unhealthy if this fails 3 times in a row
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status == 200 else 1)"]

# Exec form: gunicorn is PID 1 and receives SIGTERM directly for a graceful shutdown
CMD ["gunicorn", "--config", "gunicorn.conf.py", "app:create_app()"]
