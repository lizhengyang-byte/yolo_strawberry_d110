"""Video upload processing: sampled-frame detection and aggregation."""

from __future__ import annotations

import logging
import math
import time
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path

import cv2

from .config import InferenceConfig, Settings, resolve_inference_config
from .detector import Detector
from .errors import ApiError, UnsupportedModelVersion
from .schemas import (
    VideoFrameResult,
    VideoGradeSummary,
    VideoInfo,
    VideoResult,
    VideoSummary,
    VideoTrackingSummary,
)
from .yield_forecast import YieldPredictor

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class VideoProcessor:
    """Runs detection on frames sampled from an uploaded video."""

    def __init__(self, settings: Settings, api_configs: dict[int, dict], detector: Detector) -> None:
        self.settings = settings
        self.api_configs = api_configs
        self.detector = detector
        self.yield_predictor = YieldPredictor(
            settings.phenology_path, estimation_mode=settings.estimation_mode
        )

    def process(
        self,
        file_path: str,
        *,
        trace_id: str | None,
        task_id: str,
        api_config_id: int,
        requested_version: str | None,
        sample_fps: float,
        max_frames: int,
        include_targets: bool,
        tracking: bool = True,
        mean_temp_c: float | None = None,
    ) -> VideoResult:
        started = time.perf_counter()

        try:
            cfg = resolve_inference_config(
                self.settings, self.api_configs, api_config_id, requested_version
            )
        except UnsupportedModelVersion as exc:
            return VideoResult(
                taskId=task_id,
                traceId=trace_id,
                modelVersion=requested_version or self.settings.model_version,
                resultStatus="FAILED",
                costMs=0,
                errorCode="UNSUPPORTED_MODEL_VERSION",
                errorMsg=str(exc),
                finishedAt=_now_iso(),
            )

        capture = cv2.VideoCapture(str(Path(file_path)))
        if not capture.isOpened():
            raise ApiError(400, "视频无法解码，请检查文件格式或编码")

        try:
            raw_fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
            total_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            if width <= 0 or height <= 0:
                raise ApiError(400, "无法读取视频分辨率，文件可能已损坏")

            if math.isfinite(raw_fps) and raw_fps > 0:
                step = max(1, int(round(raw_fps / sample_fps)))
                actual_sample_fps = round(raw_fps / step, 3)
            else:
                step = 1
                actual_sample_fps = float(sample_fps)

            # A tracked video owns the tracker for its whole duration.
            with (self.detector.video_track_lock if tracking else nullcontext()):
                if tracking:
                    self.detector.reset_tracker()
                frames = self._collect_frames(
                    capture,
                    cfg=cfg,
                    step=step,
                    raw_fps=raw_fps,
                    max_frames=max_frames,
                    tracking=tracking,
                )
        finally:
            capture.release()

        if not frames:
            raise ApiError(400, "视频中没有可读取的帧")

        processed = len(frames)
        # One pixel scale for the whole clip: a per-frame median on a few fruits
        # swings with the frame, and the clip's fruit counts share a scale.
        self._attach_clip_weights(frames)
        fruit_counts = [item.ripeCount + item.unripeCount for item in frames]
        harvest_frames = sum(1 for item in frames if item.ripeCount > 0)
        tracking_summary = self._tracking_summary(frames) if tracking else None
        # Forecast needs stable track IDs to count each fruit once.
        yield_forecast = self._yield_forecast(frames, mean_temp_c) if tracking else None
        summary = VideoSummary(
            processedFrames=processed,
            totalDetections=sum(item.targetCount for item in frames),
            ripeDetections=sum(item.ripeCount for item in frames),
            unripeDetections=sum(item.unripeCount for item in frames),
            stemDetections=sum(item.stemCount for item in frames),
            maxFruitsInFrame=max(fruit_counts),
            avgFruitsPerFrame=round(sum(fruit_counts) / processed, 2),
            fruitFrames=sum(1 for value in fruit_counts if value > 0),
            harvestFrames=harvest_frames,
            harvestRatio=round(harvest_frames / processed, 4),
            tracking=tracking_summary,
            grades=self._grade_summary(frames, tracking_summary),
            yieldForecast=yield_forecast,
        )

        if not include_targets:
            for item in frames:
                item.targets = None
        video = VideoInfo(
            width=width,
            height=height,
            fps=round(raw_fps, 3) if raw_fps > 0 else None,
            durationMs=(
                int(round(total_frames / raw_fps * 1000))
                if raw_fps > 0 and total_frames > 0
                else None
            ),
            totalFrames=total_frames if total_frames > 0 else None,
            processedFrames=processed,
            sampleFps=actual_sample_fps,
        )

        return VideoResult(
            taskId=task_id,
            traceId=trace_id,
            modelVersion=cfg.model_version,
            resultStatus="SUCCESS",
            costMs=int(round((time.perf_counter() - started) * 1000)),
            video=video,
            summary=summary,
            frames=frames,
            finishedAt=_now_iso(),
        )

    def _collect_frames(
        self,
        capture: cv2.VideoCapture,
        *,
        cfg: InferenceConfig,
        step: int,
        raw_fps: float,
        max_frames: int,
        tracking: bool,
    ) -> list[VideoFrameResult]:
        frames: list[VideoFrameResult] = []
        frame_index = 0
        while len(frames) < max_frames:
            ok, frame = capture.read()
            if not ok:
                break
            if frame_index % step == 0:
                output = (
                    self.detector.track_frame(frame, cfg)
                    if tracking
                    else self.detector.detect_frame(frame, cfg)
                )
                ripe = sum(1 for target in output.targets if target.targetCode == "RP")
                unripe = sum(1 for target in output.targets if target.targetCode == "UR")
                stem = sum(1 for target in output.targets if target.targetCode == "PD")
                frames.append(
                    VideoFrameResult(
                        frameIndex=frame_index,
                        timestampMs=(
                            int(round(frame_index / raw_fps * 1000)) if raw_fps > 0 else None
                        ),
                        targetCount=len(output.targets),
                        ripeCount=ripe,
                        unripeCount=unripe,
                        stemCount=stem,
                        targets=output.targets,
                    )
                )
            frame_index += 1
        return frames

    def _attach_clip_weights(self, frames: list[VideoFrameResult]) -> None:
        """按整段视频统一像素尺度重算估重。

        单帧里成熟果常常不足 3 个，逐帧取中位数既不稳又会让同一段视频里相邻
        帧的果重尺度跳变。这里把所有帧的成熟果框放在一起取一个中位数，重跑
        估重覆盖掉逐帧的结果。
        """
        all_targets = [target for item in frames for target in item.targets or []]
        if not all_targets:
            return
        reference, few_fruits = Detector.reference_width_px(all_targets)
        if reference is None:
            return
        scale_label = "median_fruit_width_few" if few_fruits else "median_fruit_width"
        for item in frames:
            if item.targets:
                self.detector.attach_weights(
                    item.targets,
                    reference_width_px=reference,
                    scale_label=scale_label,
                )

    def _grade_summary(
        self,
        frames: list[VideoFrameResult],
        tracking: VideoTrackingSummary | None,
    ) -> VideoGradeSummary:
        """赛题口径三档统计（青果/转色果/成熟果），按颜色分数切档。

        `unique*` 只在跟踪模式下有值：按 trackId 去重，取该果实观测到的最高
        成熟度所在的那一档。未跟踪时跨帧无法去重，`unique*` 留 0。
        """
        detections = {"青果": 0, "转色果": 0, "成熟果": 0}
        best_by_track: dict[int, tuple[float, str]] = {}

        for item in frames:
            for target in item.targets or []:
                grade = target.ripenessGrade
                score = target.ripenessScore
                if target.targetCode not in {"RP", "UR"} or grade is None or score is None:
                    continue
                detections[grade] = detections.get(grade, 0) + 1
                if tracking is None or target.trackId is None:
                    continue
                current = best_by_track.get(target.trackId)
                if current is None or score > current[0]:
                    best_by_track[target.trackId] = (score, grade)

        unique = {"青果": 0, "转色果": 0, "成熟果": 0}
        for _, grade in best_by_track.values():
            unique[grade] += 1

        return VideoGradeSummary(
            greenDetections=detections["青果"],
            turningDetections=detections["转色果"],
            ripeDetections=detections["成熟果"],
            uniqueGreen=unique["青果"],
            uniqueTurning=unique["转色果"],
            uniqueRipe=unique["成熟果"],
        )

    def _tracking_summary(self, frames: list[VideoFrameResult]) -> VideoTrackingSummary:
        by_code: dict[str, set[int]] = {}
        untracked = 0
        for item in frames:
            for target in item.targets or []:
                if target.trackId is None:
                    untracked += 1
                    continue
                by_code.setdefault(target.targetCode, set()).add(target.trackId)

        ripe = by_code.get("RP", set())
        unripe = by_code.get("UR", set())
        stems = by_code.get("PD", set())
        all_ids: set[int] = set()
        for ids in by_code.values():
            all_ids.update(ids)

        return VideoTrackingSummary(
            enabled=True,
            tracker="bytetrack",
            totalTracks=len(all_ids),
            uniqueFruits=len(ripe | unripe),
            uniqueRipe=len(ripe),
            uniqueUnripe=len(unripe),
            uniqueStems=len(stems),
            untrackedDetections=untracked,
        )

    def _yield_forecast(
        self, frames: list[VideoFrameResult], mean_temp_c: float | None
    ) -> dict:
        """按 trackId 汇总果实并预测短期产量。

        同一果实会在多帧出现，所以按 trackId 去重，取其观测到的**最高**成熟度
        作为当前状态（转色是单调过程，后续帧更接近当前实况）。重量取同一帧的
        估重与区间，保证总重的假设带与单果估重口径一致。
        """
        by_track: dict[int, dict] = {}
        for item in frames:
            for target in item.targets or []:
                if target.targetCode not in {"RP", "UR"}:
                    continue
                score = target.ripenessScore
                if score is None:
                    continue
                key = target.trackId
                if key is None:
                    # 无 trackId 时无法跨帧去重，逐一计入会让计数虚高
                    continue
                current = by_track.get(key)
                if current is None or score > current["ripeness"]:
                    by_track[key] = {
                        "ripeness": score,
                        "trackId": key,
                        "weightG": target.estimatedWeightG,
                        "weightLowerG": target.weightLowerG,
                        "weightUpperG": target.weightUpperG,
                    }

        prediction = self.yield_predictor.predict(
            list(by_track.values()), mean_temp_c=mean_temp_c
        )
        payload = prediction.to_dict()
        payload["trackedFruits"] = len(by_track)
        return payload
