"""FastAPI entry point for the strawberry detection algorithm service."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .callback import CallbackClient
from .config import load_api_configs, load_settings
from .dashboard import build_dashboard
from .detector import Detector
from .empirical import (
    FRUIT_DENSITY_G_CM3,
    PROGRESS_BAND,
    PROGRESS_OFFSET,
    PROGRESS_SCALE,
    REFERENCE_FRUIT_WIDTH_MM,
    THICKNESS_WIDTH_RATIO,
    sources,
)
from .errors import ApiError
from .forecast import ForecastEngine, ForecastError, model_types
from .schemas import (
    ApiResponse,
    BatchRequest,
    ForecastImportCsvRequest,
    ForecastImportRequest,
    ForecastPredictRequest,
    ForecastTrainRequest,
    SingleRequest,
)
from .service import DetectionService
from .store import Store

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

settings = load_settings()
api_configs = load_api_configs(settings.api_configs_file)
store = Store()
callback_client = CallbackClient(settings, store)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        detector = Detector(settings)
    except Exception:
        logger.exception("模型加载失败，请检查 MODEL_PATH=%s", settings.model_path)
        raise
    app.state.service = DetectionService(
        settings=settings,
        api_configs=api_configs,
        detector=detector,
        store=store,
        callback=callback_client,
    )
    # 历史数据预测引擎：独立于检测链路，数据集与模型持久化到磁盘
    app.state.forecast = ForecastEngine(settings.forecast_dir)
    logger.info(
        "服务已启动: model=%s version=%s device=%s",
        settings.model_path,
        settings.model_version,
        detector.device,
    )
    yield


app = FastAPI(
    title="草莓果实识别算法服务",
    description="按 webtask/接口说明.md 实现的算法侧接口。",
    version="1.0.0",
    lifespan=lifespan,
)


def require_auth(request: Request) -> None:
    if not settings.api_key:
        return
    if request.headers.get("Authorization", "") != f"Bearer {settings.api_key}":
        raise ApiError(401, "未授权（鉴权失败）")


def _http_status(code: int) -> int:
    return code if 100 <= code <= 599 else 200


@app.exception_handler(ApiError)
async def _handle_api_error(_: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse(
        status_code=_http_status(exc.code),
        content={"code": exc.code, "msg": exc.msg},
    )


@app.exception_handler(RequestValidationError)
async def _handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    first = exc.errors()[0] if exc.errors() else {}
    location = ".".join(str(part) for part in first.get("loc", ()) if part != "body")
    detail = first.get("msg", "参数非法")
    message = f"请求参数缺失或格式非法: {location} {detail}".strip()
    return JSONResponse(status_code=400, content={"code": 400, "msg": message})


@app.exception_handler(StarletteHTTPException)
async def _handle_http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.status_code, "msg": str(exc.detail)},
    )


@app.exception_handler(Exception)
async def _handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
    logger.error(
        "未处理异常: %s",
        exc,
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    return JSONResponse(status_code=500, content={"code": 500, "msg": "服务端错误"})


def _service(request: Request) -> DetectionService:
    return request.app.state.service


def empirical_coefficients() -> dict:
    """经验系数取值与出处，供 `/healthz` 返回。"""
    return {
        "fruitDensityGCm3": FRUIT_DENSITY_G_CM3,
        "thicknessWidthRatio": round(THICKNESS_WIDTH_RATIO, 4),
        "referenceFruitWidthMm": REFERENCE_FRUIT_WIDTH_MM,
        "progressOffset": PROGRESS_OFFSET,
        "progressScale": round(PROGRESS_SCALE, 4),
        "progressBand": PROGRESS_BAND,
        "sources": sources(),
    }


def _forecast_engine(request: Request) -> ForecastEngine:
    return request.app.state.forecast


@app.get("/healthz")
async def healthz(request: Request) -> dict:
    service = getattr(request.app.state, "service", None)
    weight_info = service.detector.weight_estimator.info() if service else None
    forecast_info = (
        service.video_processor.yield_predictor.info() if service else None
    )
    ml_forecast_info = (
        _forecast_engine(request).info() if getattr(request.app.state, "forecast", None) else None
    )
    return {
        "status": "ok" if service else "starting",
        "modelVersion": settings.model_version,
        "device": service.detector.device if service else None,
        "estimationMode": settings.estimation_mode,
        "weight": weight_info,
        "yieldForecast": forecast_info,
        "mlForecast": ml_forecast_info,
        # 经验系数与出处：未标定时出数全靠这些系数，评审与下游都要能查到来源
        "empiricalCoefficients": empirical_coefficients(),
    }


@app.get("/api/v1/dashboard", dependencies=[Depends(require_auth)])
async def dashboard(raw_request: Request) -> ApiResponse:
    """首页看板：把内存中的识别结果汇总成今日可采收、成熟度构成与短期预测。

    只读已存储的结果，不重新推理；口径见 `webtask/app/dashboard.py`。
    """
    service = _service(raw_request)
    estimator = service.detector.weight_estimator
    predictor = service.video_processor.yield_predictor
    estimation = {
        "mode": settings.estimation_mode,
        "weightCalibrated": estimator.calibrated,
        "weightNote": None if estimator.calibrated else estimator.info()["note"],
        "yieldCalibrated": predictor.calibrated,
        "yieldNote": None if predictor.calibrated else predictor.info()["note"],
    }
    now = datetime.now().astimezone()
    payload = build_dashboard(
        await store.list_results(),
        today=now.date(),
        generated_at=now,
        estimation=estimation,
        horizon_days=predictor.horizon_days,
    )
    return ApiResponse(code=200, msg="操作成功", data=payload)


@app.post(
    "/api/v1/eval/single",
    response_model=ApiResponse,
    dependencies=[Depends(require_auth)],
)
async def eval_single(request: SingleRequest, raw_request: Request) -> ApiResponse:
    result = await _service(raw_request).single(request)
    return ApiResponse(
        code=200,
        msg="操作成功",
        data={
            "traceId": request.traceId,
            "results": [result.model_dump(exclude_none=True)],
        },
    )


@app.post(
    "/api/v1/eval/batch",
    response_model=ApiResponse,
    response_model_exclude_none=True,
    dependencies=[Depends(require_auth)],
)
async def eval_batch(request: BatchRequest, raw_request: Request) -> ApiResponse:
    await _service(raw_request).batch(request)
    return ApiResponse(code=200, msg="操作成功")


@app.post(
    "/api/v1/eval/video",
    response_model=ApiResponse,
    response_model_exclude_none=True,
    dependencies=[Depends(require_auth)],
)
async def eval_video(
    raw_request: Request,
    file: UploadFile = File(...),
    traceId: str = Form(...),
    taskId: str = Form(...),
    apiConfigId: int = Form(...),
    sampleFps: float = Form(2.0, gt=0, le=60),
    maxFrames: int = Form(150, ge=1, le=5000),
    includeTargets: bool = Form(False),
    tracking: bool = Form(True),
    modelVersion: str | None = Form(None),
    meanTempC: float | None = Form(
        None,
        description="未来平均气温（°C），产量预测需要；缺失时预测返回未标定说明",
    ),
) -> ApiResponse:
    result = await _service(raw_request).video(
        upload=file,
        trace_id=traceId,
        task_id=taskId,
        api_config_id=apiConfigId,
        sample_fps=sampleFps,
        max_frames=maxFrames,
        include_targets=includeTargets,
        tracking=tracking,
        model_version=modelVersion,
        max_bytes=settings.max_video_mb * 1024 * 1024,
        mean_temp_c=meanTempC,
    )
    return ApiResponse(
        code=200,
        msg="操作成功",
        data={"traceId": traceId, "results": [result.model_dump(exclude_none=True)]},
    )


# ---------------------------------------------------------------------------
# 历史数据产量预测（webtask/app/forecast.py）
# 数据集/模型独立于检测链路，持久化到 models/forecast/，重启不丢失。
# ---------------------------------------------------------------------------


@app.post(
    "/api/v1/forecast/datasets",
    response_model=ApiResponse,
    dependencies=[Depends(require_auth)],
)
async def forecast_import_dataset(
    request: ForecastImportRequest, raw_request: Request
) -> ApiResponse:
    try:
        data = _forecast_engine(raw_request).import_dataset(
            name=request.name,
            date_column=request.dateColumn,
            target_column=request.targetColumn,
            feature_columns=request.featureColumns,
            series_column=request.seriesColumn,
            rows=request.rows,
        )
    except ForecastError as exc:
        raise ApiError(400, str(exc)) from exc
    return ApiResponse(code=200, msg="操作成功", data=data)


@app.post(
    "/api/v1/forecast/datasets/csv",
    response_model=ApiResponse,
    dependencies=[Depends(require_auth)],
)
async def forecast_import_csv(
    request: ForecastImportCsvRequest, raw_request: Request
) -> ApiResponse:
    try:
        data = _forecast_engine(raw_request).import_csv(
            name=request.name,
            date_column=request.dateColumn,
            target_column=request.targetColumn,
            feature_columns=request.featureColumns,
            series_column=request.seriesColumn,
            content=request.content,
        )
    except ForecastError as exc:
        raise ApiError(400, str(exc)) from exc
    return ApiResponse(code=200, msg="操作成功", data=data)


@app.get(
    "/api/v1/forecast/datasets",
    response_model=ApiResponse,
    dependencies=[Depends(require_auth)],
)
async def forecast_list_datasets(raw_request: Request) -> ApiResponse:
    data = _forecast_engine(raw_request).list_datasets()
    return ApiResponse(code=200, msg="操作成功", data={"datasets": data})


@app.get(
    "/api/v1/forecast/datasets/{dataset_id}",
    response_model=ApiResponse,
    dependencies=[Depends(require_auth)],
)
async def forecast_get_dataset(dataset_id: str, raw_request: Request) -> ApiResponse:
    data = _forecast_engine(raw_request).get_dataset(dataset_id)
    if data is None:
        raise ApiError(404, f"数据集不存在: {dataset_id}")
    return ApiResponse(code=200, msg="操作成功", data=data)


@app.post(
    "/api/v1/forecast/train",
    response_model=ApiResponse,
    dependencies=[Depends(require_auth)],
)
async def forecast_train(
    request: ForecastTrainRequest, raw_request: Request
) -> ApiResponse:
    try:
        data = _forecast_engine(raw_request).train(
            dataset_id=request.datasetId,
            model=request.model,
            lags=request.lags,
            test_ratio=request.testRatio,
            params=request.params,
        )
    except ForecastError as exc:
        raise ApiError(400, str(exc)) from exc
    return ApiResponse(code=200, msg="操作成功", data=data)


@app.get(
    "/api/v1/forecast/model-types",
    response_model=ApiResponse,
    dependencies=[Depends(require_auth)],
)
async def forecast_model_types() -> ApiResponse:
    return ApiResponse(code=200, msg="操作成功", data={"models": model_types()})


@app.get(
    "/api/v1/forecast/models",
    response_model=ApiResponse,
    dependencies=[Depends(require_auth)],
)
async def forecast_list_models(raw_request: Request) -> ApiResponse:
    data = _forecast_engine(raw_request).list_models()
    return ApiResponse(code=200, msg="操作成功", data={"models": data})


@app.get(
    "/api/v1/forecast/models/{model_id}",
    response_model=ApiResponse,
    dependencies=[Depends(require_auth)],
)
async def forecast_get_model(model_id: str, raw_request: Request) -> ApiResponse:
    data = _forecast_engine(raw_request).get_model(model_id)
    if data is None:
        raise ApiError(404, f"模型不存在: {model_id}")
    return ApiResponse(code=200, msg="操作成功", data=data)


@app.post(
    "/api/v1/forecast/predict",
    response_model=ApiResponse,
    dependencies=[Depends(require_auth)],
)
async def forecast_predict(
    request: ForecastPredictRequest, raw_request: Request
) -> ApiResponse:
    try:
        data = _forecast_engine(raw_request).predict(
            model_id=request.modelId,
            mode=request.mode,
            future_rows=request.futureRows,
            horizon=request.horizon,
            future_features=request.futureFeatures,
        )
    except ForecastError as exc:
        raise ApiError(400, str(exc)) from exc
    return ApiResponse(code=200, msg="操作成功", data=data)


@app.get("/debug/results/{task_id}", dependencies=[Depends(require_auth)])
async def debug_result(task_id: str) -> dict:
    payload = await store.get_result(task_id)
    if payload is None:
        raise ApiError(404, f"结果不存在: {task_id}")
    return {"code": 200, "msg": "操作成功", "data": payload}


@app.get("/debug/batches/{batch_id}", dependencies=[Depends(require_auth)])
async def debug_batch(batch_id: int) -> dict:
    state = await store.get_batch(batch_id)
    if state is None:
        raise ApiError(404, f"批次不存在: {batch_id}")
    return {"code": 200, "msg": "操作成功", "data": {"batchId": batch_id, "status": state}}


@app.get("/debug/callbacks", dependencies=[Depends(require_auth)])
async def debug_callbacks(limit: int = 50) -> dict:
    limit = max(1, min(limit, 500))
    items = await store.get_callbacks(limit)
    return {"code": 200, "msg": "操作成功", "data": {"items": items}}
