"""经验估算系数（**未经本项目标定**）及其出处。

## 为什么有这个模块

估重（`weight.py`）与短期产量预测（`yield_forecast.py`）原本的设计是
"没有标定数据就不输出数字"。赛题要求系统能报出产量，因此这里给出一组
**全部来自公开文献的系数**，让两个模块在未标定时也能出数，但每个数字都带
`calibrated=false` 与中文说明，界面与接口同步标注"经验估算·未标定"。

开关 `ESTIMATION_MODE`（见 `config.py`）：

- `auto`（默认）：标定文件存在且达标 → 走真实标定；否则走本模块的经验系数。
- `empirical`：强制经验系数（即使有标定文件）。
- `off`：恢复"未标定就拒绝出数"的旧行为。

## 系数与出处

| 系数 | 值 | 出处 |
| --- | --- | --- |
| 果实密度 `FRUIT_DENSITY_G_CM3` | 0.93 g/cm³ | Birania 等 2022 实测真密度 931.41 kg/m³；与下条交叉核验 |
| 果厚/果宽 `THICKNESS_WIDTH_RATIO` | 0.902 | Horticulturae 2025 实测均值 T=25.8 mm / W=28.6 mm |
| 参考果宽 `REFERENCE_FRUIT_WIDTH_MM` | 28.6 mm | 同上（均值；实测范围 17.4–45.7 mm） |
| 发育进度锚点 | 见 `PROGRESS_*` | Jia 等 2016 开花后天数分期（7/13/16/19/22/25/28 天） |
| 基点温度、开花到成熟积温 | 3°C、536–558 度·日 | `yield_forecast.py` 既有文献值 |

交叉核验（密度）：Horticulturae 2025 给出均值 L=34.0、W=28.6、T=25.8 mm、
质量 12.3 g；按三轴椭球体积 (π/6)·L·W·T = 13.14 cm³ 反推密度 0.936 g/cm³，
与 Birania 的实测真密度 0.931 g/cm³ 相符，故取 0.93。

**本模块的系数都不是在本项目场景（温江那家公司的草莓）标定的**，换品种、
换栽培方式、换相机后都可能明显偏离。标定文件存在时优先走标定。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# 估重
# ---------------------------------------------------------------------------

# 果实密度（g/cm³）。来源：Birania, Attkan, Kumar, Kumar, Singh (2022)
# "Mass modeling of strawberry (Fragaria × ananassa) based on selected physical
# attributes", J. Food Process Engineering 45(5):e14023 —— 实测真密度
# 931.41 kg/m³（散装密度 449.75 kg/m³，球形度 0.95）。
# 交叉核验：MDPI Horticulturae 2025, 11(11):1281 的均值 L/W/T 与质量反推 0.936。
FRUIT_DENSITY_G_CM3 = 0.93

# 果厚与果宽之比。来源：Horticulturae 2025, 11(11):1281 表 B —— 厚度
# T = 25.8 ± 4.6 mm，宽度 W = 28.6 ± 5.2 mm（长度 L = 34.0 ± 6.8 mm）。
# 单目相机只能看到长、宽两个方向，厚度按此比例推算。
THICKNESS_WIDTH_RATIO = 25.8 / 28.6  # ≈ 0.902

# 参考果宽（mm），用于"无相机标定时按图中果实中位宽度自标定像素尺度"。
# 来源同上：W 均值 28.6 mm（实测范围 17.4–45.7 mm，质量 4.2–33.0 g）。
REFERENCE_FRUIT_WIDTH_MM = 28.6

# 椭球体积系数 (π/6)：V = (π/6)·L·W·T
ELLIPSOID_FACTOR = math.pi / 6.0

# 估重区间：不是统计置信区间，而是"假设带"。三个带宽里只有 `_FEW` 一档直接
# 来自文献实测范围，另两档是**本项目取的假设值，没有文献或标定数据支撑**：
# - 自标定尺度（≥3 个成熟果取中位数）`[0.5×, 2.0×]`：绝对尺度来自"图中中位
#   果宽 = 文献均值果宽"这一假设；果宽 ±25% 时质量按三次方约 ±58%，再留出
#   果形差异，取整到 [0.5×, 2.0×]。这是量级估算，不是误差统计；
# - 自标定尺度（1–2 个成熟果）`[0.34×, 2.7×]`：中位数由一两颗果决定，尺度不可靠，
#   带宽直接取文献实测果重范围 4.2–33.0 g（均值 12.3 g）；
# - 相机标定尺度 `[0.7×, 1.4×]`：尺度已知，剩下果形与密度差异，同样是假设值。
INTERVAL_SELF_SCALE = (0.5, 2.0)
INTERVAL_SELF_SCALE_FEW = (0.34, 2.7)
INTERVAL_CAMERA_SCALE = (0.7, 1.4)

# 文献实测果重上限（g），经验估算超过它就**拒估**（返回 None，不出数）。
# 来源同 REFERENCE_FRUIT_WIDTH_MM：Horticulturae 2025 实测质量范围 4.2–33.0 g。
# 为什么会超：自标定尺度假设"图中成熟果短边中位数 = 文献均值果宽"。同图/同帧里
# 远近果实混在一起、或参考中位数被远处小果拉低时，近处大果会被算成几十上百克
# （实测手持田间视频里出现过 310 g），这是文献里从未观测到的果重，不能给。
# 只卡上限：低于 4.2 g 的多为未成熟果或被遮挡的局部视图，只会让合计偏保守，且
# 已有 `occluded` 标记与假设带覆盖；卡下限会误伤大量未成熟果（test 集实测 41%
# 的未成熟果低于该值）。
MAX_PLAUSIBLE_WEIGHT_G = 33.0

# 未成熟果的成熟度修正系数：0 表示不修正。
# 依据：Ornelas-Paz 等 2013（Albion，六个成熟阶段）报告"生物测量指标与含水率
# 在成熟过程中无显著变化"，故不按成熟度缩放质量。
RIPENESS_FACTOR_C = 0.0

# 自标定尺度的参考框：默认取**成熟果**（RP）外接矩形短边。
# 本项目数据集（813 张）实测 GT 框短边中位数：成熟果 123 px、未成熟果 76 px
# （比值 0.618）——未成熟果明显更小，混在一起求中位数会把尺度带偏；
# 且产量预测只累加可采果的重量，用成熟果定尺度与被估对象一致。
REFERENCE_CLASS = "RP"

# 判为"同图内成熟果太少、中位数不可靠"的下限（个）。少于该数时仍出数，
# 但带宽改用文献实测果重全范围，并在 scale_source 里标 `median_fruit_width_few`。
MIN_REFERENCE_FRUITS = 3

# 外接矩形长宽比超过该值的果实视为**部分遮挡**（只露出一条）：
# - 不参与参考尺度的中位数（否则几颗遮挡果会把整图尺度带小、其余果重被高估）；
# - 仍按可见部分出数，但打上 `occluded=true`，下游与界面据此提示。
# 取值依据：本项目 813 张图的 GT 标注框实测长宽比，成熟果 p95 = 1.63
# （中位数 1.12）；果梗中位数 1.88、p95 4.38，天然细长，不受影响。
MAX_FRUIT_ASPECT_RATIO = 1.6

# 用"中位数果宽 = 28.6 mm"反推尺度的**统计口径**说明（写进文档与接口 note）：
# 文献实测果宽分布很宽（17.4–45.7 mm，SD 5.2 mm，CV≈0.18），且该均值来自单一
# 文献的样本，换品种或栽培方式后均值会变，因此自标定尺度只能给出数量级。

ESTIMATE_NOTE = (
    "经验估算·未标定：系数取自公开文献（密度 0.93 g/cm³、果厚/果宽 0.90、"
    "参考果宽 28.6 mm），未在本项目场景标定，仅供趋势参考，不可作为实测值"
)

ESTIMATE_REFUSED_NOTE = (
    f"经验估算拒估：估重超出文献实测果重上限 {MAX_PLAUSIBLE_WEIGHT_G} g"
    "（品种/果形与文献不符，或自标定像素尺度在本图/本帧不成立），不出数"
)


@dataclass(frozen=True)
class EmpiricalWeightResult:
    """单果经验估重结果。"""

    weight_g: float
    lower_g: float
    upper_g: float
    length_mm: float
    width_mm: float
    thickness_mm: float
    volume_cm3: float
    mm_per_px: float
    scale_source: str
    """`camera`（已知相机内参与工作距离）或 `median_fruit_width[_few]`（自标定）"""

    occluded: bool = False
    """外接矩形过细长（长宽比 > MAX_FRUIT_ASPECT_RATIO），果实大概率被遮挡"""

    calibrated: bool = False
    note: str = ESTIMATE_NOTE

    def to_dict(self) -> dict:
        return {
            "estimatedWeightG": round(self.weight_g, 2),
            "weightLowerG": round(self.lower_g, 2),
            "weightUpperG": round(self.upper_g, 2),
            "areaCm2": round(self.length_mm * self.width_mm * math.pi / 4.0 / 100.0, 2),
            "weightCalibrated": self.calibrated,
            "weightEstimateNote": self.note,
            "weightScaleSource": self.scale_source,
            "mmPerPx": round(self.mm_per_px, 4),
            "occluded": self.occluded,
        }


def empirical_weight(
    bbox_width_px: float,
    bbox_height_px: float,
    *,
    mm_per_px: float | None = None,
    reference_width_px: float | None = None,
    scale_label: str = "median_fruit_width",
) -> EmpiricalWeightResult | None:
    """按文献系数估算单果重。

    果形假设：三轴椭球，长 L = max(宽, 高)、宽 W = min(宽, 高)、厚 T = 0.902·W
    （单目相机看不到厚度，按文献均值比例推算）。

    像素尺度（mm/px）二选一：
    - `mm_per_px`：由相机内参与工作距离换算（尺度已知）；
    - `reference_width_px`：图中果实外接矩形短边的中位数，按"它等于文献
      均值果宽 28.6 mm"反推尺度（自标定，绝对尺度是假设）。

    两者都缺失、尺寸非正、或估重超出文献实测上限（`MAX_PLAUSIBLE_WEIGHT_G`）时
    返回 None（不编造）。拒估原因见 `ESTIMATE_REFUSED_NOTE`。
    """
    if bbox_width_px <= 0 or bbox_height_px <= 0:
        return None

    if mm_per_px is not None and mm_per_px > 0:
        scale = float(mm_per_px)
        scale_source = "camera"
    elif reference_width_px is not None and reference_width_px > 0:
        scale = REFERENCE_FRUIT_WIDTH_MM / float(reference_width_px)
        scale_source = scale_label
    else:
        return None

    length_px = max(bbox_width_px, bbox_height_px)
    width_px = min(bbox_width_px, bbox_height_px)
    occluded = width_px > 0 and (length_px / width_px) > MAX_FRUIT_ASPECT_RATIO
    length_mm = length_px * scale
    width_mm = width_px * scale
    thickness_mm = width_mm * THICKNESS_WIDTH_RATIO
    volume_cm3 = ELLIPSOID_FACTOR * length_mm * width_mm * thickness_mm / 1000.0
    weight_g = FRUIT_DENSITY_G_CM3 * volume_cm3
    if weight_g > MAX_PLAUSIBLE_WEIGHT_G:
        # 超出文献实测范围 → 自标定假设不成立，拒估
        return None

    if scale_source == "camera":
        low_factor, high_factor = INTERVAL_CAMERA_SCALE
    elif scale_source.endswith("_few"):
        low_factor, high_factor = INTERVAL_SELF_SCALE_FEW
    else:
        low_factor, high_factor = INTERVAL_SELF_SCALE
    if occluded:
        # 只看到一条，椭球假设不成立：重量按可见部分估出，真值必然更大
        high_factor = max(high_factor, 2.7)
    return EmpiricalWeightResult(
        weight_g=weight_g,
        lower_g=weight_g * low_factor,
        upper_g=weight_g * high_factor,
        length_mm=length_mm,
        width_mm=width_mm,
        thickness_mm=thickness_mm,
        volume_cm3=volume_cm3,
        mm_per_px=scale,
        scale_source=scale_source,
        occluded=occluded,
    )


# ---------------------------------------------------------------------------
# 发育进度（颜色成熟度 → 已积累积温比例）
# ---------------------------------------------------------------------------

# 锚点来自 Jia, Jiu, Zhang, Wang, Tariq, Liu, Wang, Fang (2016)
# "Abscisic acid and sucrose regulate tomato and strawberry fruit ripening
# through the abscisic acid-stress-ripening transcription factor",
# Plant Biotechnology Journal 14(10):2045–2065, doi:10.1111/pbi.12563。
# 该文按开花后天数（DAA）把草莓果实分为 7 期：
#   SG 7 / LG 13 / DG 16（绿果）/ WT 19（白果）/ IR 22（初红）/
#   PR 25（部分红）/ FR 28（全红，即成熟）。
# 换算成"已积累积温比例" d = DAA / 28：
#   无红色（绿果 16 d 与白果 19 d，颜色特征分不出，取中值 17.5 d）→ d ≈ 0.63
#   初红 IR（22 d）                                            → d ≈ 0.786
#   全红 FR（28 d）                                            → d = 1.0
# 对应本项目成熟度分数（`ripeness.py`，P(ripe)，无红色时下限 0.23）：
#   score 0.23 → d 0.63；score 0.50 → d 0.786；score 0.95 → d 1.0。
# **注意**：Jia 的分期按"开花后天数"给出，文献没有"颜色分数 ↔ 分期"的对应关系。
# 上面三行是本项目的建模假设：分数 ≥0.95 视为全红（与采收判定一致）、分数 0.50
# 视为初红（红色刚开始出现）、无红色视为绿果/白果之间。这不是文献系数，
# 换品种或光照后应重新标定（`tools/calibrate_ripeness` 标定颜色，发育进度需田间跟踪）。
# 三个锚点不共线，线性映射只过颜色有信息的两个点 (0.50, 0.786) 与 (0.95, 1.0)；
# score < 0.50 属于**外推**（颜色在无红色区间分不出青果与白果）：下限 0.23 处
# 映射值约 0.66，略高于锚点 0.63（18°C 下相差约 1 天）。
PROGRESS_OFFSET = 0.786
"""ripeness = 0.5 对应的发育进度（初红期，Jia 2016 的 22/28）"""

PROGRESS_SCALE = (1.0 - 0.786) / (0.95 - 0.50)  # ≈ 0.476
"""ripeness 每变化 1.0 对应的发育进度变化量"""

# 进度不确定度：Jia 的分期以"天"计，相邻两期相差 3 天（≈0.107 比例），
# 取其一半作为锚点误差带。这个 ±0.05 是本项目取的带宽，不是文献给出的统计量。
PROGRESS_BAND = 0.05

# 佐证（未直接进入公式）：Osatuke & Pritts (2021) J. Amer. Pomol. Soc.
# 75(3):134–140 把 'Albion' 从开花到采收分为四段：开花前 30 天、开花→青果 15 天、
# 青果→粉果 10 天、粉果→红果 5 天（合计 30 天）。与上面锚点的对应关系：
#   粉果→红果 5 天（d 0.83→1.0）≈ Jia 的初红→全红 22→28 天（d 0.786→1.0）；
#   无红色的果对应"青果"段（开花后 15–25 天，d 0.5–0.83），本模块取的 0.63–0.66
#   落在这一段内。两篇文献在 28–30 天的周期上相差 1–3 天，本模块不据此调整系数。

HORIZON_DAYS_MAX = 14
"""经验模式下的最大预测跨度；锚点数据只覆盖到开花后 28 天，跨度更大不再外推"""

PHENOLOGY_NOTE = (
    "经验估算·未标定：发育进度锚点取自 Jia 等 2016 的开花后天数分期，"
    "积温取文献值 536–558 度·日（基点 3°C），未用本项目田间跟踪数据标定"
)


def empirical_progress(ripeness: float) -> float:
    """颜色成熟度 → 发育进度 0-1（经验系数）。"""
    value = PROGRESS_OFFSET + PROGRESS_SCALE * (ripeness - 0.5)
    return min(1.0, max(0.0, value))


def empirical_progress_band(ripeness: float) -> tuple[float, float]:
    """发育进度的假设带（锚点误差 ±PROGRESS_BAND）。"""
    low = empirical_progress(ripeness - PROGRESS_BAND)
    high = empirical_progress(ripeness + PROGRESS_BAND)
    return low, high


def sources() -> list[dict]:
    """系数出处清单，供 `/healthz` 与文档引用。"""
    return [
        {
            "coefficient": "果实密度 0.93 g/cm³",
            "source": (
                "Birania S. 等 (2022) Mass modeling of strawberry (Fragaria × ananassa) "
                "based on selected physical attributes. J. Food Process Engineering "
                "45(5):e14023 —— 实测真密度 931.41 kg/m³"
            ),
            "url": "https://doi.org/10.1002/jfpe.14023",
        },
        {
            "coefficient": "果厚/果宽 0.902；参考果宽 28.6 mm；实测果重上限 33.0 g",
            "source": (
                "MDPI Horticulturae 2025, 11(11):1281 —— 实测均值 L=34.0 / W=28.6 / "
                "T=25.8 mm，质量 12.3 g（范围 4.2–33.0 g）"
            ),
            "url": "https://www.mdpi.com/2311-7524/11/11/1281",
        },
        {
            "coefficient": "成熟度不修正质量（c=0）",
            "source": (
                "Ornelas-Paz 等 (2013) Physical attributes and chemical composition of "
                "organic strawberry fruit (cv. Albion) at six stages of ripening —— "
                "生物测量指标与含水率在成熟过程中无显著变化"
            ),
            "url": "https://agris.fao.org/search/en/providers/122535/records/65dfcf6f63b8185d9caf1d0d",
        },
        {
            "coefficient": "发育进度锚点（0.23→0.63、0.50→0.786、0.95→1.0）",
            "source": (
                "Jia H. 等 (2016) Plant Biotechnology Journal 14(10):2045–2065, "
                "doi:10.1111/pbi.12563 —— 草莓果实 7 个发育期分别在开花后 "
                "7/13/16/19/22/25/28 天"
            ),
            "url": "https://doi.org/10.1111/pbi.12563",
        },
        {
            "coefficient": "青果→粉果 10 天、粉果→红果 5 天（佐证）",
            "source": (
                "Osatuke & Pritts (2021) Sugar concentration in strawberry is influenced "
                "by temperature during fruit development. J. Amer. Pomol. Soc. 75(3):134–140"
            ),
            "url": "https://journal.americanpomological.org/index.php/jofaps/article/download/3084/3088/6527",
        },
        {
            "coefficient": "基点温度 3°C；开花到成熟 536–558 度·日",
            "source": (
                "Opstad N. & Sonsteby A. (2008) Flowering and fruit development in "
                "strawberry in a field experiment with two fertilizer strategies. "
                "Acta Agriculturae Scandinavica Section B 58(4):297-304 —— 日均温超过 "
                "+3°C 的部分累加为度·日；开花到成熟 15°C 下 558 度·日、19°C 下 536 度·日"
            ),
            "url": "https://doi.org/10.1080/09064710701706283",
        },
    ]
