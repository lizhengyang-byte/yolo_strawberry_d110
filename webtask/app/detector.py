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
from .ripeness import estimate_ripeness
from .schemas import BBox, Target
from .weight import WeightEstimator, area_from_bbox

logger = logging.getLogger(__name__)

CODE_BY_NAME = {"peduncle": "PD", "ripe": "RP", "unripe": "UR"}
NAME_BY_CODE = {"PD": "果梗", "RP": "成熟果", "UR": "未成熟果", "UNKNOWN": "未知目标"}

# Trackers need low-confidence detections for association; final targets are
# filtered back to the caller's configured confidence.
TRACKING_CONF = 0.1


def read_image(path: Path) -> np.ndarray:
    """Decode an image file into a BGR array.

    `cv2.imread` fails for any path containing non-ASCII characters when the
    process locale is a legacy codepage (e.g. cp936 on Chinese Windows): it
    encodes the `str` with the locale encoding, so the file is never found.
    Deployment paths here routinely contain Chinese, and a request carries an
    absolute `filePath`, so decoding goes through `np.fromfile` instead, which
    reads bytes and is unaffected.

    @raises ImageNotFoundError 文件不存在
    @raises ImageDecodeError 文件存在但无法解码
    """
    try:
        buffer = np.fromfile(str(path), dtype=np.uint8)
    except OSError as exc:
        raise ImageNotFoundError(f"图像文件不存在: {path}") from exc
    if buffer.size == 0:
        raise ImageDecodeError(f"图像文件为空: {path}")
    image = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    if image is None:
        raise ImageDecodeError(f"图像文件损坏，无法解码: {path}")
    return image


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
        self.weight_estimator = WeightEstimator(settings.weight_model_path)
        if not self.weight_estimator.available:
            logger.info("估重不可用: %s", self.weight_estimator.reason)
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
        # Decode here rather than handing the path to ultralytics: the model
        # needs the pixels anyway for ripeness/weight, and this keeps reading
        # Unicode-safe regardless of how ultralytics loads sources.
        image = read_image(path)
        return self._predict(image, cfg)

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
        # Ripeness and weight need the original pixels; only ndarray sources
        # carry them (every path in this service decodes before predicting).
        if isinstance(source, np.ndarray):
            self._enrich_targets(targets, source)
        cost_ms = int(round((time.perf_counter() - started) * 1000))
        return DetectionOutput(
            image_width=int(width),
            image_height=int(height),
            targets=targets,
            cost_ms=cost_ms,
        )

    def _enrich_targets(self, targets: list[Target], image: np.ndarray) -> None:
        """Attach ripeness and weight estimates to fruit targets, in place.

        Peduncles have no ripeness or weight. Weight is only filled when a
        calibration model and camera parameters are both present; otherwise
        `weightAvailable` is set to False and no number is invented.
        """
        for target in targets:
            if target.targetCode not in {"RP", "UR"}:
                continue

            bbox = (target.bbox.x, target.bbox.y, target.bbox.width, target.bbox.height)
            ripeness = estimate_ripeness(image, bbox)
            if ripeness is not None:
                target.ripeness = ripeness.stage
                target.ripenessScore = round(ripeness.ripeness, 3)
                target.redRatio = round(ripeness.red_ratio, 3)
                target.greenRatio = round(ripeness.green_ratio, 3)
                target.whiteRatio = round(ripeness.white_ratio, 3)

            target.weightAvailable = self.weight_estimator.available
            if not self.weight_estimator.available:
                continue

            # No segmentation model yet, so the fruit area comes from the
            # bounding box corrected by an ellipse fill factor.
            pixel_area = area_from_bbox(target.bbox.width, target.bbox.height)
            estimate = self.weight_estimator.estimate(
                pixel_area,
                ripeness=ripeness.ripeness if ripeness is not None else None,
                distance_m=self.settings.camera_distance_m,
            )
            if estimate is None:
                continue
            target.estimatedWeightG = estimate["estimatedWeightG"]
            target.weightLowerG = estimate["weightLowerG"]
            target.weightUpperG = estimate["weightUpperG"]
            target.areaCm2 = estimate["areaCm2"]
            target.weightConfidence = estimate["weightConfidence"]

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

            target = Target(
                targetCode=code,
                confidence=round(float(confidence), 4),
                bbox=BBox(x=x, y=y, width=box_width, height=box_height),
                className=class_name,
                targetName=NAME_BY_CODE.get(code, "未知目标"),
                pixelArea=box_width * box_height,
                trackId=int(track_id) if track_id is not None else None,
                ripeness="不涉及" if code == "PD" else None,
            )
            targets.append(target)

        return targets
