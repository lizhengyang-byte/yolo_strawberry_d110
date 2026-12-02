"""YOLO inference wrapper and domain mapping."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO

from .config import InferenceConfig, Settings
from .errors import ImageDecodeError, ImageNotFoundError, InferenceError
from .schemas import BBox, Target

logger = logging.getLogger(__name__)

CODE_BY_NAME = {"peduncle": "PD", "ripe": "RP", "unripe": "UR"}
NAME_BY_CODE = {"PD": "果梗", "RP": "成熟果", "UR": "未成熟果", "UNKNOWN": "未知目标"}
RIPENESS_BY_CODE = {"PD": "不涉及", "RP": "成熟", "UR": "未成熟"}

# Trackers need low-confidence detections for association; final targets are
# filtered back to the caller's configured confidence.
TRACKING_CONF = 0.1


@dataclass
class DetectionOutput:
    image_width: int
    image_height: int
    targets: list[Target]
    cost_ms: int


def resolve_device(device: str) -> str:
    if device:
        return device
    try:
        import torch

        return "0" if torch.cuda.is_available() else "cpu"
    except Exception:  # noqa: BLE001 - torch should always exist next to ultralytics
        return "cpu"


class Detector:
    """Single model instance shared by all requests.

    ultralytics inference is synchronous and not guaranteed to be re-entrant, so
    calls are serialized with a lock; endpoints call this from a worker thread.
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.device = resolve_device(settings.device)
        self._lock = threading.Lock()
        # A whole tracked video must own the tracker; concurrent videos would
        # otherwise interleave track IDs.
        self.video_track_lock = threading.Lock()
        self.model = YOLO(settings.model_path)
        self.track_model: YOLO | None = None
        self._warmup()

    def _warmup(self) -> None:
        try:
            dummy = np.zeros((64, 64, 3), dtype=np.uint8)
            self.model.predict(dummy, imgsz=64, verbose=False, device=self.device)
        except Exception:  # noqa: BLE001 - warmup failure should not block startup
            logger.warning("模型预热失败，首次推理可能较慢", exc_info=True)

    def detect(self, file_path: str, cfg: InferenceConfig) -> DetectionOutput:
        path = Path(file_path)
        if not path.is_file():
            raise ImageNotFoundError(f"图像文件不存在: {file_path}")
        return self._predict(str(path), cfg)

    def detect_frame(self, frame: np.ndarray, cfg: InferenceConfig) -> DetectionOutput:
        """Run inference on an OpenCV BGR frame (used by the video endpoint)."""
        return self._predict(frame, cfg)

    def track_frame(self, frame: np.ndarray, cfg: InferenceConfig) -> DetectionOutput:
        """Run ByteTrack tracking on a frame, attaching stable track IDs."""
        return self._predict(frame, cfg, track=True)

    def reset_tracker(self) -> None:
        """Clear tracker state before processing a new video."""
        predictor = getattr(self.track_model, "predictor", None) if self.track_model else None
        for tracker in getattr(predictor, "trackers", None) or []:
            tracker.reset()

    def _get_track_model(self) -> YOLO:
        # Dedicated instance so tracking state never leaks into predict().
        if self.track_model is None:
            self.track_model = YOLO(self.settings.model_path)
        return self.track_model

    def _predict(
        self,
        source,  # type: ignore[no-untyped-def]
        cfg: InferenceConfig,
        *,
        track: bool = False,
    ) -> DetectionOutput:
        started = time.perf_counter()
        with self._lock:
            try:
                if track:
                    results = self._get_track_model().track(
                        source=source,
                        imgsz=cfg.imgsz,
                        conf=min(cfg.conf, TRACKING_CONF),
                        iou=cfg.iou,
                        max_det=cfg.max_det,
                        device=self.device,
                        persist=True,
                        tracker="bytetrack.yaml",
                        verbose=False,
                    )
                else:
                    results = self.model.predict(
                        source=source,
                        imgsz=cfg.imgsz,
                        conf=cfg.conf,
                        iou=cfg.iou,
                        max_det=cfg.max_det,
                        device=self.device,
                        verbose=False,
                    )
            except (FileNotFoundError, IsADirectoryError) as exc:
                raise ImageNotFoundError(str(exc)) from exc
            except (cv2.error, OSError) as exc:
                raise ImageDecodeError(str(exc)) from exc
            except Exception as exc:  # noqa: BLE001
                raise InferenceError(str(exc)) from exc

        if not results:
            raise InferenceError("模型未返回结果")

        result = results[0]
        height, width = result.orig_shape
        targets = self._to_targets(
            result,
            int(width),
            int(height),
            min_conf=cfg.conf if track else None,
        )
        cost_ms = int(round((time.perf_counter() - started) * 1000))
        return DetectionOutput(
            image_width=int(width),
            image_height=int(height),
            targets=targets,
            cost_ms=cost_ms,
        )

    def _to_targets(  # type: ignore[no-untyped-def]
        self,
        result,
        width: int,
        height: int,
        min_conf: float | None = None,
    ) -> list[Target]:
        boxes = result.boxes
        if boxes is None or len(boxes) == 0:
            return []

        names = result.names
        xyxy = boxes.xyxy.detach().cpu().numpy()
        confs = boxes.conf.detach().cpu().numpy()
        classes = boxes.cls.detach().cpu().numpy().astype(int)
        track_ids = getattr(boxes, "id", None)
        if track_ids is not None:
            track_ids = track_ids.detach().cpu().numpy().astype(int)
        else:
            track_ids = [None] * len(boxes)

        targets: list[Target] = []
        for (x1, y1, x2, y2), confidence, class_id, track_id in zip(
            xyxy, confs, classes, track_ids
        ):
            if min_conf is not None and float(confidence) < min_conf:
                continue
            class_name = (
                names.get(int(class_id), f"class_{class_id}")
                if isinstance(names, dict)
                else str(names[int(class_id)])
            )
            code = CODE_BY_NAME.get(class_name, "UNKNOWN")

            x = max(0, min(int(round(float(x1))), width - 1))
            y = max(0, min(int(round(float(y1))), height - 1))
            x_end = max(x + 1, min(int(round(float(x2))), width))
            y_end = max(y + 1, min(int(round(float(y2))), height))
            box_width = x_end - x
            box_height = y_end - y
            pixel_area = box_width * box_height

            target = Target(
                targetCode=code,
                confidence=round(float(confidence), 4),
                bbox=BBox(x=x, y=y, width=box_width, height=box_height),
                className=class_name,
                targetName=NAME_BY_CODE.get(code, "未知目标"),
                ripeness=RIPENESS_BY_CODE.get(code),
                pixelArea=pixel_area,
                trackId=int(track_id) if track_id is not None else None,
            )
            if code in {"RP", "UR"} and self.settings.pixel_weight_factor > 0:
                target.estimatedWeightG = round(pixel_area * self.settings.pixel_weight_factor, 2)
                if self.settings.weight_confidence > 0:
                    target.weightConfidence = self.settings.weight_confidence
            targets.append(target)

        return targets
