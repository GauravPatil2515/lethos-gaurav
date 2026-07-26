# Node C — Absolute Localization with Google Coral TPU
#
# Multi-stage: install system deps → pip deps → copy code
# Base: Debian Bookworm (required for libedgetpu compatibility)

FROM debian:bookworm-slim AS base

# System dependencies — cached heavily
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-pip python3-dev \
    libgl1-mesa-glx libglib2.0-0 \
    curl gnupg ca-certificates \
    libusb-1.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Google Coral Edge TPU runtime
RUN echo "deb https://packages.cloud.google.com/apt coral-edgetpu-stable main" \
    > /etc/apt/sources.list.d/coral-edgetpu.list \
    && curl -fsSL https://packages.cloud.google.com/apt/doc/apt-key.gpg | apt-key add - \
    && apt-get update \
    && apt-get install -y --no-install-recommends libedgetpu1-std python3-pycoral \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Python dependencies (cached before code copy)
COPY node_c/requirements.txt .
RUN pip3 install --no-cache-dir --break-system-packages -r requirements.txt

# Copy application code
COPY node_c/localization.py .

# Copy geo_matching module for localization refinement
COPY geo_matching/ ./geo_matching/

# Create model directory (mount or copy models here)
RUN mkdir -p /models /data/satellite_db

ENV SATELLITE_DB_PATH=/data/satellite_db/
ENV MATCH_THRESHOLD=0.7
ENV ZMQ_PUB_PORT=5557
ENV CAMERA_INDEX=0
ENV MODEL_PATH=/models/mobilenet_v2_feature_quant_edgetpu.tflite
ENV MODEL_PATH_CPU=/models/mobilenet_v2_feature_quant.tflite

EXPOSE 5557

CMD ["python3", "-u", "localization.py"]
