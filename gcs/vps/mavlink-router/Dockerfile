FROM debian:bookworm-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    git meson ninja-build gcc g++ pkg-config \
    python3 python3-pip \
    systemd \
    && rm -rf /var/lib/apt/lists/*

# Build mavlink-router from source (ARM64 compatible)
RUN git clone --depth 1 https://github.com/mavlink-router/mavlink-router.git /tmp/mavlink-router \
    && cd /tmp/mavlink-router \
    && git submodule update --init --recursive \
    && meson setup build . \
    && ninja -C build \
    && ninja -C build install \
    && rm -rf /tmp/mavlink-router

RUN mkdir -p /var/log/mavlink-router /etc/mavlink-router

COPY main.conf /etc/mavlink-router/main.conf

CMD ["mavlink-routerd", "-c", "/etc/mavlink-router/main.conf"]
