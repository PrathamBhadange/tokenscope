# TokenScope Dockerfile
# Multi-stage build for minimal production image

# Build stage
FROM python:3.11-slim AS builder

WORKDIR /app

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Copy project files
COPY pyproject.toml README.md LICENSE ./
COPY tokenscope ./tokenscope

# Build wheel
RUN pip install --no-cache-dir --upgrade pip setuptools wheel \
    && pip wheel --no-cache-dir --wheel-dir /app/wheels .

# Runtime stage
FROM python:3.11-slim

WORKDIR /app

# Create non-root user
RUN groupadd -r tokenscope && useradd -r -g tokenscope tokenscope

# Install runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Copy wheels from builder and install
COPY --from=builder /app/wheels /app/wheels
RUN pip install --no-cache-dir /app/wheels/tokenscope*.whl \
    && rm -rf /app/wheels

# Create directories for data and config
RUN mkdir -p /data /home/tokenscope/.config/tokenscope \
    && chown -R tokenscope:tokenscope /data /home/tokenscope

# Switch to non-root user
USER tokenscope

# Default config location
ENV TOKENSCOPE_CONFIG_PATH=/home/tokenscope/.config/tokenscope/config.yaml

# Default storage location
ENV TOKENSCOPE_STORAGE_PATH=/data/history.db

# Entry point
ENTRYPOINT ["tokenscope"]

# Default command shows help
CMD ["--help"]