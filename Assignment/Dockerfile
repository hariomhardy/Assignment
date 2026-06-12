# syntax=docker/dockerfile:1

########## builder: resolve & install dependencies ##########
FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /src
# Copy the minimum needed to build project metadata and install runtime deps.
COPY pyproject.toml ./
COPY app ./app
# Installs the project + its runtime dependencies into an isolated prefix we can
# copy wholesale into the slim runtime image.
RUN pip install --prefix=/install .

########## runtime: slim, non-root ##########
FROM python:3.12-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app

# Third-party packages built in the previous stage (no build toolchain shipped).
COPY --from=builder /install /usr/local

WORKDIR /app
# Run from source so schema.sql resolves next to the app package (database.py walks
# up from its own __file__). PYTHONPATH=/app makes this tree win over the copy that
# also landed in site-packages during the build.
COPY app ./app
COPY schema.sql ./schema.sql

# Drop root.
RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 8000

# Container liveness; orchestrators can additionally probe /health/ready for the DB.
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health').status==200 else 1)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
