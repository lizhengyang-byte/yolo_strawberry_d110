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
    # ripeness 保留为字符串阶段标签（四档明细），兼容既有契约；连续值在
    # ripenessScore，赛题口径三档（青果/转色果/成熟果）在 ripenessGrade。
    ripeness: str | None = Field(default=None, description="成熟阶段标签：成熟/近熟/转色/未熟/不涉及")
    ripenessGrade: str | None = Field(
        default=None, description="赛题口径三档：青果/转色果/成熟果（由 ripenessScore 切出）"
    )
    ripenessScore: float | None = Field(
        default=None, ge=0, le=1, description="连续成熟度，即标定后的 P(ripe)"
    )
    redRatio: float | None = Field(default=None, ge=0, le=1, description="框内红色像素占比")
    greenRatio: float | None = Field(default=None, ge=0, le=1, description="框内绿色像素占比")
    whiteRatio: float | None = Field(default=None, ge=0, le=1, description="框内低饱和度像素占比")

    # --- 估重（webtask/app/weight.py）---
    # 标定时 weightCalibrated=true；经验估算时为 false 且带 weightEstimateNote。
    # ESTIMATION_MODE=off 且未标定时，以下估重字段全部为 None，绝不回退默认系数。
    estimatedWeightG: float | None = Field(default=None, ge=0)
    weightLowerG: float | None = Field(default=None, ge=0, description="预测区间/假设带下界")
    weightUpperG: float | None = Field(default=None, ge=0, description="预测区间/假设带上界")
    areaCm2: float | None = Field(default=None, ge=0, description="换算后的果实面积（平方厘米）")
    weightConfidence: float | None = Field(default=None, ge=0, le=1, description="标定模型 R²")
    weightAvailable: bool | None = Field(
        default=None, description="估重是否出数（未标定且关闭经验估算时为 false）"
    )
    weightCalibrated: bool | None = Field(
        default=None, description="估重是否来自真实标定；false 表示经验估算·未标定"
    )
    weightEstimateNote: str | None = Field(
        default=None,
        description=(
            "经验估算说明（中文），标定时不返回；拒估时写明原因。"
            "weightAvailable=false 时该字段可能仍存在，用于解释拒估原因"
        ),
    )
    weightScaleSource: str | None = Field(
        default=None, description="像素尺度来源：camera 或 median_fruit_width[_few]"
    )
    occluded: bool | None = Field(
        default=None, description="外接矩形过细长，果实大概率被遮挡，估重按可见部分给出"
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
    estimatedYieldLowerG: float | None = Field(default=None, ge=0)
    estimatedYieldUpperG: float | None = Field(default=None, ge=0)
    weightAvailable: bool | None = Field(
        default=None, description="本次结果是否包含估重（未标定且关闭经验估算时为 false）"
    )
    weightCalibrated: bool | None = Field(
        default=None, description="估重是否来自真实标定；false 表示经验估算·未标定"
    )
    weightUnavailableReason: str | None = Field(
        default=None, description="估重不出数的原因，供前端提示"
    )
    weightRefusedCount: int | None = Field(
        default=None, ge=0, description="因估重超出文献实测上限而被拒估的果实数"
    )
    weightEstimateNote: str | None = Field(
        default=None, description="经验估算说明（中文），标定时不返回"
    )
    greenCount: int | None = Field(default=None, ge=0, description="赛题口径：青果数")
    turningCount: int | None = Field(default=None, ge=0, description="赛题口径：转色果数")
    ripeGradeCount: int | None = Field(
        default=None, ge=0, description="赛题口径：成熟果数（按颜色分数切档，与 ripeCount 不同口径）"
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


class VideoGradeSummary(BaseModel):
    """赛题口径三档统计：按颜色分数切档（青果/转色果/成熟果）。

    `detections` 是逐帧累计；`unique*` 按 trackId 去重。去重口径是"该果实
    观测到的最高成熟度所在的那一档"——转色是单调过程，取最高档最接近实况。
    """

    greenDetections: int = Field(default=0, ge=0)
    turningDetections: int = Field(default=0, ge=0)
    ripeDetections: int = Field(default=0, ge=0)
    uniqueGreen: int = Field(default=0, ge=0)
    uniqueTurning: int = Field(default=0, ge=0)
    uniqueRipe: int = Field(default=0, ge=0)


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
    grades: VideoGradeSummary | None = Field(
        default=None, description="赛题口径三档统计（青果/转色果/成熟果）"
    )
    yieldForecast: dict | None = Field(
        default=None,
        description=(
            "短期产量预测（仅跟踪模式）。calibrated=false 表示经验估算，"
            "带 note 说明；ESTIMATION_MODE=off 且未标定时不含任何天数或产量数字"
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


# ---------------------------------------------------------------------------
# 历史数据产量预测（webtask/app/forecast.py）
# ---------------------------------------------------------------------------


class ForecastImportRequest(BaseModel):
    """以 JSON 行数据导入历史数据集（自定义字段）。"""

    name: str = Field(default="", description="数据集名称，缺省自动生成")
    dateColumn: str = Field(description="日期列名")
    targetColumn: str = Field(description="目标（产量）列名")
    featureColumns: list[str] = Field(default_factory=list, description="数值特征列名")
    seriesColumn: str | None = Field(default=None, description="多序列分组列（暂仅校验，不影响建模）")
    rows: list[dict] = Field(min_length=1, description="历史行，每行须含 date/target/feature 列")

    @model_validator(mode="after")
    def _check_columns(self) -> "ForecastImportRequest":
        if self.seriesColumn in (self.dateColumn, self.targetColumn):
            raise ValueError("seriesColumn 不能与 dateColumn/targetColumn 相同")
        if self.targetColumn in self.featureColumns:
            raise ValueError("targetColumn 不能同时作为特征列")
        return self


class ForecastImportCsvRequest(BaseModel):
    """以 CSV 文本导入历史数据集（UTF-8）。"""

    name: str = Field(default="", description="数据集名称，缺省自动生成")
    dateColumn: str = Field(description="日期列名")
    targetColumn: str = Field(description="目标（产量）列名")
    featureColumns: list[str] = Field(default_factory=list, description="数值特征列名")
    seriesColumn: str | None = Field(default=None, description="多序列分组列（暂仅校验，不影响建模）")
    content: str = Field(min_length=1, description="CSV 文本（含表头）")

    @model_validator(mode="after")
    def _check_columns(self) -> "ForecastImportCsvRequest":
        if self.seriesColumn in (self.dateColumn, self.targetColumn):
            raise ValueError("seriesColumn 不能与 dateColumn/targetColumn 相同")
        if self.targetColumn in self.featureColumns:
            raise ValueError("targetColumn 不能同时作为特征列")
        return self


class ForecastTrainRequest(BaseModel):
    """在某个数据集上训练选定模型。"""

    datasetId: str
    model: str = Field(description="模型键，见 GET /api/v1/forecast/model-types")
    lags: int = Field(default=0, ge=0, le=20, description="目标滞后阶数（自回归项）")
    testRatio: float = Field(default=0.2, ge=0.05, le=0.5, description="时间顺序测试段占比")
    params: dict | None = Field(default=None, description="覆盖默认超参数")


class ForecastPredictRequest(BaseModel):
    """用已训练模型预测未来。"""

    modelId: str
    mode: Literal["scenario", "horizon"] = Field(
        default="scenario",
        description="scenario=显式未来行；horizon=按频率生成未来日期",
    )
    futureRows: list[dict] | None = Field(
        default=None, description="scenario 模式：未来行，含 date 与特征列"
    )
    horizon: int | None = Field(default=None, ge=1, le=3650, description="horizon 模式的期数")
    futureFeatures: dict | None = Field(
        default=None, description="horizon 模式：未来特征值，缺失特征用最近观测值回填"
    )

    @model_validator(mode="after")
    def _check_mode(self) -> "ForecastPredictRequest":
        if self.mode == "scenario" and not self.futureRows:
            raise ValueError("scenario 模式需要 futureRows")
        if self.mode == "horizon" and not self.horizon:
            raise ValueError("horizon 模式需要 horizon")
        return self
