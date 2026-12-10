
# --------------------------------------------------
# Stage 1: Download GitHub CLI
# --------------------------------------------------
    FROM python:3.12-slim-bookworm AS gh-downloader

    ARG GH_VERSION=2.106.1
    
    RUN apt-get update \
        && apt-get install -y --no-install-recommends \
            ca-certificates \
            curl \
            tar \
        && ARCH="$(dpkg --print-architecture)" \
        && case "$ARCH" in \
            amd64) GH_ARCH="amd64" ;; \
            arm64) GH_ARCH="arm64" ;; \
            *) echo "Unsupported architecture: $ARCH" && exit 1 ;; \
        esac \
        && curl -fsSL \
           "https://github.com/cli/cli/releases/download/v${GH_VERSION}/gh_${GH_VERSION}_linux_${GH_ARCH}.tar.gz" \
           -o /tmp/gh.tar.gz \
        && tar -xzf /tmp/gh.tar.gz -C /tmp \
        && mkdir -p /output \
        && install -m 0755 \
           "/tmp/gh_${GH_VERSION}_linux_${GH_ARCH}/bin/gh" \
           /output/gh \
        && rm -rf /var/lib/apt/lists/* /tmp/*
    
    
    # --------------------------------------------------
    # Stage 2: Application runtime
    # --------------------------------------------------
    FROM python:3.12-slim-bookworm
    
    ENV PYTHONDONTWRITEBYTECODE=1 \
        PYTHONUNBUFFERED=1 \
        PIP_NO_CACHE_DIR=1
    
    WORKDIR /app
    
    # Install only required runtime packages.
    RUN apt-get update \
        && apt-get install -y --no-install-recommends \
            git \
            ca-certificates \
        && rm -rf /var/lib/apt/lists/*
    
    # Copy standalone GitHub CLI from downloader stage.
    COPY --from=gh-downloader /output/gh /usr/local/bin/gh
    
    # Install Python dependencies.
    COPY requirements.txt .
    
    RUN pip install --no-cache-dir --no-compile -r requirements.txt
    
    # Create non-root application user.
    RUN groupadd --gid 10001 app \
        && useradd --uid 10001 --gid 10001 \
           --create-home --shell /usr/sbin/nologin app \
        && mkdir -p /app/workspaces \
        && chown -R app:app /app
    
    # Copy application source.
    COPY --chown=app:app . .
    
    USER app
    
    EXPOSE 8000
    
    # Application health check.
    HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
        CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1
    
    CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
    