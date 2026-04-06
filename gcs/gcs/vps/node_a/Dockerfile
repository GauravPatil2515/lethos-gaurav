# Node A — Rust MAVLink Bridge
# Multi-stage build: compile on Rust, deploy on slim Debian
# Target: ARM64 (Raspberry Pi 5)

# ── Stage 1: Build ─────────────────────────────────────────
FROM rust:1.75-slim-bookworm AS builder

# Cache system deps layer
RUN apt-get update && apt-get install -y --no-install-recommends \
    pkg-config libzmq3-dev cmake gcc-aarch64-linux-gnu \
    libc6-dev-arm64-cross \
    && rm -rf /var/lib/apt/lists/*

# Add ARM64 target
RUN rustup target add aarch64-unknown-linux-gnu

WORKDIR /app

# Cache Cargo dependencies (copy manifests first)
COPY Cargo.toml Cargo.lock* ./
RUN mkdir -p src && echo 'fn main() {}' > src/main.rs
RUN cargo build --release --target aarch64-unknown-linux-gnu 2>/dev/null || true

# Now copy real source and build
COPY src/ src/
RUN cargo build --release --target aarch64-unknown-linux-gnu

# ── Stage 2: Runtime ───────────────────────────────────────
FROM debian:bookworm-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    libzmq5 ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /app/target/aarch64-unknown-linux-gnu/release/vps-node-a /usr/local/bin/node-a

ENV NODE_B_ADDR=tcp://127.0.0.1:5556
ENV NODE_C_ADDR=tcp://127.0.0.1:5557
ENV MAVLINK_OUT_ADDR=127.0.0.1:14551
ENV PUBLISH_HZ=30
ENV HOME_LAT=0.0
ENV HOME_LON=0.0
ENV RUST_LOG=info

CMD ["node-a"]
