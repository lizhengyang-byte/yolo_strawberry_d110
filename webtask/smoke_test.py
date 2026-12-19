"""End-to-end smoke test for the detection service.

Run from the project root:

    python -m webtask.smoke_test

The test loads the real YOLO model, runs one single-image request and one
two-image batch request (one image intentionally missing), and checks the
unified response contract.
"""

from __future__ import annotations

import math
import random
import shutil
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from webtask.app.forecast import ForecastEngine  # noqa: E402
from webtask.app.main import app  # noqa: E402


def _synthetic_history(n: int = 48, seed: int = 7) -> list[dict]:
    """生成带季节性与趋势的合成历史数据，用于预测引擎冒烟。"""
    rng = random.Random(seed)
    start = date(2024, 1, 1)
    rows = []
    for i in range(n):
        day = start + timedelta(days=i)
        doy = day.timetuple().tm_yday
        season = math.sin(2 * math.pi * doy / 365.25)
        temp = 15 + 12 * season + rng.uniform(-2, 2)
        yield_v = 100 + 60 * season + 0.3 * i + 8 * (temp - 15) + rng.uniform(-4, 4)
        rows.append({"date": day.isoformat(), "yield": round(yield_v, 2), "temp": round(temp, 2)})
    return rows


def _first_val_image() -> Path:
    images = sorted((ROOT / "dataset" / "images" / "val").glob("*.jpg"))
    if not images:
        raise SystemExit("未找到测试图片: dataset/images/val/*.jpg")
    return images[0]


def _assert_estimation_contract(result: dict) -> None:
    """经验估算出数时必须带"未标定"标记——下游绝不能把估算当实测。

    逐字段核对：标定字段为 false 时，估算说明必须存在；标定为 true 时，
    说明必须缺席；任何估重数字都不允许在 `weightAvailable=false` 时出现；
    拒估的果实不得带任何估重数字。
    """
    calibrated = result.get("weightCalibrated")
    available = result.get("weightAvailable")
    note = result.get("weightEstimateNote")
    if available:
        assert calibrated is not None, result
        if calibrated is False:
            assert note and "经验估算" in note and "未标定" in note, result
        else:
            assert note is None, result
    refused = 0
    for target in result["targets"]:
        if target["targetCode"] not in {"RP", "UR"}:
            continue
        has_weight = target.get("estimatedWeightG") is not None
        assert has_weight == bool(target.get("weightAvailable")), target
        if not has_weight:
            for field in ("weightLowerG", "weightUpperG", "areaCm2", "weightScaleSource"):
                assert target.get(field) is None, (field, target)
            if target.get("weightEstimateNote"):
                # 拒估必须写明原因，且不得冒充"未标定估算"的常规说明
                assert "拒估" in target["weightEstimateNote"], target
                refused += 1
        if has_weight and target.get("weightCalibrated") is False:
            assert "经验估算" in (target.get("weightEstimateNote") or ""), target
        if target.get("ripenessGrade") is not None:
            assert target["ripenessGrade"] in {"青果", "转色果", "成熟果"}, target
    assert result.get("weightRefusedCount") == refused, result


def _assert_empirical_guard() -> None:
    """经验估重超过文献实测上限（33.0 g）必须拒估，而不是给出离谱数字。"""
    from webtask.app.empirical import MAX_PLAUSIBLE_WEIGHT_G, empirical_weight

    ok = empirical_weight(100, 100, reference_width_px=100)
    assert ok is not None and 0 < ok.weight_g <= MAX_PLAUSIBLE_WEIGHT_G, ok
    for size in (200, 300, 500):
        over = empirical_weight(size, size, reference_width_px=100)
        assert over is None, (size, over)
    # 相机尺度下同样卡上限
    assert empirical_weight(400, 400, mm_per_px=1.0) is None
    # 尺寸非正、缺尺度仍然不编造
    assert empirical_weight(0, 100, reference_width_px=100) is None
    assert empirical_weight(100, 100) is None
    print("  经验估重上限: 超过 %.1f g 拒估（文献实测范围 4.2–33.0 g）" % MAX_PLAUSIBLE_WEIGHT_G)


def _assert_no_numbers(result: dict) -> None:
    """ESTIMATION_MODE=off 且未标定时，不允许出现任何估重与天数数字。"""
    assert result.get("weightAvailable") is False, result
    assert result.get("estimatedYieldG") is None, result
    for target in result["targets"]:
        for field in ("estimatedWeightG", "weightLowerG", "weightUpperG", "areaCm2"):
            assert target.get(field) is None, target
        assert target.get("weightEstimateNote") is None, target


def _assert_off_mode(service) -> None:
    """切到 off：估重与产量预测都回到"未标定就拒绝出数"。"""
    from webtask.app.weight import WeightEstimator
    from webtask.app.yield_forecast import YieldPredictor

    estimator = WeightEstimator(
        service.settings.weight_model_path, estimation_mode="off"
    )
    predictor = YieldPredictor(
        service.settings.phenology_path, estimation_mode="off"
    )
    assert estimator.available is False, estimator.info()
    assert estimator.calibrated is False, estimator.info()
    assert estimator.reason, estimator.info()
    assert estimator.estimate_empirical(80, 80, reference_width_px=70) is None

    assert predictor.available is False, predictor.info()
    assert predictor.calibrated is False, predictor.info()
    assert predictor.reason, predictor.info()
    prediction = predictor.predict(
        [{"ripeness": 0.4, "trackId": 1, "weightG": 12.0}], mean_temp_c=18.0
    )
    payload = prediction.to_dict()
    assert payload["calibrated"] is False, payload
    assert payload["reason"], payload
    assert payload["projectedYieldG"] is None, payload
    assert payload["fruits"] == [], payload
    print("  off 模式: 估重与产量预测均拒绝出数（reason 已给出）")


def _assert_partial_yield(service) -> None:
    """有可采果实估不出重量时：总重照常给，但必须标成部分值，上界补足。"""
    from webtask.app.empirical import MAX_PLAUSIBLE_WEIGHT_G
    from webtask.app.yield_forecast import YieldPredictor

    predictor = YieldPredictor(
        service.settings.phenology_path, estimation_mode=service.settings.estimation_mode
    )
    payload = predictor.predict(
        [
            {"ripeness": 0.99, "trackId": 1, "weightG": 12.0},
            {"ripeness": 0.99, "trackId": 2, "weightG": None},
        ],
        mean_temp_c=18.0,
    ).to_dict()
    assert payload["projectedYieldG"] == 12.0, payload
    assert payload["projectedYieldLowerG"] == 12.0, payload
    assert payload["projectedYieldUpperG"] == 12.0 + MAX_PLAUSIBLE_WEIGHT_G, payload
    assert payload["excludedFruits"] == 1, payload
    assert payload["yieldIsPartial"] is True, payload
    assert "只含已估重的果实" in payload["reason"], payload
    assert payload["readyWithinHorizon"] == 2, payload
    assert all(fruit["daysToRipe"] == 0.0 for fruit in payload["fruits"]), payload

    # 全部可估重时不是部分值
    full = predictor.predict(
        [{"ripeness": 0.99, "trackId": 1, "weightG": 12.0}], mean_temp_c=18.0
    ).to_dict()
    assert full["yieldIsPartial"] is False, full
    assert full["excludedFruits"] == 0, full
    assert full["reason"] == "", full
    print("  部分估重: 总重标 yieldIsPartial=true，上界按文献上限补足")


def _assert_dashboard(client, single: dict, temp_forecast: dict) -> dict:
    """首页看板：只汇总真实识别结果，数字必须与结果逐项对得上。

    在单片、批量、视频三类结果都已产生后调用。空看板（服务刚启动）也必须
    给出明确的"暂无数据"，而不是任何演示数字。

    @param single 单片识别结果
    @param temp_forecast 带气温那次视频请求的产量预测
    """
    from datetime import datetime as _datetime

    from webtask.app.dashboard import build_dashboard

    empty = build_dashboard(
        [],
        today=_datetime.now().astimezone().date(),
        generated_at=_datetime.now().astimezone(),
        estimation={
            "mode": "auto",
            "weightCalibrated": False,
            "weightNote": "经验估算",
            "yieldCalibrated": False,
            "yieldNote": "经验估算",
        },
        horizon_days=14,
    )
    assert empty["harvestToday"]["totalG"] is None, empty["harvestToday"]
    assert empty["forecast"]["available"] is False, empty["forecast"]
    assert empty["forecast"]["days"] == [], empty["forecast"]
    assert empty["forecast"]["reason"], empty["forecast"]
    assert empty["grades"]["total"] == {"green": 0, "turning": 0, "ripe": 0}, empty["grades"]

    response = client.get("/api/v1/dashboard")
    body = response.json()
    assert response.status_code == 200, body
    assert body["code"] == 200, body
    data = body["data"]
    harvest = data["harvestToday"]
    grades = data["grades"]
    forecast = data["forecast"]

    # 标记：经验估算必须带着"未标定"，界面才能在数字旁展示
    assert data["estimation"]["mode"] in {"auto", "empirical", "off"}, data["estimation"]
    if data["estimation"]["weightCalibrated"] is False:
        assert "经验估算" in (data["estimation"]["weightNote"] or ""), data["estimation"]
    assert data["scope"] and data["caveats"], data

    # 今日可采收 = 成功的图片估重之和 + 视频里已成熟果的估重之和
    assert data["images"]["success"] >= 1, data["images"]
    assert data["images"]["today"] >= 1, data["images"]
    # 期望值按已知任务号逐条取回：单片与批量各一条成功图片。
    # （单片结果只存内存、不发回调，所以不能拿回调记录当全集。）
    expected_images = 0.0
    for task_id in ("SMOKE-SINGLE-001", "SMOKE-BATCH-OK"):
        stored = client.get(f"/debug/results/{task_id}").json()["data"]
        assert stored["resultStatus"] == "SUCCESS", stored
        assert "summary" not in stored, stored  # 图片结果，不是视频
        if stored.get("estimatedYieldG") is not None:
            expected_images += stored["estimatedYieldG"]
    assert harvest["imagesWithYield"] >= 2, harvest
    assert abs(harvest["imagesG"] - expected_images) < 0.2, (harvest, expected_images)
    # 两张图是同一张，估重相同；看板按 1 位小数取整，所以用容差而不是严格相等
    assert abs(harvest["imagesG"] - single["estimatedYieldG"] * 2) < 0.2, (harvest, single)
    # 视频：两段跟踪视频（不带气温 + 带气温）拍的是同一颗果，合计会重复计——
    # 这正是 caveats 写明的事，数字必须与逐段结果对得上。
    for task_id in ("SMOKE-VIDEO-001", "SMOKE-VIDEO-TEMP"):
        stored = client.get(f"/debug/results/{task_id}").json()["data"]
        assert stored["resultStatus"] == "SUCCESS", stored
        clip = stored["summary"]["yieldForecast"]
        ripe_now = [fruit for fruit in clip["fruits"] if (fruit["daysToRipe"] or 0) <= 0]
        for fruit in ripe_now:
            assert "weightG" in fruit, fruit
    assert harvest["videosRipeNow"] == 2, harvest
    assert abs(harvest["videosG"] - temp_forecast["fruits"][0]["weightG"] * 2) < 0.2, harvest
    assert abs(harvest["totalG"] - (harvest["imagesG"] + harvest["videosG"])) < 0.2, harvest
    assert harvest["lowerG"] <= harvest["totalG"] <= harvest["upperG"], harvest

    # 三档合计 = 图片逐图计数 + 视频去重计数
    total = grades["total"]
    assert total["green"] == grades["images"]["green"] + grades["videos"]["green"], grades
    assert total["turning"] == grades["images"]["turning"] + grades["videos"]["turning"], grades
    assert total["ripe"] == grades["images"]["ripe"] + grades["videos"]["ripe"], grades

    # 预测：逐日桶之和等于总重；跨度与日期对齐
    if forecast["available"]:
        assert len(forecast["days"]) == forecast["horizonDays"] + 1, forecast
        assert forecast["days"][0]["day"] == 0 and forecast["days"][0]["date"] == data["date"], forecast
        assert abs(forecast["totalG"] - sum(row["yieldG"] for row in forecast["days"])) < 0.2
        assert forecast["totalG"] <= forecast["upperG"], forecast
        assert forecast["trackedFruits"] == sum(row["fruits"] for row in forecast["days"]), forecast
        assert forecast["readyWithinHorizon"] == forecast["trackedFruits"], forecast
        if forecast["calibrated"] is False:
            assert "经验估算" in (forecast["note"] or ""), forecast
    else:
        assert forecast["reason"], forecast
        assert forecast["days"] == [], forecast
        assert forecast["totalG"] is None, forecast

    print(
        "  看板: 图片 %d 张 / 视频 %d 段；今日可采 %s g；青果 %d 转色果 %d 成熟果 %d；"
        "预测 %s（%d 天）"
        % (
            data["images"]["today"],
            data["videos"]["today"],
            harvest["totalG"],
            total["green"],
            total["turning"],
            total["ripe"],
            forecast["totalG"],
            forecast["horizonDays"],
        )
    )
    return data


def main() -> int:
    image = _first_val_image()
    print(f"测试图片: {image}")
    _assert_empirical_guard()

    with TestClient(app) as client:
        health = client.get("/healthz")
        print("health:", health.status_code, health.json())
        assert health.status_code == 200

        single_payload = {
            "traceId": "smoke-trace-001",
            "imageId": 1001,
            "imageName": image.name,
            "batchName": "smoke-test",
            "taskId": "SMOKE-SINGLE-001",
            "apiConfigId": 1,
            "filePath": str(image),
        }
        response = client.post("/api/v1/eval/single", json=single_payload)
        body = response.json()
        print("single:", response.status_code, body.get("code"), body.get("msg"))
        assert response.status_code == 200, body
        assert body["code"] == 200, body

        single = body["data"]["results"][0]
        assert single["resultStatus"] == "SUCCESS", single
        assert single["targetCount"] == len(single["targets"]), single
        assert single["imageWidth"] > 0 and single["imageHeight"] > 0
        _assert_estimation_contract(single)
        print(
            "  结果: status=%s harvest=%s targets=%s ripe=%s unripe=%s stem=%s costMs=%s"
            % (
                single["resultStatus"],
                single["harvestStatus"],
                single["targetCount"],
                single.get("ripeCount"),
                single.get("unripeCount"),
                single.get("stemCount"),
                single["costMs"],
            )
        )
        print(
            "  三档: 青果=%s 转色果=%s 成熟果=%s | 估重 calibrated=%s yieldG=%s"
            % (
                single.get("greenCount"),
                single.get("turningCount"),
                single.get("ripeGradeCount"),
                single.get("weightCalibrated"),
                single.get("estimatedYieldG"),
            )
        )

        missing = client.post(
            "/api/v1/eval/single",
            json={**single_payload, "taskId": "SMOKE-MISSING-001", "filePath": str(ROOT / "no_such.jpg")},
        )
        print("single missing:", missing.status_code, missing.json())
        assert missing.status_code == 404
        assert missing.json()["code"] == 404

        batch_payload = {
            "traceId": "smoke-trace-002",
            "batchId": 9001,
            "batchName": "smoke-batch",
            "apiConfigId": 1,
            "concurrency": 2,
            "tasks": [
                {
                    "taskId": "SMOKE-BATCH-OK",
                    "filePath": str(image),
                    "imageId": 2001,
                    "imageName": image.name,
                },
                {
                    "taskId": "SMOKE-BATCH-MISSING",
                    "filePath": str(ROOT / "no_such.jpg"),
                    "imageId": 2002,
                    "imageName": "no_such.jpg",
                },
            ],
        }
        batch = client.post("/api/v1/eval/batch", json=batch_payload)
        print("batch:", batch.status_code, batch.json())
        assert batch.status_code == 200, batch.json()
        assert batch.json()["code"] == 200

        results: dict[str, dict] = {}
        deadline = time.time() + 30
        while time.time() < deadline and len(results) < 2:
            for task_id in ("SMOKE-BATCH-OK", "SMOKE-BATCH-MISSING"):
                if task_id in results:
                    continue
                item = client.get(f"/debug/results/{task_id}")
                if item.status_code == 200:
                    results[task_id] = item.json()["data"]
            time.sleep(0.2)

        assert set(results) == {"SMOKE-BATCH-OK", "SMOKE-BATCH-MISSING"}, results
        assert results["SMOKE-BATCH-OK"]["resultStatus"] == "SUCCESS"
        assert results["SMOKE-BATCH-MISSING"]["resultStatus"] == "FAILED"
        assert results["SMOKE-BATCH-MISSING"]["errorCode"] == "IMAGE_NOT_FOUND"
        print(
            "  batch 结果: ok=%s missing=%s"
            % (
                results["SMOKE-BATCH-OK"]["resultStatus"],
                results["SMOKE-BATCH-MISSING"]["resultStatus"],
            )
        )

        duplicate = client.post("/api/v1/eval/batch", json=batch_payload)
        print("batch duplicate:", duplicate.status_code, duplicate.json())
        assert duplicate.status_code == 409

        bad_version = client.post(
            "/api/v1/eval/single",
            json={**single_payload, "taskId": "SMOKE-BAD-VERSION", "modelVersion": "not-exist"},
        )
        bad_result = bad_version.json()["data"]["results"][0]
        print("bad version:", bad_version.status_code, bad_result["resultStatus"], bad_result.get("errorCode"))
        assert bad_version.status_code == 200
        assert bad_result["resultStatus"] == "FAILED"
        assert bad_result["errorCode"] == "UNSUPPORTED_MODEL_VERSION"

        invalid = client.post(
            "/api/v1/eval/single",
            json={"traceId": "smoke-invalid", "filePath": str(image)},
        )
        print("invalid payload:", invalid.status_code, invalid.json())
        assert invalid.status_code == 400
        assert invalid.json()["code"] == 400

        video_path = Path(tempfile.gettempdir()) / "strawberry_smoke.avi"
        sample_frame = cv2.imread(str(image))
        assert sample_frame is not None, f"无法读取测试图片: {image}"
        frame_height, frame_width = sample_frame.shape[:2]
        writer = cv2.VideoWriter(
            str(video_path),
            cv2.VideoWriter_fourcc(*"MJPG"),
            5.0,
            (frame_width, frame_height),
        )
        assert writer.isOpened(), "无法创建测试视频"
        for _ in range(10):
            writer.write(sample_frame)
        writer.release()

        # 三个视频请求共用同一段临时视频：视频文件在最后一个请求结束前不删除
        try:
            with video_path.open("rb") as handle:
                video_response = client.post(
                    "/api/v1/eval/video",
                    files={"file": ("smoke.avi", handle, "video/x-msvideo")},
                    data={
                        "traceId": "smoke-video-trace",
                        "taskId": "SMOKE-VIDEO-001",
                        "apiConfigId": "1",
                        "sampleFps": "2",
                        "maxFrames": "6",
                        "includeTargets": "false",
                    },
                )
            with video_path.open("rb") as handle:
                no_track_response = client.post(
                    "/api/v1/eval/video",
                    files={"file": ("smoke.avi", handle, "video/x-msvideo")},
                    data={
                        "traceId": "smoke-video-notrack",
                        "taskId": "SMOKE-VIDEO-NOTRACK",
                        "apiConfigId": "1",
                        "sampleFps": "2",
                        "maxFrames": "6",
                        "tracking": "false",
                    },
                )
            # 带气温的视频请求：经验模式下必须给出天数
            with video_path.open("rb") as handle:
                temp_response = client.post(
                    "/api/v1/eval/video",
                    files={"file": ("smoke.avi", handle, "video/x-msvideo")},
                    data={
                        "traceId": "smoke-video-temp",
                        "taskId": "SMOKE-VIDEO-TEMP",
                        "apiConfigId": "1",
                        "sampleFps": "2",
                        "maxFrames": "6",
                        "meanTempC": "18",
                    },
                )
        finally:
            video_path.unlink(missing_ok=True)
        video_body = video_response.json()
        print("video:", video_response.status_code, video_body.get("code"), video_body.get("msg"))
        assert video_response.status_code == 200, video_body
        video_result = video_body["data"]["results"][0]
        assert video_result["resultStatus"] == "SUCCESS", video_result
        assert video_result["video"]["processedFrames"] == len(video_result["frames"])
        assert video_result["video"]["processedFrames"] == video_result["summary"]["processedFrames"]
        assert video_result["summary"]["processedFrames"] == 5, video_result["summary"]

        tracking = video_result["summary"].get("tracking")
        assert tracking is not None, video_result["summary"]
        assert tracking["enabled"] is True
        assert tracking["tracker"] == "bytetrack"
        assert tracking["uniqueFruits"] >= 1
        assert tracking["uniqueRipe"] >= 1
        print(
            "  视频: frames=%s ripe=%s unripe=%s ratio=%s costMs=%s"
            % (
                video_result["summary"]["processedFrames"],
                video_result["summary"]["ripeDetections"],
                video_result["summary"]["unripeDetections"],
                video_result["summary"]["harvestRatio"],
                video_result["costMs"],
            )
        )
        print(
            "  跟踪: totalTracks=%s uniqueFruits=%s uniqueRipe=%s uniqueUnripe=%s untracked=%s"
            % (
                tracking["totalTracks"],
                tracking["uniqueFruits"],
                tracking["uniqueRipe"],
                tracking["uniqueUnripe"],
                tracking["untrackedDetections"],
            )
        )

        no_track_body = no_track_response.json()
        print("video tracking off:", no_track_response.status_code, no_track_body.get("code"))
        assert no_track_response.status_code == 200, no_track_body
        assert "tracking" not in no_track_body["data"]["results"][0]["summary"]

        bad_video = client.post(
            "/api/v1/eval/video",
            files={"file": ("bad.txt", b"not a video", "text/plain")},
            data={"traceId": "smoke-video-bad", "taskId": "SMOKE-VIDEO-BAD", "apiConfigId": "1"},
        )
        print("video bad format:", bad_video.status_code, bad_video.json())
        assert bad_video.status_code == 400

        assert client.get("/debug/results/SMOKE-VIDEO-001").status_code == 200

        # 视频跟踪模式下必须给出产量预测；经验估算时带 note 与 calibrated=false
        yield_forecast = video_result["summary"].get("yieldForecast")
        assert yield_forecast is not None, video_result["summary"]
        assert yield_forecast["calibrated"] is False, yield_forecast
        assert "经验估算" in (yield_forecast.get("note") or ""), yield_forecast
        assert yield_forecast["trackedFruits"] >= 1, yield_forecast
        grades = video_result["summary"].get("grades")
        assert grades is not None, video_result["summary"]
        assert grades["greenDetections"] + grades["turningDetections"] + grades[
            "ripeDetections"
        ] == sum(item["ripeCount"] + item["unripeCount"] for item in video_result["frames"]), grades
        print(
            "  产量预测: trackedFruits=%s ripeNow=%s ready=%s yieldG=%s note=%s"
            % (
                yield_forecast["trackedFruits"],
                yield_forecast.get("ripeNow"),
                yield_forecast.get("readyWithinHorizon"),
                yield_forecast.get("projectedYieldG"),
                (yield_forecast.get("note") or "")[:24],
            )
        )

        # 带气温的视频请求：经验模式下必须给出天数
        temp_result = temp_response.json()["data"]["results"][0]
        temp_forecast = temp_result["summary"]["yieldForecast"]
        assert temp_forecast["meanTempC"] == 18, temp_forecast
        assert temp_forecast["dailyGdd"] == 15, temp_forecast
        assert temp_forecast["fruits"], temp_forecast
        assert all(f["daysToRipe"] is not None for f in temp_forecast["fruits"]), temp_forecast
        # 总重只在有可采果时给；部分果实估不出重量时标 yieldIsPartial
        assert "excludedFruits" in temp_forecast, temp_forecast
        assert "yieldIsPartial" in temp_forecast, temp_forecast
        if temp_forecast["excludedFruits"]:
            assert temp_forecast["yieldIsPartial"] is True, temp_forecast
            assert temp_forecast["projectedYieldG"] is not None, temp_forecast
            assert temp_forecast["projectedYieldUpperG"] > temp_forecast["projectedYieldG"]
            assert "只含已估重的果实" in temp_forecast["reason"], temp_forecast
        else:
            assert temp_forecast["yieldIsPartial"] is False, temp_forecast
            assert temp_forecast["projectedYieldG"] is not None, temp_forecast
        # 逐帧目标同样遵守估重契约（含拒估不得带数字）
        for frame in temp_result["frames"]:
            for target in frame.get("targets") or []:
                if target["targetCode"] not in {"RP", "UR"}:
                    continue
                has_weight = target.get("estimatedWeightG") is not None
                assert has_weight == bool(target.get("weightAvailable")), target
                if not has_weight and target.get("weightEstimateNote"):
                    assert "拒估" in target["weightEstimateNote"], target

        # 缺气温时不给天数（积温无法换算），但仍说明原因并保留逐果可观测事实。
        # 已成熟果的 daysToRipe=0 是事实而非预测，因此只断言"没有正的天数"。
        assert yield_forecast["fruits"], yield_forecast
        assert yield_forecast["reason"], yield_forecast
        assert yield_forecast["projectedYieldG"] is None, yield_forecast
        assert not [
            f for f in yield_forecast["fruits"] if (f["daysToRipe"] or 0) > 0
        ], yield_forecast

        _assert_off_mode(client.app.state.service)
        _assert_partial_yield(client.app.state.service)
        _assert_dashboard(client, single, temp_forecast)

        callbacks = client.get("/debug/callbacks", params={"limit": 10}).json()["data"]["items"]
        assert len(callbacks) >= 2, callbacks
        assert all(item["status"] == "local" for item in callbacks[:2])
        print("callbacks:", [(item["status"], item["payload"]["results"][0]["taskId"]) for item in callbacks[:2]])

        # ---- 历史数据预测（ML 回归，独立于检测链路）----
        # 把引擎切换到临时目录，避免往仓库 models/forecast/ 写入冒烟数据。
        forecast_root = Path(tempfile.mkdtemp(prefix="smoke_forecast_"))
        app.state.forecast = ForecastEngine(forecast_root)
        try:
            imported = client.post(
                "/api/v1/forecast/datasets",
                json={
                    "name": "smoke-history",
                    "dateColumn": "date",
                    "targetColumn": "yield",
                    "featureColumns": ["temp"],
                    "rows": _synthetic_history(),
                },
            )
            print("forecast import:", imported.status_code, imported.json().get("code"))
            assert imported.status_code == 200, imported.json()
            dataset_id = imported.json()["data"]["datasetId"]

            model_types = client.get("/api/v1/forecast/model-types").json()["data"]["models"]
            assert len(model_types) == 5, model_types
            print("forecast model-types:", [t["model"] for t in model_types])

            trained = client.post(
                "/api/v1/forecast/train",
                json={"datasetId": dataset_id, "model": "ridge", "lags": 3, "testRatio": 0.25},
            )
            print("forecast train:", trained.status_code, trained.json().get("code"))
            assert trained.status_code == 200, trained.json()
            model_id = trained.json()["data"]["modelId"]
            assert trained.json()["data"]["metrics"]["r2"] > 0.5, trained.json()["data"]["metrics"]

            predicted = client.post(
                "/api/v1/forecast/predict",
                json={
                    "modelId": model_id,
                    "mode": "horizon",
                    "horizon": 5,
                    "futureFeatures": {"temp": 20},
                },
            )
            print("forecast predict:", predicted.status_code, predicted.json().get("code"))
            assert predicted.status_code == 200, predicted.json()
            assert len(predicted.json()["data"]["predictions"]) == 5

            bad_train = client.post(
                "/api/v1/forecast/train",
                json={"datasetId": "no-such", "model": "ridge"},
            )
            print("forecast bad train:", bad_train.status_code, bad_train.json())
            assert bad_train.status_code == 400

            assert len(client.get("/api/v1/forecast/models").json()["data"]["models"]) == 1
            assert client.get(f"/api/v1/forecast/datasets/{dataset_id}").status_code == 200
            print("forecast listing ok")
        finally:
            shutil.rmtree(forecast_root, ignore_errors=True)

    print("\n✅ 冒烟测试全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
