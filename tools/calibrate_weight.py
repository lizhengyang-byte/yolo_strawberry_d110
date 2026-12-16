"""标定单果重回归模型。

`webtask/app/weight.py` 里的模型形如：

    果重(g) = a · area_cm2 ^ b · (1 + c · (ripeness - 0.5)) + d

本脚本读取 (面积, 成熟度, 实测重量) 样本，拟合上式并写出 `models/weight_model.json`，
供 `WeightEstimator` 启动时加载。

## 样本从哪来

本项目目前**没有**任何实测果重数据，因此脚本在缺少样本时会明确拒绝拟合，
不会生成占位系数。需要现场采集：

1. 拍摄时记录相机内参 `fx`（像素）与工作距离 `distance_m`；
2. 每采一张图，称该图中可分辨果实的重量（克），记录成熟度（0-1，可由
   `webtask.app.ripeness.estimate_ripeness` 给出）；
3. 面积用分割掩码像素数；只有检测框时用 `area_from_bbox`（会系统性偏大，
   标定出的 `area_source` 会记为 `bbox_ellipse`，下游据此降权）。

## 样本文件格式

CSV，UTF-8，首行为表头：

    area_cm2,ripeness,weight_g
    12.4,0.92,18.5
    9.1,0.55,11.2

至少 10 条样本且 R² ≥ 0.5 才会写出可用模型（与 `WeightModel.calibrated` 一致）。

用法（项目根目录）：
    python -m tools.calibrate_weight --samples data/weight_samples.csv
    python -m tools.calibrate_weight --samples data/weight_samples.csv \
        --focal-px 1050 --distance-m 0.45 --area-source segmentation_mask
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "models" / "weight_model.json"

MIN_SAMPLES = 10
MIN_R2 = 0.5
# 幂指数的合理范围：果重随面积近似线性（b≈1）到略超线性（b≈1.5）
B_BOUNDS = (0.2, 2.0)


def _use_utf8_stdout() -> None:
    """让输出在 GBK 控制台（中文 Windows 默认）下也能打印非 ASCII 字符。

    stdout 默认按 locale 编码，输出 R² / ² 这类字符会抛 UnicodeEncodeError，
    把本该是友好提示的报错变成 traceback。
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def load_samples(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """读取样本 CSV，返回 (area_cm2, ripeness, weight_g)。"""
    if not path.is_file():
        raise SystemExit(f"样本文件不存在: {path}")

    areas: list[float] = []
    ripeness: list[float] = []
    weights: list[float] = []

    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"area_cm2", "ripeness", "weight_g"}
        if reader.fieldnames is None or not required.issubset(set(reader.fieldnames)):
            raise SystemExit(
                f"CSV 表头必须包含 {sorted(required)}，实际为 {reader.fieldnames}"
            )
        for line_no, row in enumerate(reader, start=2):
            try:
                area = float(row["area_cm2"])
                ripe = float(row["ripeness"])
                weight = float(row["weight_g"])
            except (TypeError, ValueError):
                raise SystemExit(f"第 {line_no} 行数值非法: {row}") from None
            if area <= 0:
                raise SystemExit(f"第 {line_no} 行 area_cm2 必须为正: {area}")
            if not 0.0 <= ripe <= 1.0:
                raise SystemExit(f"第 {line_no} 行 ripeness 必须在 [0,1]: {ripe}")
            if weight <= 0:
                raise SystemExit(f"第 {line_no} 行 weight_g 必须为正: {weight}")
            areas.append(area)
            ripeness.append(ripe)
            weights.append(weight)

    return np.array(areas), np.array(ripeness), np.array(weights)


def fit(areas: np.ndarray, ripeness: np.ndarray, weights: np.ndarray) -> dict:
    """拟合模型参数。

    对 b 做网格搜索、对 (a, c, d) 做最小二乘：模型对 b 非线性，但固定 b 后
    对其余参数是线性的，这样无需 scipy 也能稳定求解。
    """
    from sklearn.linear_model import LinearRegression

    best: dict | None = None
    for b in np.linspace(B_BOUNDS[0], B_BOUNDS[1], 181):
        # y = a·x1 + a·c·x2 + d，其中 x1 = area^b, x2 = area^b·(ripeness-0.5)
        x1 = areas**b
        x2 = x1 * (ripeness - 0.5)
        design = np.column_stack([x1, x2, np.ones_like(x1)])
        model = LinearRegression(fit_intercept=False).fit(design, weights)
        a, ac, d = (float(value) for value in model.coef_)
        residual = weights - design @ model.coef_
        ss_res = float((residual**2).sum())
        ss_tot = float(((weights - weights.mean()) ** 2).sum())
        r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
        if a <= 0:
            continue
        candidate = {
            "a": a,
            "b": float(b),
            "c": ac / a,
            "d": d,
            "r2": r2,
            "residual_std": float(np.sqrt(ss_res / max(1, len(weights) - 3))),
            "n_samples": int(len(weights)),
        }
        if best is None or candidate["r2"] > best["r2"]:
            best = candidate

    if best is None:
        raise SystemExit("拟合失败：所有候选 b 都得到非正的系数 a，请检查样本")
    return best


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="标定单果重回归模型")
    parser.add_argument("--samples", required=True, help="样本 CSV 路径")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="输出模型 JSON")
    parser.add_argument("--focal-px", type=float, default=None, help="相机内参 fx（像素）")
    parser.add_argument("--distance-m", type=float, default=None, help="标定时的相机工作距离（米）")
    parser.add_argument(
        "--area-source",
        choices=["segmentation_mask", "bbox_ellipse"],
        default="bbox_ellipse",
        help="面积来源；只有分割掩码时才用 segmentation_mask",
    )
    parser.add_argument("--species", default="strawberry")
    parser.add_argument("--allow-weak", action="store_true", help="即使 R² 或样本数不达标也写出文件")
    return parser.parse_args()


def main() -> int:
    _use_utf8_stdout()
    args = parse_args()
    areas, ripeness, weights = load_samples(Path(args.samples))

    print(f"样本数: {len(weights)}")
    print(f"面积范围: {areas.min():.2f} - {areas.max():.2f} cm²")
    print(f"重量范围: {weights.min():.2f} - {weights.max():.2f} g")

    if len(weights) < MIN_SAMPLES:
        raise SystemExit(
            f"样本数 {len(weights)} < {MIN_SAMPLES}，无法标定。"
            f"请先采集实测果重样本（见本文件头部说明）。"
        )

    params = fit(areas, ripeness, weights)
    print("\n=== 拟合结果 ===")
    for key in ("a", "b", "c", "d", "r2", "residual_std"):
        print(f"  {key:13s} {params[key]:.4f}")

    usable = params["n_samples"] >= MIN_SAMPLES and params["r2"] >= MIN_R2
    if not usable and not args.allow_weak:
        raise SystemExit(
            f"模型质量不达标（R²={params['r2']:.3f}，要求 ≥ {MIN_R2}）。"
            "未写出文件；确认样本无误后可加 --allow-weak 强制写出。"
        )

    if args.focal_px and args.distance_m:
        camera = {"focal_px": args.focal_px, "distance_m": args.distance_m}
    else:
        camera = None
        print(
            "\n注意: 未提供 --focal-px / --distance-m，估重将不可用"
            "（无法把像素面积换算为物理面积）。"
        )

    payload = {
        **params,
        "species": args.species,
        "area_source": args.area_source,
        # 记录标定覆盖的面积范围；范围外的预测属于外推，区间会自动放宽
        "area_min_cm2": float(areas.min()),
        "area_max_cm2": float(areas.max()),
        "camera": camera,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n模型已写入: {out_path}")
    print(f"usable={usable}  area_source={args.area_source}")

    # 自检：确认写出的文件能被 WeightEstimator 接受
    from webtask.app.weight import validate_model_file

    issues = validate_model_file(out_path)
    if issues:
        print("\n模型文件校验未通过:")
        for issue in issues:
            print(f"  - {issue}")
        return 1
    print("模型文件校验通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
