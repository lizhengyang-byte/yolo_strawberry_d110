"""Pydantic models mirroring webtask/接口说明.md."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class BBox(BaseModel):
    x: int = Field(ge=0, description="矩形左上角 x")
    y: int = Field(ge=0, description="矩形左上角 y")
    width: int = Field(gt=0, description="矩形宽度")
    height: int = Field(gt=0, description="矩形高度")


class Target(BaseModel):
    targetCode: str
    confidence: float = Field(ge=0, le=1)
    bbox: BBox
    className: str | None = None
    targetName: str | None = None
    pixelArea: int | None = Field(default=None, ge=0)
    trackId: int | None = Field(default=None, ge=0)

    # --- 成熟度（webtask/app/ripeness.py）---
    # ripeness 保留为字符串阶段标签，兼容既有契约；连续值在 ripenessScore。
    ripeness: str | None = Field(default=None, description="成熟阶段标签：成熟/近熟/转色/未熟/不涉及")
    ripenessScore: float | None = Field(
        default=None, ge=0, le=1, description="连续成熟度，即标定后的 P(ripe)"
    )
    redRatio: float | None = Field(default=None, ge=0, le=1, description="框内红色像素占比")
    greenRatio: float | None = Field(default=None, ge=0, le=1, description="框内绿色像素占比")
    whiteRatio: float | None = Field(default=None, ge=0, le=1, description="框内低饱和度像素占比")

    # --- 估重（webtask/app/weight.py）---
    # 未标定时以下字段全部为 None，绝不回退到任何默认系数。
    estimatedWeightG: float | None = Field(default=None, ge=0)
    weightLowerG: float | None = Field(default=None, ge=0, description="95% 预测区间下界")
    weightUpperG: float | None = Field(default=None, ge=0, description="95% 预测区间上界")
    areaCm2: float | None = Field(default=None, ge=0, description="换算后的果实面积（平方厘米）")
    weightConfidence: float | None = Field(default=None, ge=0, le=1, description="标定模型 R²")
    weightAvailable: bool | None = Field(
        default=None, description="估重是否可用（未标定时为 false）"
    )


class ImageResult(BaseModel):
    taskId: str
    imageId: int | None = None
    imageName: str | None = None
    modelVersion: str
    resultStatus: Literal["SUCCESS", "FAILED"]
    costMs: int = Field(ge=0)
    imageWidth: int | None = Field(default=None, gt=0)
    imageHeight: int | None = Field(default=None, gt=0)
    harvestStatus: Literal["可采收", "暂不可采收", "无果实"] | None = None
    targetCount: int = Field(ge=0)
    fruitCount: int | None = Field(default=None, ge=0)
    ripeCount: int | None = Field(default=None, ge=0)
    unripeCount: int | None = Field(default=None, ge=0)
    stemCount: int | None = Field(default=None, ge=0)
    estimatedYieldG: float | None = Field(default=None, ge=0)
    weightAvailable: bool | None = Field(
        default=None, description="本次结果是否包含有效估重（未标定时为 false）"
    )
    weightUnavailableReason: str | None = Field(
        default=None, description="估重不可用的原因，供前端提示"
    )
    errorCode: str | None = None
    errorMsg: str | None = None
    targets: list[Target] = Field(default_factory=list)
    finishedAt: str | None = None

    @model_validator(mode="after")
    def _check_consistency(self) -> "ImageResult":
        if self.targetCount != len(self.targets):
            raise ValueError("targetCount 必须等于 targets.length")
        if self.resultStatus == "SUCCESS":
            if self.imageWidth is None or self.imageHeight is None:
                raise ValueError("SUCCESS 结果必须包含 imageWidth/imageHeight")
            if self.harvestStatus is None:
                raise ValueError("SUCCESS 结果必须包含 harvestStatus")
        elif not self.errorCode or not self.errorMsg:
            raise ValueError("FAILED 结果必须包含 errorCode/errorMsg")
        return self


class SingleRequest(BaseModel):
    traceId: str
    imageId: int
    taskId: str
    apiConfigId: int
    filePath: str
    imageName: str | None = None
    batchName: str | None = None
    modelVersion: str | None = None


class BatchTask(BaseModel):
    taskId: str
    filePath: str
    imageId: int
    imageName: str | None = None


class BatchRequest(BaseModel):
    traceId: str
    batchId: int
    batchName: str
    apiConfigId: int
    tasks: list[BatchTask] = Field(min_length=1)
    modelVersion: str | None = None
    concurrency: int | None = Field(default=None, ge=1, le=64)
    imageNames: list[str] | None = None

    @model_validator(mode="after")
    def _check_tasks(self) -> "BatchRequest":
        seen: set[str] = set()
        for task in self.tasks:
            if task.taskId in seen:
                raise ValueError(f"tasks 中存在重复的 taskId: {task.taskId}")
            seen.add(task.taskId)
        return self


class DetectCallback(BaseModel):
    traceId: str | None = None
    batchId: int | None = None
    results: list[ImageResult]


class VideoInfo(BaseModel):
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    fps: float | None = Field(default=None, gt=0)
    durationMs: int | None = Field(default=None, ge=0)
    totalFrames: int | None = Field(default=None, ge=0)
    processedFrames: int = Field(ge=1)
    sampleFps: float = Field(gt=0)


class VideoFrameResult(BaseModel):
    frameIndex: int = Field(ge=0)
    timestampMs: int | None = Field(default=None, ge=0)
    targetCount: int = Field(ge=0)
    ripeCount: int = Field(ge=0)
    unripeCount: int = Field(ge=0)
    stemCount: int = Field(ge=0)
    targets: list[Target] | None = None


class VideoTrackingSummary(BaseModel):
    enabled: bool = True
    tracker: str = "bytetrack"
    totalTracks: int = Field(ge=0)
    uniqueFruits: int = Field(ge=0)
    uniqueRipe: int = Field(ge=0)
    uniqueUnripe: int = Field(ge=0)
    uniqueStems: int = Field(ge=0)
    untrackedDetections: int = Field(ge=0)


class VideoSummary(BaseModel):
    processedFrames: int = Field(ge=1)
    totalDetections: int = Field(ge=0)
    ripeDetections: int = Field(ge=0)
    unripeDetections: int = Field(ge=0)
    stemDetections: int = Field(ge=0)
    maxFruitsInFrame: int = Field(ge=0)
    avgFruitsPerFrame: float = Field(ge=0)
    fruitFrames: int = Field(ge=0)
    harvestFrames: int = Field(ge=0)
    harvestRatio: float = Field(ge=0, le=1)
    tracking: VideoTrackingSummary | None = None
    yieldForecast: dict | None = Field(
        default=None,
        description=(
            "短期产量预测（仅跟踪模式）。未标定时 calibrated=false 且不含任何"
            "天数或产量数字，reason 说明缺少什么"
        ),
    )


class VideoResult(BaseModel):
    taskId: str
    traceId: str | None = None
    modelVersion: str
    resultStatus: Literal["SUCCESS", "FAILED"]
    costMs: int = Field(ge=0)
    video: VideoInfo | None = None
    summary: VideoSummary | None = None
    frames: list[VideoFrameResult] | None = None
    errorCode: str | None = None
    errorMsg: str | None = None
    finishedAt: str | None = None

    @model_validator(mode="after")
    def _check_consistency(self) -> "VideoResult":
        if self.resultStatus == "SUCCESS":
            if self.video is None or self.summary is None or self.frames is None:
                raise ValueError("SUCCESS 视频结果必须包含 video/summary/frames")
            if len(self.frames) != self.summary.processedFrames:
                raise ValueError("frames 长度必须等于 summary.processedFrames")
            if self.video.processedFrames != self.summary.processedFrames:
                raise ValueError("video.processedFrames 必须等于 summary.processedFrames")
        elif not self.errorCode or not self.errorMsg:
            raise ValueError("FAILED 视频结果必须包含 errorCode/errorMsg")
        return self


class ApiResponse(BaseModel):
    code: int
    msg: str
    data: dict | None = None
