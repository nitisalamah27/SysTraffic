# Stage 1: build frontend React + Vite
FROM node:20-bookworm-slim AS frontend-build
WORKDIR /frontend
COPY package.json ./
RUN npm install
COPY index.html vite.config.js ./
COPY src ./src
RUN npm run build

# Stage 2: backend FastAPI + CPU-only PyTorch/YOLO
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 libgl1 libgomp1 ffmpeg \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt ./requirements.txt
# CPU wheels keep the image smaller than a CUDA-enabled PyTorch installation.
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch torchvision \
    && pip install --no-cache-dir -r requirements.txt
RUN mkdir -p /app/video && python -c "import urllib.request; urllib.request.urlretrieve('https://github.com/nitisalamah27/SysTraffic/releases/download/v1.0/video_uji.mp4', '/app/video/video_uji.mp4')"
COPY backend/ ./
COPY --from=frontend-build /frontend/dist ./static
ENV FRONTEND_DIR=/app/static
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000}"]
