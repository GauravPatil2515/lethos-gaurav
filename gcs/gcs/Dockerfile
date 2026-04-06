# ══════════════════════════════════════════════════════════════════════════
#  GCS — Ground Control Station
#  Multi-platform Docker image (linux/amd64, linux/arm64)
# ══════════════════════════════════════════════════════════════════════════

FROM python:3.12-slim AS base

# ── System deps ────────────────────────────────────────────────────────────
# libglib2.0-0 is needed by some pymavlink native extensions on ARM
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*

# ── Non-root user ─────────────────────────────────────────────────────────
RUN groupadd --gid 1001 gcs \
 && useradd  --uid 1001 --gid gcs --no-create-home gcs

# ── Python deps ───────────────────────────────────────────────────────────
WORKDIR /app

COPY requirements-docker.txt .
RUN pip install --no-cache-dir -r requirements-docker.txt

# ── App source ────────────────────────────────────────────────────────────
COPY --chown=gcs:gcs chatgen.py  .
COPY --chown=gcs:gcs main.py     .
COPY --chown=gcs:gcs static/     ./static/

USER gcs

# ── Runtime ───────────────────────────────────────────────────────────────
EXPOSE 8000

# Override SERIAL_DEVICE / SERIAL_BAUD / BROADCAST_HZ via env or compose.
# For SITL (no hardware): set SERIAL_DEVICE to udpin:0.0.0.0:14550
ENV SERIAL_DEVICE=/dev/ttyACM0
ENV SERIAL_BAUD=57600
ENV BROADCAST_HZ=20

# Use exec form so signals reach uvicorn directly
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
