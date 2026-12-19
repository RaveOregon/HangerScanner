# Build from the repo root:  docker build -f deploy/Dockerfile -t hangar-small .
# Run:  docker run --rm -p 8787:8787 hangar-small
# Not built or run yet (host memory was tight when this was written).
FROM python:3.12-slim-bookworm

# libspatialindex: needed by rtree. libgomp1: OpenMP runtime for the numeric wheels.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libspatialindex-c6 libgomp1 \
 && rm -rf /var/lib/apt/lists/*

# UID 1000 also satisfies Hugging Face Spaces, which runs containers as that user.
RUN useradd -m -u 1000 app
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app

COPY deploy/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# Code and config only. .dockerignore drops outputs, experiments, tests and data/.
COPY --chown=app:app prototype/ /app/prototype/
# The hangar environment model is the one official asset the simulator loads
# (config paths.hangar_stl). The object STL (b787_10.stl) is NOT copied:
# the object comes only from the upload.
COPY --chown=app:app data/official/Hangar_model.stl /app/data/official/Hangar_model.stl

RUN mkdir -p /app/jobs && chown app:app /app/jobs
USER app

ENV SMALL_WEB_JOBS_DIR=/app/jobs \
    SMALL_WEB_TTL_S=86400 \
    SMALL_WEB_TIMEOUT_S=3600 \
    SMALL_WEB_MAX_BYTES=50000000 \
    PORT=8787
# SMALL_WEB_TOKEN is a secret: set it at run time, never here. Leave it unset
# for a public judge link.

EXPOSE 8787
# Shell form so ${PORT} is read. Fly and Render pass their own; Hugging Face needs 7860.
# One worker: app.py admits one job at a time and keeps job state in memory.
CMD uvicorn prototype.web.app:app --host 0.0.0.0 --port ${PORT} --workers 1
