"""Runtime configuration for the strawberry detection service."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path

from .errors import UnsupportedModelVersion

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
WEBTASK_DIR = PROJECT_ROOT / "webtask"


def _env_str(name: str, default: str) -> str:
    value = os.getenv(name)
    return default if value is None or value == "" else value


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _default_model_path() -> str:
    trained = PROJECT_ROOT / "run" / "v8n_strawberry_base" / "weights" / "best.pt"
    if trained.is_file():
        return str(trained)
    return str(PROJECT_ROOT / "yolov8n.pt")


@dataclass(frozen=True)
class Settings:
    """Settings resolved from environment variables at process start."""

    model_path: str
    model_version: str
    device: str
    imgsz: int
    conf: float
    iou: float
    max_det: int
    api_key: str | None
    platform_callback_url: str | None
    platform_token: str | None
    callback_retries: int
    callback_timeout: float
    callback_backoff: tuple[float, ...]
    max_concurrency: int
    max_video_mb: int
    pixel_weight_factor: float
    weight_confidence: float
    api_configs_file: str


@dataclass(frozen=True)
class InferenceConfig:
    """Per-request inference parameters, possibly overridden by apiConfigId."""

    imgsz: int
    conf: float
    iou: float
    max_det: int
    model_version: str


def load_settings() -> Settings:
    backoff_raw = _env_str("CALLBACK_BACKOFF", "1,5,30,120,600")
    try:
        backoff = tuple(float(item.strip()) for item in backoff_raw.split(",") if item.strip())
    except ValueError:
        backoff = (1.0, 5.0, 30.0, 120.0, 600.0)
    if not backoff:
        backoff = (1.0,)

    return Settings(
        model_path=_env_str("MODEL_PATH", _default_model_path()),
        model_version=_env_str("MODEL_VERSION", "yolov8n-v1.0.0"),
        device=_env_str("DEVICE", ""),
        imgsz=max(32, _env_int("IMGSZ", 640)),
        conf=min(1.0, max(0.0, _env_float("CONF", 0.25))),
        iou=min(1.0, max(0.0, _env_float("IOU", 0.45))),
        max_det=max(1, _env_int("MAX_DET", 300)),
        api_key=_env_str("API_KEY", "") or None,
        platform_callback_url=_env_str("PLATFORM_CALLBACK_URL", "") or None,
        platform_token=_env_str("PLATFORM_TOKEN", "") or None,
        callback_retries=max(0, _env_int("CALLBACK_RETRIES", 5)),
        callback_timeout=max(1.0, _env_float("CALLBACK_TIMEOUT", 10.0)),
        callback_backoff=backoff,
        max_concurrency=max(1, _env_int("MAX_CONCURRENCY", 2)),
        max_video_mb=max(1, _env_int("MAX_VIDEO_MB", 200)),
        pixel_weight_factor=max(0.0, _env_float("PIXEL_WEIGHT_FACTOR", 0.0)),
        weight_confidence=min(1.0, max(0.0, _env_float("WEIGHT_CONFIDENCE", 0.0))),
        api_configs_file=_env_str("API_CONFIGS_FILE", str(WEBTASK_DIR / "configs.json")),
    )


def load_api_configs(path: str) -> dict[int, dict]:
    """Load optional per-apiConfigId overrides from a JSON file.

    Missing or malformed files are treated as "use defaults".
    """
    config_path = Path(path)
    if not config_path.is_file():
        return {}
    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("顶层必须是对象")
        return {int(key): value for key, value in raw.items() if isinstance(value, dict)}
    except Exception as exc:  # noqa: BLE001 - configuration must never crash startup
        logger.warning("读取算法配置 %s 失败，使用默认参数: %s", config_path, exc)
        return {}


def resolve_inference_config(
    settings: Settings,
    api_configs: dict[int, dict],
    api_config_id: int,
    requested_version: str | None = None,
) -> InferenceConfig:
    override = api_configs.get(api_config_id, {})

    def pick(*keys: str, default):  # type: ignore[no-untyped-def]
        for key in keys:
            if key in override:
                return override[key]
        return default

    # The model version always reflects the weights actually loaded in this
    # process; apiConfigId may only tune inference parameters.
    cfg = InferenceConfig(
        imgsz=max(32, int(pick("imgsz", default=settings.imgsz))),
        conf=min(1.0, max(0.0, float(pick("conf", default=settings.conf)))),
        iou=min(1.0, max(0.0, float(pick("iou", default=settings.iou)))),
        max_det=max(1, int(pick("maxDet", "max_det", default=settings.max_det))),
        model_version=settings.model_version,
    )
    if requested_version and requested_version != cfg.model_version:
        raise UnsupportedModelVersion(
            f"请求的模型版本 {requested_version} 不可用，当前加载版本为 {cfg.model_version}"
        )
    return cfg
