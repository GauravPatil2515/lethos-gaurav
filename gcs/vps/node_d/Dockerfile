FROM python:3.11-slim-bookworm

# System deps for rasterio (GDAL)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgdal-dev gdal-bin gcc g++ \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY elevation_server.py .

ENV DEM_PATH=/data/dem/
ENV ZMQ_PORT=5555

EXPOSE 5555

CMD ["python", "-u", "elevation_server.py"]
