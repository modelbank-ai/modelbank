FROM python:3.12-slim

LABEL org.opencontainers.image.title="ModelBank" \
      org.opencontainers.image.version="1.0.3" \
      org.opencontainers.image.description="ModelBank Engine & ModelBank Studio — Zero-dependency, crash-proof, 4-tier self-evolving LLM serving engine by ModelBank AI" \
      org.opencontainers.image.url="https://modelbank.ai" \
      org.opencontainers.image.source="https://github.com/modelbank-ai/modelbank" \
      org.opencontainers.image.licenses="Apache-2.0"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MODELBANK_HOST=0.0.0.0 \
    MODELBANK_PORT=8088 \
    MODELBANK_DATA_DIR=/data \
    MODELBANK_RAMDISK_DIR=/dev/shm/modelbank_hot_cache \
    MODELBANK_BACKEND_URL=http://127.0.0.1:8000 \
    MODELBANK_MODEL=ModelBank/ModelBank-MB1-Ultra \
    MODELBANK_MODE=silent_audited

WORKDIR /app

COPY pyproject.toml LICENSE README.md CHANGELOG.md ACKNOWLEDGMENTS.md ./
COPY modelbank ./modelbank
COPY assets ./assets

RUN pip install --no-cache-dir --no-deps . && mkdir -p /data

VOLUME ["/data"]
EXPOSE 8088

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD python3 -c "import os, urllib.request; port = os.environ.get('MODELBANK_PORT', '8088'); urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=3)" || exit 1

ENTRYPOINT ["sh", "-c", "exec modelbank serve --host \"$MODELBANK_HOST\" --port \"$MODELBANK_PORT\" --backend \"$MODELBANK_BACKEND_URL\" --backend-model \"$MODELBANK_MODEL\" --data-dir \"$MODELBANK_DATA_DIR\" --ramdisk-dir \"$MODELBANK_RAMDISK_DIR\" --mode \"$MODELBANK_MODE\""]
