FROM python:3.11-slim

WORKDIR /app

# Minimal system deps (curl useful for healthchecks)
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

# Environment (split lines to avoid Windows CRLF issues)
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1
ENV PYTHONPATH=/app

# Python deps
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt \
 && pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch

# (Optional) prefetch the SBERT model to speed first request
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')"

# App code
COPY . /app

# Expose ports (compose maps them)
EXPOSE 8000 8501

# Default command (compose overrides to run alembic then uvicorn)
CMD ["uvicorn", "backend.src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
