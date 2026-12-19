"""短期产量预测（物候/积温模型）。

## 问题

检测模型只给出"当前有多少成熟果、多少未成熟果"，而生产上要的是
"未来 N 天能收多少"。二者的桥梁是**成熟速率**：一个未成熟果还要几天成熟。

## 方法

草莓果实发育由温度驱动，文献中以有效积温（GDD）度量，本模块据此建模：

    剩余积温(度·日) = GDD_total · (1 - 发育进度)
    剩余天数        = 剩余积温 / (T_mean - T_base)

文献依据（`T_base = 3°C`）：

- MDPI Agronomy 2023, "Model Development of the Phenological Cycle from Flower to
  Fruit of Strawberries"：Tb=3°C，花到成熟全程 43–56 天，分 6 个阶段。
- 挪威田间试验（Opstad & Sønsteby 2008, Acta Agric. Scand. B 58:297–304,
  doi:10.1080/09064710701706283）：日均温超过 +3°C 的部分累加为度·日；
  开花到成熟在 15°C 下需 558 度·日、19°C 下需 536 度·日（折合约 46.5 天与
  33.5 天）。

## 发育进度怎么来

发育进度 `d ∈ [0,1]` 表示果实已完成多少积温积累。本模块把它与成熟度分数
关联：

    d = clip(offset + scale · (ripeness - 0.5), 0, 1)

其中 `ripeness` 来自 `webtask/app/ripeness.py` 的颜色标定（该分数与"果实
外观转色程度"相关，而非直接等于积温比例）。

**这组系数必须用田间跟踪数据标定**：对同一批果实连续观测，记录转色过程与
最终成熟日期，才能建立"颜色分数 → 已积累积温比例"的映射。在此之前，
`DevelopmentCalibration.calibrated` 为 False，模块**拒绝输出天数与产量数字**，
只返回未成熟果数量等可观测事实。

## 经验估算模式（未标定时出数）

赛题要求系统能报出产量，因此未标定时改用 `empirical.py` 里带文献出处的
系数出数（Jia 等 2016 的开花后天数分期 → 发育进度锚点，积温取文献值
536–558 度·日）。此时结果里 `calibrated=False` 并附 `PHENOLOGY_NOTE` 中文
说明，界面与接口同步标注"经验估算·未标定"。`ESTIMATION_MODE=off` 恢复
"未标定就拒绝出数"的旧行为。

## 不做的事

- 未标定时不静默出数：经验模式出的每个数字都带 `calibrated=false` 与说明；
- 不把检测类别直接当成发育进度：那只是外观分类；
- 不在标定范围外外推：超出标定温度或天数范围时标记 `extrapolated`；
  经验模式下跨度超过 14 天直接拒绝（锚点数据只覆盖到开花后 28 天）。

## 用法

    predictor = YieldPredictor()
    result = predictor.predict(targets=[...], mean_temp_c=18.0)
    if not result["calibrated"]:
        print(result["reason"])   # 明确告知缺什么
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import json

from .empirical import (
    HORIZON_DAYS_MAX,
    MAX_PLAUSIBLE_WEIGHT_G,
    PHENOLOGY_NOTE,
    PROGRESS_BAND,
    empirical_progress,
    empirical_progress_band,
)

logger = logging.getLogger(__name__)

DEFAULT_CALIBRATION_PATH = Path(__file__).resolve().parents[2] / "models" / "phenology.json"

# 文献值：草莓果实发育的基点温度（度·日计算的下限）
T_BASE_C = 3.0
# 开花到成熟所需积温（度·日），文献区间 536–558
GDD_TOTAL_RANGE = (536.0, 558.0)
GDD_TOTAL_DEFAULT = 547.0
# 低于该温度时果实基本停止发育，积温无法积累
MIN_EFFECTIVE_TEMP_C = 3.0
# 成熟度达到该值即视为当前可采收。与 ripeness.RipenessResult.stage 的"成熟"
# 阈值一致（该阈值下实测 ripe 纯度 0.997），避免"预测 0.4 天后可采"却不算已成熟。
RIPE_NOW_THRESHOLD = 0.95


@dataclass(frozen=True)
class DevelopmentCalibration:
    """颜色成熟度 → 发育进度的标定参数。"""

    offset: float
    """ripeness=0.5 对应的发育进度"""

    scale: float
    """ripeness 每变化 1.0 对应的发育进度变化量"""

    n_samples: int = 0
    r2: float = 0.0
    gdd_total: float = GDD_TOTAL_DEFAULT
    t_base_c: float = T_BASE_C
    temp_min_c: float | None = None
    """标定覆盖的温度范围；超出范围属于外推"""

    temp_max_c: float | None = None
    horizon_days: int = 14
    """标定验证过的预测跨度（天）"""

    source: str = ""

    @property
    def calibrated(self) -> bool:
        """样本量与拟合优度都达标才算标定过。"""
        return self.n_samples >= 20 and self.r2 >= 0.6

    def progress(self, ripeness: float) -> float:
        """由成熟度分数得到发育进度 0-1。"""
        return min(1.0, max(0.0, self.offset + self.scale * (ripeness - 0.5)))

    def extrapolated_temp(self, mean_temp_c: float) -> bool:
        if self.temp_min_c is None or self.temp_max_c is None:
            return False
        return not (self.temp_min_c <= mean_temp_c <= self.temp_max_c)

    def to_dict(self) -> dict:
        return {
            "offset": self.offset,
            "scale": self.scale,
            "n_samples": self.n_samples,
            "r2": self.r2,
            "gdd_total": self.gdd_total,
            "t_base_c": self.t_base_c,
            "temp_min_c": self.temp_min_c,
            "temp_max_c": self.temp_max_c,
            "horizon_days": self.horizon_days,
            "source": self.source,
            "calibrated": self.calibrated,
        }


@dataclass
class FruitProjection:
    """单个果实的成熟预测。"""

    track_id: int | None
    ripeness: float
    progress: float
    """发育进度 0-1"""

    remaining_gdd: float
    """剩余积温（度·日）"""

    days_to_ripe: float | None
    """预计还需天数；已成熟为 0"""

    ready_within_horizon: bool
    """是否在预测跨度内可采"""

    days_lower: float | None = None
    """天数假设带下界（经验模式：发育进度 ±PROGRESS_BAND）"""

    days_upper: float | None = None
    """天数假设带上界"""

    weight_g: float | None = None
    """该果的估重（克）。None 表示未估出（拒估或缺像素尺度），不是 0"""

    weight_lower_g: float | None = None
    weight_upper_g: float | None = None
    """估重假设带；未估出时为 None"""

    def to_dict(self) -> dict:
        payload = {
            "trackId": self.track_id,
            "ripeness": round(self.ripeness, 3),
            "progress": round(self.progress, 3),
            "remainingGdd": round(self.remaining_gdd, 1),
            "daysToRipe": None if self.days_to_ripe is None else round(self.days_to_ripe, 1),
            "readyWithinHorizon": self.ready_within_horizon,
            "weightG": None if self.weight_g is None else round(self.weight_g, 2),
            "weightLowerG": None if self.weight_lower_g is None else round(self.weight_lower_g, 2),
            "weightUpperG": None if self.weight_upper_g is None else round(self.weight_upper_g, 2),
        }
        if self.days_lower is not None and self.days_upper is not None:
            payload["daysToRipeLower"] = round(self.days_lower, 1)
            payload["daysToRipeUpper"] = round(self.days_upper, 1)
        return payload


@dataclass
class YieldPrediction:
    """一次产量预测的结果。"""

    calibrated: bool
    reason: str = ""
    horizon_days: int = 14
    mean_temp_c: float | None = None
    daily_gdd: float | None = None
    extrapolated: bool = False
    fruits: list[FruitProjection] = field(default_factory=list)
    ripe_now: int = 0
    ready_within_horizon: int = 0
    projected_yield_g: float | None = None
    """预测跨度内可采果实的总重（克）；需果重标定才可得"""

    note: str | None = None
    """经验估算模式的中文说明；标定模式下为 None"""

    projected_yield_lower_g: float | None = None
    projected_yield_upper_g: float | None = None
    """总重的假设带（由各果估重区间累加得到，不是统计置信区间）"""

    excluded_fruits: int = 0
    """未估出重量的可采果实数（拒估或缺少像素尺度）"""

    yield_is_partial: bool = False
    """总重是否只含已估重的果实（此时 `excluded_fruits` > 0，上界已按文献上限补足）"""

    def to_dict(self) -> dict:
        payload = {
            "calibrated": self.calibrated,
            "reason": self.reason,
            "note": self.note,
            "horizonDays": self.horizon_days,
            "meanTempC": self.mean_temp_c,
            "dailyGdd": None if self.daily_gdd is None else round(self.daily_gdd, 2),
            "extrapolated": self.extrapolated,
            "ripeNow": self.ripe_now,
            "readyWithinHorizon": self.ready_within_horizon,
            "projectedYieldG": (
                None if self.projected_yield_g is None else round(self.projected_yield_g, 1)
            ),
            "projectedYieldLowerG": (
                None
                if self.projected_yield_lower_g is None
                else round(self.projected_yield_lower_g, 1)
            ),
            "projectedYieldUpperG": (
                None
                if self.projected_yield_upper_g is None
                else round(self.projected_yield_upper_g, 1)
            ),
            "excludedFruits": self.excluded_fruits,
            "yieldIsPartial": self.yield_is_partial,
            "fruits": [fruit.to_dict() for fruit in self.fruits],
        }
        return payload


class YieldPredictor:
    """基于物候/积温的短期产量预测。"""

    def __init__(
        self,
        calibration_path: Path | str | None = None,
        *,
        estimation_mode: str = "auto",
    ) -> None:
        self.calibration_path = (
            Path(calibration_path) if calibration_path else DEFAULT_CALIBRATION_PATH
        )
        self.estimation_mode = estimation_mode
        self.calibration: DevelopmentCalibration | None = None
        self._load()

    def _load(self) -> None:
        if not self.calibration_path.is_file():
            logger.info(
                "未找到物候标定 %s，产量预测不可用（需田间跟踪数据标定）",
                self.calibration_path,
            )
            return
        try:
            raw = json.loads(self.calibration_path.read_text(encoding="utf-8"))
            self.calibration = DevelopmentCalibration(
                offset=float(raw["offset"]),
                scale=float(raw["scale"]),
                n_samples=int(raw.get("n_samples", 0)),
                r2=float(raw.get("r2", 0.0)),
                gdd_total=float(raw.get("gdd_total", GDD_TOTAL_DEFAULT)),
                t_base_c=float(raw.get("t_base_c", T_BASE_C)),
                temp_min_c=(
                    float(raw["temp_min_c"]) if raw.get("temp_min_c") is not None else None
                ),
                temp_max_c=(
                    float(raw["temp_max_c"]) if raw.get("temp_max_c") is not None else None
                ),
                horizon_days=int(raw.get("horizon_days", 14)),
                source=str(raw.get("source", "")),
            )
        except (KeyError, ValueError, TypeError, json.JSONDecodeError) as exc:
            logger.warning("物候标定 %s 解析失败，产量预测不可用: %s", self.calibration_path, exc)
            self.calibration = None

    @property
    def calibrated(self) -> bool:
        """是否走真实标定（否则出的是经验估算）。"""
        if self.estimation_mode == "empirical":
            return False
        return self.calibration is not None and self.calibration.calibrated

    @property
    def available(self) -> bool:
        """是否能出数（标定或经验估算任一可用）。"""
        if self.calibrated:
            return True
        return self.estimation_mode in {"auto", "empirical"}

    @property
    def horizon_days(self) -> int:
        """预测跨度（天）：标定时取验证过的跨度，否则取经验系数覆盖的上限。"""
        if self.calibrated and self.calibration is not None:
            return self.calibration.horizon_days
        return HORIZON_DAYS_MAX

    @property
    def reason(self) -> str:
        if self.estimation_mode == "off" or self.calibration is not None:
            if self.calibration is None:
                return (
                    "未找到物候标定文件，需先用田间跟踪数据标定"
                    "（同一批果实连续观测转色过程与成熟日期）"
                )
            if not self.calibration.calibrated:
                return (
                    f"物候标定不足（n={self.calibration.n_samples}, R2={self.calibration.r2:.2f}），"
                    "需≥20 样本且 R2≥0.6"
                )
        return ""

    def predict(
        self,
        fruits: list[dict],
        mean_temp_c: float | None = None,
        horizon_days: int | None = None,
    ) -> YieldPrediction:
        """预测未来 `horizon_days` 天内可采收的果实。

        @param fruits [{"ripeness": float, "trackId": int|None, "weightG": float|None,
            "weightLowerG": float|None, "weightUpperG": float|None}, ...]
        @param mean_temp_c 未来平均气温；缺失时无法把积温换算成天数
        @param horizon_days 预测跨度，默认取标定验证过的跨度
        """
        if self.calibrated and self.calibration is not None:
            return self._predict_calibrated(fruits, mean_temp_c, horizon_days)
        if self.estimation_mode in {"auto", "empirical"}:
            return self._predict_empirical(fruits, mean_temp_c, horizon_days)
        return YieldPrediction(calibrated=False, reason=self.reason)

    def _predict_calibrated(
        self,
        fruits: list[dict],
        mean_temp_c: float | None,
        horizon_days: int | None,
    ) -> YieldPrediction:
        calibration = self.calibration
        assert calibration is not None  # 调用方已判定

        horizon = horizon_days or calibration.horizon_days
        if horizon > calibration.horizon_days:
            return YieldPrediction(
                calibrated=False,
                reason=(
                    f"预测跨度 {horizon} 天超出标定验证范围 {calibration.horizon_days} 天，"
                    "拒绝外推"
                ),
            )

        if mean_temp_c is None:
            return YieldPrediction(
                calibrated=False,
                reason="缺少未来平均气温，无法把积温换算为天数",
                horizon_days=horizon,
            )

        daily_gdd = mean_temp_c - calibration.t_base_c
        if daily_gdd <= 0:
            return YieldPrediction(
                calibrated=False,
                reason=(
                    f"平均气温 {mean_temp_c}°C 不高于基点温度 {calibration.t_base_c}°C，"
                    "果实停止发育，无法预测"
                ),
                horizon_days=horizon,
                mean_temp_c=mean_temp_c,
                daily_gdd=daily_gdd,
            )

        projections: list[FruitProjection] = []
        ripe_now = 0
        ready = 0
        yield_g = 0.0
        yield_lower = 0.0
        yield_upper = 0.0
        yield_complete = True
        excluded = 0

        for fruit in fruits:
            ripeness = float(fruit.get("ripeness", 0.0))
            progress = calibration.progress(ripeness)
            remaining_gdd = calibration.gdd_total * (1.0 - progress)
            days = remaining_gdd / daily_gdd
            is_ripe = ripeness >= RIPE_NOW_THRESHOLD
            within = is_ripe or days <= horizon

            if is_ripe:
                ripe_now += 1
            if within:
                ready += 1
                weight = fruit.get("weightG")
                if weight is None:
                    yield_complete = False
                    excluded += 1
                else:
                    yield_g += float(weight)
                    lower = fruit.get("weightLowerG")
                    upper = fruit.get("weightUpperG")
                    yield_lower += float(weight if lower is None else lower)
                    yield_upper += float(weight if upper is None else upper)

            projections.append(
                FruitProjection(
                    track_id=fruit.get("trackId"),
                    ripeness=ripeness,
                    progress=progress,
                    remaining_gdd=remaining_gdd,
                    days_to_ripe=0.0 if is_ripe else days,
                    ready_within_horizon=within,
                    weight_g=None if fruit.get("weightG") is None else float(fruit["weightG"]),
                    weight_lower_g=(
                        None
                        if fruit.get("weightLowerG") is None
                        else float(fruit["weightLowerG"])
                    ),
                    weight_upper_g=(
                        None
                        if fruit.get("weightUpperG") is None
                        else float(fruit["weightUpperG"])
                    ),
                )
            )

        complete = bool(ready and yield_complete)
        reason = ""
        if excluded:
            reason = (
                f"{excluded} 个可采果实缺少估重，总重不完整，不出数；"
                "可参考 ripeNow/readyWithinHorizon 与逐果天数"
            )
        return YieldPrediction(
            calibrated=True,
            reason=reason,
            horizon_days=horizon,
            mean_temp_c=mean_temp_c,
            daily_gdd=daily_gdd,
            extrapolated=calibration.extrapolated_temp(mean_temp_c),
            fruits=projections,
            ripe_now=ripe_now,
            ready_within_horizon=ready,
            # 只有每个可采果实都有重量时才给总重，否则宁缺勿滥
            projected_yield_g=yield_g if complete else None,
            projected_yield_lower_g=yield_lower if complete else None,
            projected_yield_upper_g=yield_upper if complete else None,
            excluded_fruits=excluded,
        )

    def _predict_empirical(
        self,
        fruits: list[dict],
        mean_temp_c: float | None,
        horizon_days: int | None,
    ) -> YieldPrediction:
        """经验系数预测（文献锚点，未经本项目标定）。

        始终 `calibrated=False` 并带 `PHENOLOGY_NOTE`。缺少气温、或气温不高于
        基点温度时**不给天数**——积温换算不了，这不属于"估不准"而是"算不出来"；
        但逐果的可观测事实（成熟度、已成熟与否）照常返回，不因此清空。

        有可采果实未估出重量时总重照常给出，但标 `yieldIsPartial=true`：
        点估计与下界只含已估重的果实，上界按文献实测上限把未估重的果实补足。
        """
        horizon = horizon_days or HORIZON_DAYS_MAX
        if horizon > HORIZON_DAYS_MAX:
            return YieldPrediction(
                calibrated=False,
                reason=(
                    f"预测跨度 {horizon} 天超出经验系数覆盖范围 {HORIZON_DAYS_MAX} 天"
                    "（锚点数据只覆盖到开花后 28 天），拒绝外推"
                ),
                note=PHENOLOGY_NOTE,
                horizon_days=horizon,
            )

        # daily_gdd 为 None 表示"算不出天数"；<=0 表示果实停止发育
        daily_gdd: float | None = None
        no_days_reason = "缺少未来平均气温（meanTempC），无法把积温换算为天数"
        if mean_temp_c is not None:
            daily_gdd = mean_temp_c - T_BASE_C
            if daily_gdd <= 0:
                no_days_reason = (
                    f"平均气温 {mean_temp_c}°C 不高于基点温度 {T_BASE_C}°C，"
                    "果实停止发育，无法预测"
                )
            else:
                no_days_reason = ""

        projections: list[FruitProjection] = []
        ripe_now = 0
        ready = 0
        yield_g = 0.0
        yield_lower = 0.0
        yield_upper = 0.0
        excluded = 0

        for fruit in fruits:
            ripeness = float(fruit.get("ripeness", 0.0))
            progress = empirical_progress(ripeness)
            remaining_gdd = GDD_TOTAL_DEFAULT * (1.0 - progress)
            is_ripe = ripeness >= RIPE_NOW_THRESHOLD

            days: float | None = None
            days_lower: float | None = None
            days_upper: float | None = None
            if daily_gdd is not None and daily_gdd > 0:
                low_progress, high_progress = empirical_progress_band(ripeness)
                days = remaining_gdd / daily_gdd
                days_upper = GDD_TOTAL_DEFAULT * (1.0 - low_progress) / daily_gdd
                days_lower = GDD_TOTAL_DEFAULT * (1.0 - high_progress) / daily_gdd

            # 没有天数时只有"已成熟"是确定可采的，其余无法判断
            within = is_ripe or (days is not None and days <= horizon)

            if is_ripe:
                ripe_now += 1
            if within:
                ready += 1
                weight = fruit.get("weightG")
                if weight is None:
                    excluded += 1
                else:
                    yield_g += float(weight)
                    lower = fruit.get("weightLowerG")
                    upper = fruit.get("weightUpperG")
                    yield_lower += float(weight if lower is None else lower)
                    yield_upper += float(weight if upper is None else upper)

            projections.append(
                FruitProjection(
                    track_id=fruit.get("trackId"),
                    ripeness=ripeness,
                    progress=progress,
                    remaining_gdd=remaining_gdd,
                    days_to_ripe=0.0 if is_ripe else days,
                    ready_within_horizon=within,
                    days_lower=0.0 if is_ripe else days_lower,
                    days_upper=0.0 if is_ripe else days_upper,
                    weight_g=None if fruit.get("weightG") is None else float(fruit["weightG"]),
                    weight_lower_g=(
                        None
                        if fruit.get("weightLowerG") is None
                        else float(fruit["weightLowerG"])
                    ),
                    weight_upper_g=(
                        None
                        if fruit.get("weightUpperG") is None
                        else float(fruit["weightUpperG"])
                    ),
                )
            )

        # 天数算不出来时不报总重：跨度内可采的果数本身就不确定。
        partial = bool(excluded)
        if partial:
            # 未估出重量的果实：点估计与下界按 0 计，上界按文献实测上限补足，
            # 让"部分果实"的总重不会被当成全量，也不会被悄悄少算。
            yield_upper += excluded * MAX_PLAUSIBLE_WEIGHT_G
        complete = bool(ready and not no_days_reason)
        reason = no_days_reason
        if not reason and partial:
            reason = (
                f"{excluded} 个可采果实未估出重量（超出文献实测果重上限或缺少像素尺度），"
                "总重只含已估重的果实，上界已按文献实测上限补足"
            )
        return YieldPrediction(
            calibrated=False,
            reason=reason,
            note=PHENOLOGY_NOTE,
            horizon_days=horizon,
            mean_temp_c=mean_temp_c,
            daily_gdd=daily_gdd,
            extrapolated=(
                mean_temp_c is not None and not (5.0 <= mean_temp_c <= 30.0)
            ),
            fruits=projections,
            ripe_now=ripe_now,
            ready_within_horizon=ready,
            projected_yield_g=yield_g if complete else None,
            projected_yield_lower_g=yield_lower if complete else None,
            projected_yield_upper_g=yield_upper if complete else None,
            excluded_fruits=excluded,
            yield_is_partial=partial,
        )

    def info(self) -> dict:
        return {
            "available": self.available,
            "calibrated": self.calibrated,
            "estimationMode": self.estimation_mode,
            "reason": self.reason,
            "note": None if self.calibrated else (PHENOLOGY_NOTE if self.available else None),
            "calibration": self.calibration.to_dict() if self.calibration else None,
            "literature": {
                "t_base_c": T_BASE_C,
                "gdd_total_range": list(GDD_TOTAL_RANGE),
                "progress_band": PROGRESS_BAND,
                "sources": [
                    "MDPI Agronomy 13(10):2489 (2023) - Tb=3C, 43-56 days flower to ripe",
                    "Opstad & Sonsteby (2008) Acta Agric. Scand. B 58:297-304, "
                    "doi:10.1080/09064710701706283 - Tb=3C, 558 degree-days at 15C "
                    "and 536 at 19C from flowering to ripening",
                    "Jia et al. 2016, Plant Biotechnol. J. 14(10):2045-2065 - "
                    "strawberry fruit stages at 7/13/16/19/22/25/28 days after anthesis",
                ],
            },
        }
