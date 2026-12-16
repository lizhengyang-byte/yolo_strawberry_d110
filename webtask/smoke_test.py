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


def main() -> int:
    image = _first_val_image()
    print(f"测试图片: {image}")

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
