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


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_mode(name: str, default: str) -> str:
    value = _env_str(name, default).strip().lower()
    return value if value in {"auto", "empirical", "off"} else default


def _default_model_path() -> str:
    """默认权重：优先用无泄漏划分训练出的 v8s，其次旧 v8n，最后原始预训练。

    v8s 在 test 集上（98 张，conf=0.25）：P=0.687 R=0.679 F1=0.683，
    旧 v8n 为 P=0.183 R=0.380 F1=0.247。默认置信度阈值保持 0.25。
    """
    for candidate in (
        PROJECT_ROOT / "run" / "v8s_strawberry" / "weights" / "best.pt",
        PROJECT_ROOT / "run" / "v8n_strawberry_base" / "weights" / "best.pt",
    ):
        if candidate.is_file():
            return str(candidate)
    return str(PROJECT_ROOT / "yolov8n.pt")


def _default_model_version() -> str:
    """版本号跟随实际加载的权重，避免响应里报出与权重不符的版本。

    版本号是接口契约的一部分（`modelVersion` 会回传给平台并落库），因此
    必须与 `model_path` 保持一致；用 MODEL_PATH 显式指定其它权重时需同时
    设置 MODEL_VERSION。
    """
    stem = Path(_default_model_path()).parents[1].name
    if stem == "v8s_strawberry":
        return "yolov8s-v2.0.0"
    if stem == "v8n_strawberry_base":
        return "yolov8n-v1.0.0"
    return "yolov8n-pretrained"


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
    weight_model_path: str
    camera_distance_m: float | None
    phenology_path: str
    forecast_dir: str
    api_configs_file: str
    estimation_mode: str
    """`auto` 有标定用标定、否则用文献经验系数；`empirical` 强制经验系数；
    `off` 恢复"未标定就拒绝出数"。系数与出处见 `webtask/app/empirical.py`。"""

    camera_focal_px: float | None
    """相机内参 fx（像素）。给定后经验估重按相机尺度换算，不再自标定。"""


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
        model_version=_env_str("MODEL_VERSION", _default_model_version()),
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
        weight_model_path=_env_str(
            "WEIGHT_MODEL_PATH", str(PROJECT_ROOT / "models" / "weight_model.json")
        ),
        # Per-observation camera distance; None falls back to the distance
        # recorded in the calibration file.
        camera_distance_m=_env_float("CAMERA_DISTANCE_M", 0.0) or None,
        phenology_path=_env_str(
            "PHENOLOGY_PATH", str(PROJECT_ROOT / "models" / "phenology.json")
        ),
        forecast_dir=_env_str(
            "FORECAST_DIR", str(PROJECT_ROOT / "models" / "forecast")
        ),
        api_configs_file=_env_str("API_CONFIGS_FILE", str(WEBTASK_DIR / "configs.json")),
        estimation_mode=_env_mode("ESTIMATION_MODE", "auto"),
        camera_focal_px=_env_float("CAMERA_FOCAL_PX", 0.0) or None,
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
