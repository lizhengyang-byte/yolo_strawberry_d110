"""用真实田间视频端到端跑一遍视频识别接口，并核对估重的合理性。

为什么需要这个脚本：视频路径的估重靠"自标定像素尺度"（图中成熟果短边中位数
= 文献均值果宽 28.6 mm）。手持相机边走边拍时，整段视频共用一个尺度会把近处
的果算成几百克一颗。本脚本对上传结果做三件事：

1. 汇总接口返回的跟踪、去重、产量预测与赛题三档统计；
2. 核对每帧、每果的估重是否落在文献实测范围（4.2–33.0 g）内；
3. 把完整结果写到 JSON，供文档引用真实数字。

用法（项目根目录）：

    python -m tools.field_video_e2e --video <视频路径> \\
        --out doc/field_e2e_result.json --temp 18

脚本直接驱动 FastAPI 应用（TestClient），不需要先起服务；视频按原文件上传，
不会被改动。
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from webtask.app.main import app  # noqa: E402

# 文献实测果重范围（g），Horticulturae 2025, 11(11):1281
LITERATURE_MIN_G = 4.2
LITERATURE_MAX_G = 33.0


def run(
    video: Path,
    *,
    sample_fps: float,
    max_frames: int,
    temp: float | None,
    api_config_id: int,
) -> dict:
    if not video.is_file():
        raise SystemExit(f"视频不存在: {video}")

    data = {
        "traceId": "field-e2e",
        "taskId": "FIELD-E2E-001",
        "apiConfigId": str(api_config_id),
        "sampleFps": str(sample_fps),
        "maxFrames": str(max_frames),
        "includeTargets": "true",
        "tracking": "true",
    }
    if temp is not None:
        data["meanTempC"] = str(temp)

    with TestClient(app) as client:
        started = time.perf_counter()
        with video.open("rb") as handle:
            response = client.post(
                "/api/v1/eval/video",
                files={"file": (video.name, handle, "video/mp4")},
                data=data,
            )
        wall_s = time.perf_counter() - started
        body = response.json()

    if response.status_code != 200 or body.get("code") != 200:
        raise SystemExit(f"接口返回失败: {response.status_code} {body}")

    result = body["data"]["results"][0]
    if result.get("resultStatus") != "SUCCESS":
        raise SystemExit(f"识别失败: {result.get('errorCode')} {result.get('errorMsg')}")

    summary = result["summary"]
    frames = result["frames"]
    forecast = summary.get("yieldForecast") or {}

    # ---- 逐帧估重核对 ----
    detection_weights: list[float] = []
    refused = 0
    fruit_detections = 0
    for frame in frames:
        for target in frame.get("targets") or []:
            if target["targetCode"] not in {"RP", "UR"}:
                continue
            fruit_detections += 1
            weight = target.get("estimatedWeightG")
            if weight is None:
                refused += 1
            else:
                detection_weights.append(float(weight))

    # ---- 按 trackId 聚合（中位数，与服务端口径一致）----
    by_track: dict[int, list[float]] = {}
    for frame in frames:
        for target in frame.get("targets") or []:
            if target["targetCode"] not in {"RP", "UR"} or target.get("trackId") is None:
                continue
            weight = target.get("estimatedWeightG")
            if weight is not None:
                by_track.setdefault(target["trackId"], []).append(float(weight))
    track_weights = [statistics.median(values) for values in by_track.values()]

    def describe(values: list[float]) -> dict | None:
        if not values:
            return None
        ordered = sorted(values)
        return {
            "count": len(ordered),
            "min": round(ordered[0], 2),
            "median": round(statistics.median(ordered), 2),
            "mean": round(sum(ordered) / len(ordered), 2),
            "max": round(ordered[-1], 2),
            "aboveLiteratureMax": sum(1 for v in ordered if v > LITERATURE_MAX_G),
            "belowLiteratureMin": sum(1 for v in ordered if v < LITERATURE_MIN_G),
        }

    report = {
        "video": {
            "name": video.name,
            "sizeBytes": video.stat().st_size,
            "width": result["video"]["width"],
            "height": result["video"]["height"],
            "fps": result["video"].get("fps"),
            "durationMs": result["video"].get("durationMs"),
            "totalFrames": result["video"].get("totalFrames"),
        },
        "request": {
            "sampleFps": sample_fps,
            "maxFrames": max_frames,
            "tracking": True,
            "meanTempC": temp,
            "apiConfigId": api_config_id,
        },
        "modelVersion": result["modelVersion"],
        "wallSeconds": round(wall_s, 2),
        "costMs": result["costMs"],
        "processedFrames": result["video"]["processedFrames"],
        "actualSampleFps": result["video"]["sampleFps"],
        "fpsThroughput": round(
            result["video"]["processedFrames"] / wall_s, 2
        ),
        "summary": {
            "totalDetections": summary["totalDetections"],
            "ripeDetections": summary["ripeDetections"],
            "unripeDetections": summary["unripeDetections"],
            "stemDetections": summary["stemDetections"],
            "harvestRatio": summary["harvestRatio"],
            "tracking": summary.get("tracking"),
            "grades": summary.get("grades"),
        },
        "weights": {
            "literatureRangeG": [LITERATURE_MIN_G, LITERATURE_MAX_G],
            "fruitDetections": fruit_detections,
            "refusedDetections": refused,
            "perDetection": describe(detection_weights),
            "perTrack": describe(track_weights),
        },
        "yieldForecast": forecast,
    }
    return report


def print_report(report: dict) -> None:
    video = report["video"]
    summary = report["summary"]
    weights = report["weights"]
    forecast = report["yieldForecast"]
    tracking = summary.get("tracking") or {}
    grades = summary.get("grades") or {}

    print(
        "视频: %s %dx%d %s fps %s ms, %.1f MB"
        % (
            video["name"],
            video["width"],
            video["height"],
            video["fps"],
            video["durationMs"],
            video["sizeBytes"] / 1024 / 1024,
        )
    )
    print(
        "处理: %d 帧 (sampleFps=%s) wall=%.2fs costMs=%d 吞吐=%.1f 帧/秒"
        % (
            report["processedFrames"],
            report["actualSampleFps"],
            report["wallSeconds"],
            report["costMs"],
            report["fpsThroughput"],
        )
    )
    print(
        "检测: 总 %d / 成熟 %d / 未成熟 %d / 果梗 %d, harvestRatio=%s"
        % (
            summary["totalDetections"],
            summary["ripeDetections"],
            summary["unripeDetections"],
            summary["stemDetections"],
            summary["harvestRatio"],
        )
    )
    print(
        "跟踪: totalTracks=%s uniqueFruits=%s uniqueRipe=%s uniqueUnripe=%s"
        % (
            tracking.get("totalTracks"),
            tracking.get("uniqueFruits"),
            tracking.get("uniqueRipe"),
            tracking.get("uniqueUnripe"),
        )
    )
    print(
        "三档(逐帧): 青果=%s 转色果=%s 成熟果=%s | 去重: 青果=%s 转色果=%s 成熟果=%s"
        % (
            grades.get("greenDetections"),
            grades.get("turningDetections"),
            grades.get("ripeDetections"),
            grades.get("uniqueGreen"),
            grades.get("uniqueTurning"),
            grades.get("uniqueRipe"),
        )
    )
    for label, key in (("逐次检测", "perDetection"), ("按果去重", "perTrack")):
        stats = weights[key]
        if stats is None:
            print("%s估重: 无" % label)
            continue
        print(
            "%s估重(g): n=%d min=%.1f med=%.1f mean=%.1f max=%.1f "
            "| >%.1f g: %d | <%.1f g: %d"
            % (
                label,
                stats["count"],
                stats["min"],
                stats["median"],
                stats["mean"],
                stats["max"],
                LITERATURE_MAX_G,
                stats["aboveLiteratureMax"],
                LITERATURE_MIN_G,
                stats["belowLiteratureMin"],
            )
        )
    print(
        "拒估: %d / %d 次果实检测（超出文献实测上限 %.1f g）"
        % (weights["refusedDetections"], weights["fruitDetections"], LITERATURE_MAX_G)
    )
    print(
        "产量预测: calibrated=%s trackedFruits=%s ripeNow=%s ready=%s excluded=%s "
        "yieldG=%s band=[%s, %s]"
        % (
            forecast.get("calibrated"),
            forecast.get("trackedFruits"),
            forecast.get("ripeNow"),
            forecast.get("readyWithinHorizon"),
            forecast.get("excludedFruits"),
            forecast.get("projectedYieldG"),
            forecast.get("projectedYieldLowerG"),
            forecast.get("projectedYieldUpperG"),
        )
    )
    if forecast.get("reason"):
        print("  reason: %s" % forecast["reason"])
    if forecast.get("note"):
        print("  note: %s" % forecast["note"])
    fruits = forecast.get("fruits") or []
    days = [f["daysToRipe"] for f in fruits if f.get("daysToRipe") is not None]
    if days:
        print(
            "  逐果天数: n=%d min=%.1f med=%.1f max=%.1f"
            % (len(days), min(days), statistics.median(days), max(days))
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="真实田间视频端到端识别")
    parser.add_argument("--video", required=True, help="视频路径（原文件上传，不会被改动）")
    parser.add_argument("--out", default=None, help="结果 JSON 输出路径")
    parser.add_argument("--sample-fps", type=float, default=5.0)
    parser.add_argument("--max-frames", type=int, default=120)
    parser.add_argument(
        "--temp", type=float, default=None, help="未来平均气温（°C）；不给则预测不出天数"
    )
    parser.add_argument("--api-config-id", type=int, default=1)
    args = parser.parse_args()

    report = run(
        Path(args.video),
        sample_fps=args.sample_fps,
        max_frames=args.max_frames,
        temp=args.temp,
        api_config_id=args.api_config_id,
    )
    print_report(report)

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print("结果已写入: %s" % out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
