"""单果重估计模块。

背景：原实现用 `外接矩形面积 × 固定系数` 估重，存在三个问题：
1. 外接矩形面积系统性高估（草莓为圆锥形），遮挡果实的矩形几乎不变；
2. 未考虑相机距离，机器人移动相机下像素面积随距离变化；
3. 未标定时系数为 0，接口静默不返回重量。

改进后的模型：

    果重(g) = a · area_cm2 ^ b · (1 + c · (ripeness - 0.5)) + d

其中 `area_cm2` 是**分割掩码的真实面积**（而非外接矩形），由像素面积经
相机标定换算为物理面积：

    area_cm2 = pixel_area · (distance_m / focal_px)^2

若没有标定数据，模块明确返回 `calibrated=False` 与 `None`，而不是编造数字。

标定流程见 `tools/calibrate_weight.py`：采集 (图像, 实测重量) 配对样本，
拟合上式并写出 `models/weight_model.json`，本模块启动时自动加载。

没有标定文件时，`ESTIMATION_MODE` 为 `auto`/`empirical` 会改用
`empirical.py` 里带文献出处的经验系数出数（`estimate_empirical`），
每个数字都带 `weightCalibrated=False` 与中文说明；`ESTIMATION_MODE=off`
则恢复"未标定就不出数"。
"""

from __future__ import annotations

import json
import logging
import math
from dataclasses import dataclass
from pathlib import Path

from .empirical import ESTIMATE_NOTE, empirical_weight

logger = logging.getLogger(__name__)

DEFAULT_MODEL_PATH = Path(__file__).resolve().parents[2] / "models" / "weight_model.json"


@dataclass(frozen=True)
class WeightModel:
    """拟合后的果重回归模型及其不确定度。"""

    a: float
    b: float
    c: float
    d: float
    residual_std: float
    r2: float
    n_samples: int
    species: str = "strawberry"
    area_source: str = "segmentation_mask"
    area_min_cm2: float | None = None
    """标定样本的面积范围；超出范围属于外推，预测区间应显著变宽"""

    area_max_cm2: float | None = None

    @property
    def calibrated(self) -> bool:
        return self.n_samples >= 10 and self.r2 >= 0.5

    def predict(self, area_cm2: float, ripeness: float | None = None) -> float:
        """预测单果重（克）。

        @param area_cm2 果实真实面积（平方厘米）
        @param ripeness 0-1 的成熟度，None 时按 0.5 处理
        """
        if area_cm2 <= 0:
            return 0.0
        ripe = 0.5 if ripeness is None else min(1.0, max(0.0, ripeness))
        return self.a * (area_cm2**self.b) * (1.0 + self.c * (ripe - 0.5)) + self.d

    def extrapolation(self, area_cm2: float) -> float:
        """外推程度：0 表示在标定范围内，>0 表示超出多少个标定跨度。

        标定范围外的幂函数外推误差增长很快，区间必须随之放宽，否则会给出
        看似精确、实则不可信的数字。
        """
        if self.area_min_cm2 is None or self.area_max_cm2 is None:
            return 0.0
        span = self.area_max_cm2 - self.area_min_cm2
        if span <= 0:
            return 0.0
        if area_cm2 < self.area_min_cm2:
            return (self.area_min_cm2 - area_cm2) / span
        if area_cm2 > self.area_max_cm2:
            return (area_cm2 - self.area_max_cm2) / span
        return 0.0

    def interval(self, area_cm2: float, ripeness: float | None = None, z: float = 1.96) -> tuple[float, float]:
        """95% 预测区间（克）。

        基础宽度取 `z · residual_std`；超出标定面积范围时按外推程度线性加宽
        （每外推一个标定跨度，宽度增加一倍）。
        """
        mean = self.predict(area_cm2, ripeness)
        margin = z * self.residual_std * (1.0 + 2.0 * self.extrapolation(area_cm2))
        return max(0.0, mean - margin), mean + margin

    def to_dict(self) -> dict:
        return {
            "a": self.a,
            "b": self.b,
            "c": self.c,
            "d": self.d,
            "residual_std": self.residual_std,
            "r2": self.r2,
            "n_samples": self.n_samples,
            "species": self.species,
            "area_source": self.area_source,
            "area_min_cm2": self.area_min_cm2,
            "area_max_cm2": self.area_max_cm2,
        }


@dataclass(frozen=True)
class CameraCalibration:
    """相机内参与工作距离，用于像素面积到物理面积的换算。

    `focal_px` 可由内参矩阵 fx 得到；`distance_m` 为相机到果实的距离。
    两者任一缺失时无法换算物理面积，估重不可用。
    """

    focal_px: float | None = None
    distance_m: float | None = None

    @property
    def valid(self) -> bool:
        return bool(self.focal_px and self.distance_m and self.focal_px > 0 and self.distance_m > 0)

    def pixel_to_cm2(self, pixel_area: float) -> float | None:
        """像素面积 → 平方厘米。"""
        if not self.valid or pixel_area <= 0:
            return None
        # 每个像素对应的物理边长（米）= distance / focal
        pixel_size_m = self.distance_m / self.focal_px  # type: ignore[operator]
        return pixel_area * (pixel_size_m**2) * 1e4


class WeightEstimator:
    """果重估计器：组合回归模型与相机标定。

    两种出数方式：

    - **标定**（`models/weight_model.json` 存在且达标 + 相机参数有效）：
      走回归模型，返回的 `weightCalibrated=True`。
    - **经验估算**（`estimation_mode` 不为 `off` 且无标定）：用 `empirical.py`
      里带出处的文献系数（密度 0.93 g/cm³、果厚/果宽 0.90、参考果宽 28.6 mm）
      出数，`weightCalibrated=False`，并附中文说明。系数出处见该模块。

    `estimation_mode="off"` 时恢复旧行为：未标定一律返回 `None`，不编造数字。
    """

    def __init__(
        self,
        model_path: Path | str | None = None,
        *,
        estimation_mode: str = "auto",
        camera_focal_px: float | None = None,
        camera_distance_m: float | None = None,
    ) -> None:
        self.model_path = Path(model_path) if model_path else DEFAULT_MODEL_PATH
        self.estimation_mode = estimation_mode
        self.model: WeightModel | None = None
        self.camera = CameraCalibration()
        self._focal_px = camera_focal_px
        self._distance_m = camera_distance_m
        self._load()

    def _load(self) -> None:
        # 相机参数可来自环境变量（部署时最常见），也可用标定文件里记录的值。
        if self._focal_px or self._distance_m:
            self.camera = CameraCalibration(
                focal_px=self._focal_px,
                distance_m=self._distance_m,
            )

        if not self.model_path.is_file():
            logger.info("未找到果重模型 %s，估重不可用（需先标定）", self.model_path)
            return

        try:
            raw = json.loads(self.model_path.read_text(encoding="utf-8"))
            self.model = WeightModel(
                a=float(raw["a"]),
                b=float(raw["b"]),
                c=float(raw.get("c", 0.0)),
                d=float(raw.get("d", 0.0)),
                residual_std=float(raw["residual_std"]),
                r2=float(raw["r2"]),
                n_samples=int(raw["n_samples"]),
                species=str(raw.get("species", "strawberry")),
                area_source=str(raw.get("area_source", "segmentation_mask")),
                area_min_cm2=(
                    float(raw["area_min_cm2"]) if raw.get("area_min_cm2") is not None else None
                ),
                area_max_cm2=(
                    float(raw["area_max_cm2"]) if raw.get("area_max_cm2") is not None else None
                ),
            )
            camera = raw.get("camera") or {}
            # 环境变量优先；标定文件只补缺，不覆盖部署配置
            if not (self._focal_px and self._distance_m):
                self.camera = CameraCalibration(
                    focal_px=self._focal_px or camera.get("focal_px"),
                    distance_m=self._distance_m or camera.get("distance_m"),
                )
            logger.info(
                "已加载果重模型: R2=%.3f, n=%d, area_source=%s",
                self.model.r2,
                self.model.n_samples,
                self.model.area_source,
            )
        except (KeyError, ValueError, TypeError, json.JSONDecodeError) as exc:
            logger.warning("果重模型 %s 解析失败，估重不可用: %s", self.model_path, exc)
            self.model = None

    @property
    def available(self) -> bool:
        """是否能出数（标定或经验估算任一可用）。"""
        if self.calibrated:
            return True
        return self.estimation_mode in {"auto", "empirical"}

    @property
    def calibrated(self) -> bool:
        """是否走真实标定模型（否则出的是经验估算）。"""
        if self.estimation_mode == "empirical":
            return False
        return bool(self.model and self.model.calibrated and self.camera.valid)

    @property
    def reason(self) -> str:
        """不出数的原因（用于接口提示）。"""
        if self.estimation_mode == "off":
            if self.model is None:
                return "未找到果重标定模型，请先运行 tools/calibrate_weight.py"
            if not self.model.calibrated:
                return f"果重模型标定不足（R2={self.model.r2:.2f}, n={self.model.n_samples}），需≥10 样本且 R2≥0.5"
            if not self.camera.valid:
                return "缺少相机标定参数（focal_px / distance_m），无法将像素面积换算为物理面积"
        return ""

    def estimate(
        self,
        pixel_area: float,
        ripeness: float | None = None,
        distance_m: float | None = None,
    ) -> dict | None:
        """标定模型估重。

        @param pixel_area 分割掩码的像素面积（非外接矩形）
        @param ripeness 0-1 成熟度
        @param distance_m 本次观测的相机距离，可覆盖标定默认值
        @returns 估重结果；未标定时返回 None（经验估算走 `estimate_empirical`）
        """
        if not self.calibrated or self.model is None:
            return None

        camera = self.camera
        if distance_m and distance_m > 0:
            camera = CameraCalibration(focal_px=camera.focal_px, distance_m=distance_m)

        area_cm2 = camera.pixel_to_cm2(pixel_area)
        if area_cm2 is None:
            return None

        lower, upper = self.model.interval(area_cm2, ripeness)
        return {
            "estimatedWeightG": round(self.model.predict(area_cm2, ripeness), 2),
            "weightLowerG": round(lower, 2),
            "weightUpperG": round(upper, 2),
            "areaCm2": round(area_cm2, 2),
            # 置信度取模型 R²，反映标定质量而非单次预测概率
            "weightConfidence": round(self.model.r2, 3),
            "extrapolated": self.model.extrapolation(area_cm2) > 0,
        }

    def mm_per_px(self, distance_m: float | None = None) -> float | None:
        """像素尺度（毫米/像素），仅相机内参与工作距离都已知时可得。"""
        camera = self.camera
        if distance_m and distance_m > 0:
            camera = CameraCalibration(focal_px=camera.focal_px, distance_m=distance_m)
        if not camera.valid:
            return None
        return camera.distance_m / camera.focal_px * 1000.0  # type: ignore[operator]

    def estimate_empirical(
        self,
        bbox_width_px: float,
        bbox_height_px: float,
        *,
        reference_width_px: float | None = None,
        scale_label: str = "median_fruit_width",
        distance_m: float | None = None,
    ) -> dict | None:
        """经验估算单果重（文献系数，未经本项目标定）。

        @param reference_width_px 本图/本段视频成熟果短边中位数（像素），
            用于自标定像素尺度；相机参数可用时忽略
        @param scale_label 自标定尺度的来源标记；`_few` 后缀表示中位数由过少
            的成熟果算出，假设带已相应放宽
        """
        if self.estimation_mode == "off":
            return None
        result = empirical_weight(
            bbox_width_px,
            bbox_height_px,
            mm_per_px=self.mm_per_px(distance_m),
            reference_width_px=reference_width_px,
            scale_label=scale_label,
        )
        return result.to_dict() if result else None

    def info(self) -> dict:
        """标定状态，供接口与前端展示。"""
        return {
            "available": self.available,
            "calibrated": self.calibrated,
            "estimationMode": self.estimation_mode,
            "reason": self.reason,
            "note": None if self.calibrated else (ESTIMATE_NOTE if self.available else None),
            "model": self.model.to_dict() if self.model else None,
            "camera": {
                "focal_px": self.camera.focal_px,
                "distance_m": self.camera.distance_m,
                "valid": self.camera.valid,
            },
        }


def area_from_bbox(width: int, height: int, fill_ratio: float | None = None) -> float:
    """由外接矩形估算果实像素面积（无分割模型时的降级方案）。

    草莓近似椭球，正对相机的投影面积约为外接矩形的 π/4 ≈ 0.785 倍。
    有分割掩码时应直接使用掩码面积，勿用本函数。

    @param fill_ratio 实测的掩码面积/矩形面积之比；None 时用 0.785
    """
    if width <= 0 or height <= 0:
        return 0.0
    ratio = 0.785 if fill_ratio is None else min(1.0, max(0.05, fill_ratio))
    return float(width) * float(height) * ratio


def validate_model_file(path: Path | str) -> list[str]:
    """校验果重模型文件，返回问题列表（空表示通过）。"""
    issues: list[str] = []
    file_path = Path(path)

    if not file_path.is_file():
        return [f"文件不存在: {file_path}"]

    try:
        raw = json.loads(file_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"JSON 解析失败: {exc}"]

    for key in ("a", "b", "residual_std", "r2", "n_samples"):
        if key not in raw:
            issues.append(f"缺少字段: {key}")

    if not issues:
        if raw["b"] <= 0 or raw["b"] > 2:
            issues.append(f"指数 b={raw['b']} 超出合理范围 (0, 2]")
        if not 0 <= raw["r2"] <= 1:
            issues.append(f"R2={raw['r2']} 超出 [0, 1]")
        if raw["residual_std"] < 0:
            issues.append("residual_std 不能为负")
        if raw["n_samples"] < 10:
            issues.append(f"标定样本 {raw['n_samples']} < 10，模型不可用")
        if not math.isfinite(raw["a"]) or raw["a"] <= 0:
            issues.append(f"系数 a={raw['a']} 非法")

    return issues
