"""Business logic for single and batch detection."""

from __future__ import annotations

import asyncio
import logging
import tempfile
from datetime import datetime
from pathlib import Path

from fastapi import UploadFile

from .callback import CallbackClient
from .config import InferenceConfig, Settings, resolve_inference_config
from .detector import DetectionOutput, Detector
from .empirical import ESTIMATE_NOTE
from .errors import (
    ApiError,
    ImageDecodeError,
    ImageNotFoundError,
    InferenceError,
    UnsupportedModelVersion,
)
from .schemas import (
    BatchRequest,
    BatchTask,
    DetectCallback,
    ImageResult,
    SingleRequest,
    VideoResult,
)
from .store import Store
from .video import VideoProcessor

ALLOWED_VIDEO_SUFFIXES = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v"}

logger = logging.getLogger(__name__)

SINGLE_TIMEOUT_SECONDS = 30.0


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class DetectionService:
    def __init__(
        self,
        settings: Settings,
        api_configs: dict[int, dict],
        detector: Detector,
        store: Store,
        callback: CallbackClient,
    ) -> None:
        self.settings = settings
        self.api_configs = api_configs
        self.detector = detector
        self.store = store
        self.callback = callback
        self.video_processor = VideoProcessor(settings, api_configs, detector)
        self._background: set[asyncio.Task] = set()

    async def single(self, request: SingleRequest) -> ImageResult:
        if not Path(request.filePath).is_file():
            # Request-level error per the interface document.
            raise ApiError(404, f"图像文件不存在: {request.filePath}")
        try:
            return await asyncio.wait_for(
                self._run_one(
                    task_id=request.taskId,
                    image_id=request.imageId,
                    image_name=request.imageName,
                    file_path=request.filePath,
                    api_config_id=request.apiConfigId,
                    requested_version=request.modelVersion,
                ),
                timeout=SINGLE_TIMEOUT_SECONDS,
            )
        except TimeoutError as exc:
            raise ApiError(504, "同步识别超时（30 秒），建议改用批量接口") from exc

    async def video(
        self,
        *,
        upload: UploadFile,
        trace_id: str,
        task_id: str,
        api_config_id: int,
        sample_fps: float,
        max_frames: int,
        include_targets: bool,
        tracking: bool,
        model_version: str | None,
        max_bytes: int,
        mean_temp_c: float | None = None,
    ) -> VideoResult:
        suffix = Path(upload.filename or "").suffix.lower()
        if suffix not in ALLOWED_VIDEO_SUFFIXES:
            allowed = "/".join(sorted(item.lstrip(".") for item in ALLOWED_VIDEO_SUFFIXES))
            raise ApiError(400, f"不支持的视频格式: {suffix or '未知'}，支持 {allowed}")

        tmp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as handle:
                tmp_path = handle.name
                size = 0
                while True:
                    chunk = await upload.read(1024 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > max_bytes:
                        raise ApiError(
                            413, f"视频文件超过大小上限 {max_bytes // (1024 * 1024)} MB"
                        )
                    handle.write(chunk)

            if size == 0:
                raise ApiError(400, "上传的视频为空")

            result = await asyncio.to_thread(
                self.video_processor.process,
                tmp_path,
                trace_id=trace_id,
                task_id=task_id,
                api_config_id=api_config_id,
                requested_version=model_version,
                sample_fps=sample_fps,
                max_frames=max_frames,
                include_targets=include_targets,
                tracking=tracking,
                mean_temp_c=mean_temp_c,
            )
        finally:
            await upload.close()
            if tmp_path:
                Path(tmp_path).unlink(missing_ok=True)

        await self.store.put_result(task_id, result.model_dump(exclude_none=True))
        return result

    async def batch(self, request: BatchRequest) -> None:
        conflict = await self.store.begin_batch(request.batchId)
        if conflict == "processing":
            raise ApiError(409, "批次正在处理中，请勿重复提交")
        if conflict == "completed":
            raise ApiError(409, "批次已完成，如需重跑请使用新的 batchId")

        task = asyncio.create_task(self._process_batch(request))
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def _process_batch(self, request: BatchRequest) -> None:
        concurrency = min(
            request.concurrency or self.settings.max_concurrency,
            self.settings.max_concurrency,
        )
        semaphore = asyncio.Semaphore(max(1, concurrency))

        async def worker(item: BatchTask) -> None:
            # Only inference is limited by the semaphore; callbacks may wait on
            # the platform without occupying an inference slot.
            async with semaphore:
                try:
                    result = await self._run_one(
                        task_id=item.taskId,
                        image_id=item.imageId,
                        image_name=item.imageName,
                        file_path=item.filePath,
                        api_config_id=request.apiConfigId,
                        requested_version=request.modelVersion,
                    )
                except Exception:  # noqa: BLE001 - every task must report back
                    logger.exception("批量任务单图处理异常: taskId=%s", item.taskId)
                    result = self._failed_result(
                        task_id=item.taskId,
                        image_id=item.imageId,
                        image_name=item.imageName,
                        model_version=request.modelVersion or self.settings.model_version,
                        error_code="INFERENCE_FAILED",
                        error_msg="内部错误，详见算法服务日志",
                    )

            try:
                await self.callback.send(
                    DetectCallback(
                        traceId=request.traceId,
                        batchId=request.batchId,
                        results=[result],
                    )
                )
            except Exception:  # noqa: BLE001
                logger.exception("批量回调发送异常: taskId=%s", item.taskId)

        try:
            await asyncio.gather(*(worker(item) for item in request.tasks))
        finally:
            await self.store.finish_batch(request.batchId)

    async def _run_one(
        self,
        *,
        task_id: str,
        image_id: int | None,
        image_name: str | None,
        file_path: str,
        api_config_id: int,
        requested_version: str | None,
    ) -> ImageResult:
        try:
            cfg = resolve_inference_config(
                self.settings, self.api_configs, api_config_id, requested_version
            )
            output = await asyncio.to_thread(self.detector.detect, file_path, cfg)
            result = self._success_result(
                task_id=task_id,
                image_id=image_id,
                image_name=image_name,
                cfg=cfg,
                output=output,
            )
        except UnsupportedModelVersion as exc:
            result = self._failed_result(
                task_id=task_id,
                image_id=image_id,
                image_name=image_name,
                model_version=requested_version or self.settings.model_version,
                error_code="UNSUPPORTED_MODEL_VERSION",
                error_msg=str(exc),
            )
        except ImageNotFoundError as exc:
            result = self._failed_result(
                task_id=task_id,
                image_id=image_id,
                image_name=image_name,
                model_version=requested_version or self.settings.model_version,
                error_code="IMAGE_NOT_FOUND",
                error_msg=str(exc),
            )
        except ImageDecodeError as exc:
            result = self._failed_result(
                task_id=task_id,
                image_id=image_id,
                image_name=image_name,
                model_version=requested_version or self.settings.model_version,
                error_code="IMAGE_DECODE_FAILED",
                error_msg=f"图像文件损坏，无法解码: {exc}",
            )
        except InferenceError as exc:
            result = self._failed_result(
                task_id=task_id,
                image_id=image_id,
                image_name=image_name,
                model_version=requested_version or self.settings.model_version,
                error_code="INFERENCE_FAILED",
                error_msg=str(exc),
            )
        except Exception as exc:  # noqa: BLE001 - never drop a task
            logger.exception("单图处理未预期异常: taskId=%s", task_id)
            result = self._failed_result(
                task_id=task_id,
                image_id=image_id,
                image_name=image_name,
                model_version=requested_version or self.settings.model_version,
                error_code="INFERENCE_FAILED",
                error_msg=f"内部错误: {exc}",
            )

        await self.store.put_result(task_id, result.model_dump(exclude_none=True))
        return result

    def _success_result(
        self,
        *,
        task_id: str,
        image_id: int | None,
        image_name: str | None,
        cfg: InferenceConfig,
        output: DetectionOutput,
    ) -> ImageResult:
        ripe = sum(1 for target in output.targets if target.targetCode == "RP")
        unripe = sum(1 for target in output.targets if target.targetCode == "UR")
        stem = sum(1 for target in output.targets if target.targetCode == "PD")
        fruit = ripe + unripe

        if ripe > 0:
            harvest_status = "可采收"
        elif unripe > 0:
            harvest_status = "暂不可采收"
        else:
            harvest_status = "无果实"

        weights = [
            target.estimatedWeightG
            for target in output.targets
            if target.targetCode == "RP" and target.estimatedWeightG is not None
        ]
        lowers = [
            target.weightLowerG
            for target in output.targets
            if target.targetCode == "RP" and target.estimatedWeightG is not None
        ]
        uppers = [
            target.weightUpperG
            for target in output.targets
            if target.targetCode == "RP" and target.estimatedWeightG is not None
        ]
        estimator = self.detector.weight_estimator
        weight_available = estimator.available
        refused = sum(
            1
            for target in output.targets
            if target.targetCode in {"RP", "UR"}
            and not target.weightAvailable
            and target.weightEstimateNote
        )
        # Grade counts are cut from the colour score, independent of targetCode:
        # a box the detector calls UR can still score as 成熟果 and vice versa.
        grades = [
            target.ripenessGrade
            for target in output.targets
            if target.targetCode in {"RP", "UR"} and target.ripenessGrade
        ]

        return ImageResult(
            taskId=task_id,
            imageId=image_id,
            imageName=image_name,
            modelVersion=cfg.model_version,
            resultStatus="SUCCESS",
            costMs=output.cost_ms,
            imageWidth=output.image_width,
            imageHeight=output.image_height,
            harvestStatus=harvest_status,
            targetCount=len(output.targets),
            fruitCount=fruit,
            ripeCount=ripe,
            unripeCount=unripe,
            stemCount=stem,
            estimatedYieldG=round(sum(weights), 2) if weights else None,
            estimatedYieldLowerG=round(sum(lowers), 2) if weights else None,
            estimatedYieldUpperG=round(sum(uppers), 2) if weights else None,
            # Always report calibration state so callers can tell "no fruit"
            # apart from "weight not calibrated".
            weightAvailable=weight_available,
            weightCalibrated=estimator.calibrated,
            weightUnavailableReason=estimator.reason or None,
            weightRefusedCount=refused,
            weightEstimateNote=None if estimator.calibrated else ESTIMATE_NOTE,
            greenCount=sum(1 for grade in grades if grade == "青果"),
            turningCount=sum(1 for grade in grades if grade == "转色果"),
            ripeGradeCount=sum(1 for grade in grades if grade == "成熟果"),
            targets=output.targets,
            finishedAt=_now_iso(),
        )

    def _failed_result(
        self,
        *,
        task_id: str,
        image_id: int | None,
        image_name: str | None,
        model_version: str,
        error_code: str,
        error_msg: str,
    ) -> ImageResult:
        return ImageResult(
            taskId=task_id,
            imageId=image_id,
            imageName=image_name,
            modelVersion=model_version,
            resultStatus="FAILED",
            costMs=0,
            targetCount=0,
            errorCode=error_code,
            errorMsg=error_msg,
            targets=[],
            finishedAt=_now_iso(),
        )
