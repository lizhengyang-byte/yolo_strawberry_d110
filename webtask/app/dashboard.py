"""首页看板聚合：把内存中的识别结果汇总成"今日可采收 / 成熟度构成 / 14 天预测"。

## 口径（界面与文档引用时以此为准）

- **数据来源**：只有本服务进程内存里的识别结果（`store.py`），重启即清空。
  没有结果时字段为 `null`/`0`，绝不回退演示数据。
- **"今日"**：按结果的 `finishedAt` 落在当天（服务所在机器的本地日期）筛选。
- **今日可采收**：图片结果里 `RP` 目标的估重之和，加上视频结果里**当前已成熟**
  （`daysToRipe = 0`）果实的估重之和。视频里"未来才成熟"的果实不算今天。
- **成熟度构成**：赛题三档（青果/转色果/成熟果），由颜色分数切档；视频按
  `trackId` 去重后计数。图片与视频、两段视频之间都可能拍到同一批果实，
  合计会重复计——`caveats` 里写明，界面同步展示。
- **14 天预测**：把每段视频的逐果 `daysToRipe` 按"第几天可采"分桶，
  逐桶累加果数与估重。桶 `0` 是今天，`k` 是第 `k` 天，共 `horizonDays + 1` 桶。
  只有带气温（`meanTempC`）的视频才有天数；没带气温的只贡献"今日可采"。
- **估算标记**：`estimation` 里带 `calibrated` 与中文说明。经验估算出的数字
  只能当趋势参考，界面必须在数字旁展示"经验估算·未标定"。

本模块是纯函数（输入已存储的结果字典），不碰模型、不碰磁盘，便于单测。
"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from typing import Iterable

from .empirical import MAX_PLAUSIBLE_WEIGHT_G

SCOPE = "仅统计本服务进程内存中的识别结果（重启即清空），按结果完成日期筛选今日"

CAVEATS = (
    "图片与视频、两段视频之间可能拍到同一批果实，合计会重复计",
    "视频去重只在单段视频内有效，镜头绕回或跨视频会重复计数",
)


def _number(value) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _is_video(payload: dict) -> bool:
    return "summary" in payload and "video" in payload


def _finished_date(payload: dict) -> date | None:
    raw = payload.get("finishedAt")
    if not raw:
        # 刚产生的结果理论上总带 finishedAt；缺失时按"今天"处理而不是丢弃
        return None
    try:
        return datetime.fromisoformat(raw).date()
    except ValueError:
        return None


def _empty_grades() -> dict[str, int]:
    return {"green": 0, "turning": 0, "ripe": 0}


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 1)


def build_dashboard(
    results: Iterable[dict],
    *,
    today: date,
    generated_at: datetime,
    estimation: dict,
    horizon_days: int,
) -> dict:
    """汇总识别结果。

    @param results 已存储的结果（单图 `ImageResult` 或视频 `VideoResult` 的字典）
    @param today 服务所在机器的本地日期
    @param estimation 估算状态：`mode` / `weightCalibrated` / `weightNote` /
        `yieldCalibrated` / `yieldNote`
    @param horizon_days 预测跨度（天），来自物候预测器
    """
    images = {"total": 0, "success": 0, "failed": 0, "today": 0}
    videos = {"total": 0, "success": 0, "failed": 0, "today": 0}

    image_grades = _empty_grades()
    video_grades = _empty_grades()

    img_yield = 0.0
    img_lower = 0.0
    img_upper = 0.0
    images_with_yield = 0
    images_unweighed = 0

    vid_yield = 0.0
    vid_lower = 0.0
    vid_upper = 0.0
    vid_unweighed_fruits = 0
    ripe_now_fruits = 0

    buckets: dict[int, dict[str, float]] = {}
    forecast_clips = 0
    forecast_fruits = 0
    forecast_ready = 0
    forecast_unweighed = 0
    temperatures: list[float] = []

    for payload in results:
        if not isinstance(payload, dict):
            continue
        is_video = _is_video(payload)
        counter = videos if is_video else images
        counter["total"] += 1
        if payload.get("resultStatus") != "SUCCESS":
            counter["failed"] += 1
            continue
        counter["success"] += 1

        finished = _finished_date(payload)
        if finished is not None and finished != today:
            continue
        counter["today"] += 1

        if not is_video:
            image_grades["green"] += int(payload.get("greenCount") or 0)
            image_grades["turning"] += int(payload.get("turningCount") or 0)
            image_grades["ripe"] += int(payload.get("ripeGradeCount") or 0)

            yield_g = _number(payload.get("estimatedYieldG"))
            if yield_g is not None:
                img_yield += yield_g
                img_lower += _number(payload.get("estimatedYieldLowerG")) or yield_g
                img_upper += _number(payload.get("estimatedYieldUpperG")) or yield_g
                images_with_yield += 1
            elif int(payload.get("ripeCount") or 0) > 0:
                # 有成熟果却没估出重量（拒估或缺像素尺度）：如实计数，不当 0
                images_unweighed += 1
            continue

        summary = payload.get("summary") or {}
        if summary.get("tracking"):
            grades = summary.get("grades") or {}
            video_grades["green"] += int(grades.get("uniqueGreen") or 0)
            video_grades["turning"] += int(grades.get("uniqueTurning") or 0)
            video_grades["ripe"] += int(grades.get("uniqueRipe") or 0)

        forecast = summary.get("yieldForecast") or {}
        fruits = forecast.get("fruits") or []
        if not fruits:
            continue

        has_days = any(fruit.get("daysToRipe") is not None for fruit in fruits)
        if has_days:
            forecast_clips += 1
            temp = _number(forecast.get("meanTempC"))
            if temp is not None and temp not in temperatures:
                temperatures.append(temp)

        for fruit in fruits:
            days = _number(fruit.get("daysToRipe"))
            weight = _number(fruit.get("weightG"))
            lower = _number(fruit.get("weightLowerG"))
            upper = _number(fruit.get("weightUpperG"))
            if lower is None:
                lower = weight
            if upper is None:
                upper = weight

            if days is not None and days <= 0:
                ripe_now_fruits += 1
                if weight is not None:
                    vid_yield += weight
                    vid_lower += lower or 0.0
                    vid_upper += upper or 0.0
                else:
                    # 未估出重量：点估计按 0 计，上界按文献实测上限补足
                    vid_unweighed_fruits += 1
                    vid_upper += MAX_PLAUSIBLE_WEIGHT_G
                if not has_days:
                    # 没带气温的视频只贡献"今日可采"，不参与天数分桶
                    continue

            if days is None or not fruit.get("readyWithinHorizon"):
                continue

            forecast_fruits += 1
            forecast_ready += 1
            index = min(horizon_days, max(0, math.ceil(days)))
            bucket = buckets.setdefault(
                index,
                {"fruits": 0.0, "unweighedFruits": 0.0, "yieldG": 0.0, "lowerG": 0.0, "upperG": 0.0},
            )
            bucket["fruits"] += 1
            if weight is not None:
                bucket["yieldG"] += weight
                bucket["lowerG"] += lower or 0.0
                bucket["upperG"] += upper or 0.0
            else:
                forecast_unweighed += 1
                bucket["unweighedFruits"] += 1
                bucket["upperG"] += MAX_PLAUSIBLE_WEIGHT_G

    # 没有可估重的果实时给 null，而不是 0：0 会被读成"今天没有可采收"
    images_yield = img_yield if images_with_yield else None
    images_lower = img_lower if images_with_yield else None
    images_upper = img_upper if images_with_yield else None
    videos_yield = vid_yield if ripe_now_fruits else None
    videos_lower = vid_lower if ripe_now_fruits else None
    videos_upper = vid_upper if ripe_now_fruits else None

    if images_yield is None and videos_yield is None:
        total_yield = total_lower = total_upper = None
    else:
        total_yield = (images_yield or 0.0) + (videos_yield or 0.0)
        total_lower = (images_lower or 0.0) + (videos_lower or 0.0)
        total_upper = (images_upper or 0.0) + (videos_upper or 0.0)

    days: list[dict] = []
    if forecast_clips:
        for index in range(horizon_days + 1):
            bucket = buckets.get(index)
            days.append(
                {
                    "day": index,
                    "date": (today + timedelta(days=index)).isoformat(),
                    "fruits": int(bucket["fruits"]) if bucket else 0,
                    "unweighedFruits": int(bucket["unweighedFruits"]) if bucket else 0,
                    "yieldG": round(bucket["yieldG"], 1) if bucket else 0.0,
                    "lowerG": round(bucket["lowerG"], 1) if bucket else 0.0,
                    "upperG": round(bucket["upperG"], 1) if bucket else 0.0,
                }
            )

    if forecast_clips:
        forecast_reason = ""
    elif ripe_now_fruits:
        forecast_reason = (
            "已有视频识别结果，但未提供未来平均气温（meanTempC），无法把积温换算为天数"
        )
    else:
        forecast_reason = "还没有带跟踪的视频识别结果，无法预测"

    return {
        "generatedAt": generated_at.isoformat(timespec="seconds"),
        "date": today.isoformat(),
        "scope": SCOPE,
        "caveats": list(CAVEATS),
        "estimation": estimation,
        "images": images,
        "videos": videos,
        "harvestToday": {
            "imagesG": _round(images_yield),
            "imagesLowerG": _round(images_lower),
            "imagesUpperG": _round(images_upper),
            "imagesWithYield": images_with_yield,
            "imagesUnweighed": images_unweighed,
            "videosG": _round(videos_yield),
            "videosLowerG": _round(videos_lower),
            "videosUpperG": _round(videos_upper),
            "videosRipeNow": ripe_now_fruits,
            "videosUnweighedFruits": vid_unweighed_fruits,
            "totalG": _round(total_yield),
            "lowerG": _round(total_lower),
            "upperG": _round(total_upper),
        },
        "grades": {
            "images": image_grades,
            "videos": video_grades,
            "total": {
                key: image_grades[key] + video_grades[key]
                for key in ("green", "turning", "ripe")
            },
        },
        "forecast": {
            "available": bool(forecast_clips),
            "calibrated": bool(estimation.get("yieldCalibrated")),
            "note": estimation.get("yieldNote"),
            "reason": forecast_reason,
            "horizonDays": horizon_days,
            "meanTempC": temperatures[0] if len(temperatures) == 1 else None,
            "temperatures": temperatures,
            "clips": forecast_clips,
            "trackedFruits": forecast_fruits,
            "ripeNow": ripe_now_fruits,
            "readyWithinHorizon": forecast_ready,
            "unweighedFruits": forecast_unweighed,
            "days": days,
            "totalG": _round(sum(item["yieldG"] for item in days)) if days else None,
            "lowerG": _round(sum(item["lowerG"] for item in days)) if days else None,
            "upperG": _round(sum(item["upperG"] for item in days)) if days else None,
        },
    }
