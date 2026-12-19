"""果实成熟度估计（0-1 连续值）。

背景：数据集只有 3 个离散类别（peduncle / ripe / unripe），而草莓从开花到成熟
需 20-56 天（物候模型文献），二分类无法推算"几天后成熟"，因此无法做产量预测。
本模块在检测框内用颜色特征估计**连续成熟度**，无需重新标注。

方法与依据（均在分组划分后的 train/val/test 上实测，见 `tools/calibrate_ripeness.py`）：

1. 特征只用**饱和度加权的红色占比**：

       red_sat = Σ(红色像素的 S) / (255 · 有效像素数)

   早期版本用 `0.65·red + 0.35·(1-green)`，实测该组合的样本外 AUC 只有 0.84；
   单用 red_sat 为 0.967。绿色占比是**负信息**：本数据集的标注框普遍偏大、
   混入叶片背景，绿色多只说明框里背景多，不代表果实青。白色占比同样无贡献。

2. 掩码用外接矩形内 0.45 倍半径的椭圆（0.35/0.45/0.5 三档中 0.45 最优），
   只为去掉矩形四角的背景，不做中心收缩——草莓为圆锥形，中心常是果蒂附近的
   浅色区，反而是外圈果肉更有信息量。

3. 分数经逻辑回归标定为 `P(ripe)`，即"该果实属于成熟果的概率"。标定参数由
   训练集拟合（w=11.03, b=-1.21），在 val/test 上未做任何调整。

实测性能（样本外）：

    划分     AUC     Brier    准确率
    train   0.957   0.076    0.906
    val     0.979   0.059    0.934
    test    0.956   0.083    0.880

已知局限（使用时须知）：
- `red_sat=0`（框内无红色像素）时 P 收敛到下限 0.23，无法区分"青果"与"白果"，
  这是纯颜色特征的固有上限，要区分需引入果径或纹理特征。
- 颜色对光照敏感（强光/阴影改变表观颜色），成熟度应视为带噪声的输入。
- 标定参数来自本数据集的光照与品种条件，换场景需重新标定。
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass

import cv2
import numpy as np

logger = logging.getLogger(__name__)

# HSV 阈值（OpenCV 的 H 取值 0-179；红色在色相环两端，需两段）
RED_H_LOW, RED_H_HIGH = 0, 10
RED_H_LOW2, RED_H_HIGH2 = 165, 179
GREEN_H_LOW, GREEN_H_HIGH = 35, 85
MIN_SATURATION = 40
MIN_VALUE = 40

# 椭圆掩码半径占外接矩形的比例（0.35/0.45/0.5 三档中 0.45 的样本外 AUC 最高）
MASK_RATIO = 0.45

# 逻辑标定参数：P(ripe) = sigmoid(W · red_sat + B)，由 tools/calibrate_ripeness.py 拟合
CALIBRATION_W = 11.034022
CALIBRATION_B = -1.207354
# red_sat 为 0 时的概率下限：框内无红色像素时无法进一步区分青果/白果
MIN_RIPENESS = float(1.0 / (1.0 + math.exp(CALIBRATION_B)))

# 各类别的基础成熟度（仅在颜色特征不可用时用于兜底）
CLASS_RIPENESS = {"RP": 0.85, "UR": 0.30, "PD": 0.0}

# --- 赛题口径三档（青果 / 转色果 / 成熟果）---
# 切点只依据**颜色分数**（不改动 YOLO 类别——标注只有 ripe/unripe 两类），
# 在 train+val（2408 个标注框）上选定、在 test（300 个框）上报告纯度：
#   score <  0.25            青果    test n=57，其中 GT-unripe 52（纯度 0.912）
#   0.25 <= score < 0.95     转色果  test n=109，其中 GT-ripe 88（纯度 0.807）
#   score >= 0.95            成熟果  test n=134，全部 GT-ripe（纯度 1.000）
# 选 0.25 的理由：red_sat 为 0（框内无红色像素）时 P 收敛到下限 0.23，而
# train+val 上 <0.25 的框红色占比均值只有 0.002 —— 这是"完全没有红色"的
# 自然分界。选 0.95 的理由：与既有"成熟"阶段、采收判定和 `yield_forecast`
# 的 RIPE_NOW_THRESHOLD 一致，避免"预测 0.4 天后可采"却不算已成熟。
# **转色果一档纯度偏低（0.807）**：颜色分数在这个区间分不开"正在转色的
# 未成熟果"与"标注为 ripe 但着色不均的果"，界面与文档须如实说明。
GRADE_GREEN_MAX = 0.25
GRADE_RIPE_MIN = 0.95


@dataclass(frozen=True)
class RipenessResult:
    """成熟度估计结果。"""

    ripeness: float
    """0-1 连续成熟度，即标定后的 P(ripe)"""

    red_ratio: float
    """框内红色像素占比"""

    green_ratio: float
    """框内绿色像素占比（仅供参考，实测为负信息，不参与打分）"""

    white_ratio: float
    """框内低饱和度（白果期）像素占比（仅供参考，不参与打分）"""

    mean_saturation: float
    """框内平均饱和度 0-1"""

    @property
    def stage(self) -> str:
        """离散阶段标签，便于前端展示。

        阈值取自标定结果：P≥0.95 实测 ripe 占比 0.997，P≥0.8 为 0.958，
        P<0.5 为 0.233。
        """
        if self.ripeness >= 0.95:
            return "成熟"
        if self.ripeness >= 0.80:
            return "近熟"
        if self.ripeness >= 0.50:
            return "转色"
        return "未熟"

    @property
    def grade(self) -> str:
        """赛题口径三档（青果 / 转色果 / 成熟果），切点见模块常量。"""
        return grade_of(self.ripeness) or "青果"

    def to_dict(self) -> dict:
        return {
            "ripeness": round(self.ripeness, 3),
            "stage": self.stage,
            "grade": self.grade,
            "redRatio": round(self.red_ratio, 3),
            "greenRatio": round(self.green_ratio, 3),
            "whiteRatio": round(self.white_ratio, 3),
            "meanSaturation": round(self.mean_saturation, 3),
        }


def grade_of(ripeness: float | None) -> str | None:
    """赛题口径三档：青果 / 转色果 / 成熟果（由连续成熟度切出）。

    与 `RipenessResult.stage` 的四档并存：四档（成熟/近熟/转色/未熟）作为明细
    保留，三档用于赛题口径的统计与展示。果梗不参与，`None` 原样返回。

    @param ripeness 0-1 的连续成熟度
    """
    if ripeness is None:
        return None
    if ripeness >= GRADE_RIPE_MIN:
        return "成熟果"
    if ripeness >= GRADE_GREEN_MAX:
        return "转色果"
    return "青果"


def color_features(image: np.ndarray, bbox: tuple[int, int, int, int]) -> dict | None:
    """提取框内的颜色特征。

    @param image BGR 图像（OpenCV 格式）
    @param bbox (x, y, width, height) 整数像素坐标
    @returns 特征字典；框无效或过小时返回 None
    """
    if image is None or image.size == 0:
        return None

    height, width = image.shape[:2]
    x, y, box_w, box_h = bbox

    x1 = max(0, min(int(x), width - 1))
    y1 = max(0, min(int(y), height - 1))
    x2 = max(x1 + 1, min(int(x + box_w), width))
    y2 = max(y1 + 1, min(int(y + box_h), height))

    if x2 - x1 < 4 or y2 - y1 < 4:
        return None

    roi = image[y1:y2, x1:x2]
    if roi.size == 0:
        return None

    roi_h, roi_w = roi.shape[:2]
    mask = np.zeros((roi_h, roi_w), dtype=np.uint8)
    cv2.ellipse(
        mask,
        (roi_w // 2, roi_h // 2),
        (max(1, int(roi_w * MASK_RATIO)), max(1, int(roi_h * MASK_RATIO))),
        0,
        0,
        360,
        255,
        -1,
    )

    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    hue = hsv[..., 0]
    saturation = hsv[..., 1]
    value = hsv[..., 2]

    valid = (mask > 0) & (value >= MIN_VALUE)
    total = int(valid.sum())
    if total < 16:
        return None

    sat = saturation[valid].astype(np.float32)
    hue_valid = hue[valid]

    red = (
        ((hue_valid >= RED_H_LOW) & (hue_valid <= RED_H_HIGH))
        | ((hue_valid >= RED_H_LOW2) & (hue_valid <= RED_H_HIGH2))
    ) & (sat >= MIN_SATURATION)
    green = (hue_valid >= GREEN_H_LOW) & (hue_valid <= GREEN_H_HIGH) & (sat >= MIN_SATURATION)
    white = (sat < MIN_SATURATION) & ~red & ~green

    return {
        "red_ratio": float(red.sum()) / total,
        "green_ratio": float(green.sum()) / total,
        "white_ratio": float(white.sum()) / total,
        # 饱和度加权：越鲜艳的红色贡献越大，比二值占比更接近"转色程度"
        "red_sat": float(sat[red].sum()) / 255.0 / total if red.any() else 0.0,
        "mean_saturation": float(sat.mean()) / 255.0,
    }


def calibrate(red_sat: float) -> float:
    """把 red_sat 分数标定为 P(ripe)。"""
    z = CALIBRATION_W * red_sat + CALIBRATION_B
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    # 避免 exp 溢出
    exp_z = math.exp(z)
    return exp_z / (1.0 + exp_z)


def estimate_ripeness(
    image: np.ndarray, bbox: tuple[int, int, int, int]
) -> RipenessResult | None:
    """在检测框内估计成熟度。

    @param image BGR 图像（OpenCV 格式）
    @param bbox (x, y, width, height) 整数像素坐标
    @returns 成熟度结果；框无效或过小时返回 None
    """
    features = color_features(image, bbox)
    if features is None:
        return None

    return RipenessResult(
        ripeness=calibrate(features["red_sat"]),
        red_ratio=features["red_ratio"],
        green_ratio=features["green_ratio"],
        white_ratio=features["white_ratio"],
        mean_saturation=features["mean_saturation"],
    )


def fuse_with_class(ripeness: float, class_code: str, class_weight: float = 0.0) -> float:
    """把颜色估计的成熟度与检测类别融合。

    默认 `class_weight=0`，即完全采用颜色标定结果：标定已把检测器的 ripe/unripe
    判别能力吸收进概率里，再与类别先验加权只会拉低样本外 AUC（实测 0.84 vs 0.97）。
    保留本函数是为了在换场景、颜色特征失效时可切回类别先验。

    @param ripeness 颜色特征估计的成熟度
    @param class_code 检测类别编码（RP/UR/PD）
    @param class_weight 类别先验的权重，0 表示完全用颜色特征
    """
    prior = CLASS_RIPENESS.get(class_code)
    if prior is None:
        return ripeness
    weight = min(1.0, max(0.0, class_weight))
    return weight * prior + (1.0 - weight) * ripeness


def batch_estimate(
    image: np.ndarray,
    targets: list[tuple[str, tuple[int, int, int, int]]],
    class_weight: float = 0.0,
) -> list[RipenessResult | None]:
    """批量估计多个目标的成熟度。

    @param targets [(class_code, bbox), ...]
    @param class_weight 类别先验权重，默认 0（见 `fuse_with_class`）
    """
    results: list[RipenessResult | None] = []
    for class_code, bbox in targets:
        result = estimate_ripeness(image, bbox)
        if result is None:
            results.append(None)
            continue
        fused = fuse_with_class(result.ripeness, class_code, class_weight)
        results.append(
            RipenessResult(
                ripeness=fused,
                red_ratio=result.red_ratio,
                green_ratio=result.green_ratio,
                white_ratio=result.white_ratio,
                mean_saturation=result.mean_saturation,
            )
        )
    return results
