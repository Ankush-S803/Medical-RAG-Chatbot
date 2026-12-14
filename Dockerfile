# MediBot backend. The embedding model and the FAISS index are built into the
# image, so the container starts fast and needs no Hugging Face access at runtime.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MODEL_CACHE_DIR=/app/.models \
    HF_HUB_DISABLE_TELEMETRY=1

WORKDIR /app

COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt

COPY backend/ backend/
COPY data/ data/
COPY create_memory_for_llm.py .

# Download BGE-small (ONNX) and build the index at build time.
RUN python create_memory_for_llm.py \
    && useradd --create-home medibot \
    && chown -R medibot /app
USER medibot

WORKDIR /app/backend
EXPOSE 8000
# Render sets $PORT; one worker keeps memory within a 512 MB instance.
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
