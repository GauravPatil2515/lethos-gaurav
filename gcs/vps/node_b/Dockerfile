FROM python:3.11-slim-bookworm

# OpenCV system deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1-mesa-glx libglib2.0-0 libsm6 libxext6 libxrender1 \
    v4l-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY optical_flow.py .

ENV CAMERA_INDEX=0
ENV FOCAL_LENGTH_PX=800
ENV NODE_D_ADDR=tcp://node_d:5555
ENV ZMQ_PUB_PORT=5556
ENV TARGET_FPS=30

EXPOSE 5556

CMD ["python", "-u", "optical_flow.py"]
