FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple \
    PIP_EXTRA_INDEX_URL=https://download.pytorch.org/whl/cpu

WORKDIR /app

# ultralytics/cv2 runtime libs (libGL, libglib) for headless opencv
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# torch CPU wheels first (smaller, no CUDA needed in container)
RUN pip install --no-cache-dir torch==2.6.0 torchvision==0.21.0 --index-url https://download.pytorch.org/whl/cpu

RUN pip install --no-cache-dir ultralytics==8.4.202 opencv-python-headless numpy pyyaml pillow

COPY webtask/requirements.txt webtask/requirements.txt
RUN pip install --no-cache-dir -r webtask/requirements.txt

COPY . .

ENV MODEL_PATH=/app/run/v8s_strawberry/weights/best.pt \
    MODEL_VERSION=yolov8s-v2.0.0 \
    DEVICE=cpu \
    PHENOLOGY_PATH=/app/models/phenology.json \
    WEIGHT_MODEL_PATH=/app/models/weight_model.json \
    API_CONFIGS_FILE=/app/webtask/configs.json

EXPOSE 8000

# single process only: model instance + in-memory state live in-process
CMD ["python", "-m", "uvicorn", "webtask.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
