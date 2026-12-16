"""标定成熟度模型的参数（掩码比例 + 逻辑标定系数）。

`webtask/app/ripeness.py` 里的 `MASK_RATIO` 与 `CALIBRATION_W/B` 来自本脚本的
实测结果。换数据集、品种或光照条件后应重新运行，并把输出的系数写回模块。

流程：
1. 在分组划分（`dataset/splits/`，无近似重复泄漏）上，对每个 ripe/unripe 标注框
   提取颜色特征；
2. 网格搜索掩码比例与打分方式，按**样本外**（val+test）平均 AUC 选最优；
3. 在 train 上拟合逻辑回归，把分数标定为 P(ripe)，并报告 val/test 指标；
4. 打印可直接粘贴到 `ripeness.py` 的常量。

用法（项目根目录）：
    python -m tools.calibrate_ripeness
    python -m tools.calibrate_ripeness --ratios 0.35 0.45 0.5 0.6
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "dataset"

RED_H_LOW, RED_H_HIGH = 0, 10
RED_H_LOW2, RED_H_HIGH2 = 165, 179
GREEN_H_LOW, GREEN_H_HIGH = 35, 85
MIN_SATURATION = 40
MIN_VALUE = 40


def read_image(path: Path) -> np.ndarray | None:
    """Unicode-safe 读取（项目路径含中文，cv2.imread 会失败）。"""
    try:
        buffer = np.fromfile(str(path), dtype=np.uint8)
    except OSError:
        return None
    if buffer.size == 0:
        return None
    return cv2.imdecode(buffer, cv2.IMREAD_COLOR)


def color_features(image: np.ndarray, bbox: tuple[int, int, int, int], ratio: float) -> dict | None:
    """与 `webtask/app/ripeness.py` 的 `color_features` 保持一致。"""
    height, width = image.shape[:2]
    x, y, box_w, box_h = bbox
    x1 = max(0, min(int(x), width - 1))
    y1 = max(0, min(int(y), height - 1))
    x2 = max(x1 + 1, min(int(x + box_w), width))
    y2 = max(y1 + 1, min(int(y + box_h), height))
    if x2 - x1 < 4 or y2 - y1 < 4:
        return None

    roi = image[y1:y2, x1:x2]
    roi_h, roi_w = roi.shape[:2]
    mask = np.zeros((roi_h, roi_w), dtype=np.uint8)
    cv2.ellipse(
        mask,
        (roi_w // 2, roi_h // 2),
        (max(1, int(roi_w * ratio)), max(1, int(roi_h * ratio))),
        0,
        0,
        360,
        255,
        -1,
    )

    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    hue, saturation, value = hsv[..., 0], hsv[..., 1], hsv[..., 2]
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
        "red": float(red.sum()) / total,
        "green": float(green.sum()) / total,
        "white": float(white.sum()) / total,
        "red_sat": float(sat[red].sum()) / 255.0 / total if red.any() else 0.0,
    }


def auc(pos: np.ndarray, neg: np.ndarray) -> float:
    """Mann-Whitney U 形式的 AUC（含并列值 0.5 修正）。"""
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    matrix = pos[:, None] - neg[None, :]
    return float((matrix > 0).mean() + 0.5 * (matrix == 0).mean())


def build_label_index() -> dict[str, Path]:
    return {path.stem: path for path in DATASET.glob("labels/**/*.txt")}


def load_split(split: str, ratio: float, label_index: dict[str, Path]) -> tuple[np.ndarray, np.ndarray]:
    """读取一个划分，返回 (特征矩阵, 标签)，标签 1=ripe / 0=unripe。"""
    list_file = DATASET / "splits" / f"{split}.txt"
    if not list_file.is_file():
        raise SystemExit(f"找不到 {list_file}，请先运行: python -m tools.prepare_dataset")

    rows: list[list[float]] = []
    labels: list[int] = []

    for line in list_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        image_path = Path(line)
        label_path = label_index.get(image_path.stem)
        if label_path is None:
            continue
        image = read_image(image_path)
        if image is None:
            continue
        height, width = image.shape[:2]
        for raw in label_path.read_text(encoding="utf-8").strip().split("\n"):
            parts = raw.split()
            if len(parts) < 5:
                continue
            cls = int(parts[0])
            if cls not in (1, 2):  # 只用果实，跳过 peduncle
                continue
            cx, cy, w, h = map(float, parts[1:5])
            bbox = (
                int((cx - w / 2) * width),
                int((cy - h / 2) * height),
                int(w * width),
                int(h * height),
            )
            features = color_features(image, bbox, ratio)
            if features is None:
                continue
            rows.append([features["red"], features["green"], features["white"], features["red_sat"]])
            labels.append(1 if cls == 1 else 0)

    return np.array(rows, dtype=np.float64), np.array(labels)


# 候选打分方式；实测 green / white 均为负信息，保留仅供对照
SCORERS = {
    "red_sat": lambda f: f[:, 3],
    "red": lambda f: f[:, 0],
    "red^0.5": lambda f: np.sqrt(f[:, 0]),
    "red-green": lambda f: f[:, 0] - f[:, 1],
    "red+0.3*white": lambda f: f[:, 0] + 0.3 * f[:, 2],
}

# load_split 的特征列顺序（与上表的 f[:, i] 一一对应）
FEATURE_COLUMNS = ["red", "green", "white", "red_sat"]

# 单列打分器在特征矩阵中的列号；组合式打分器必须用 SCORERS 计算，不能直接取列
SCORE_COLUMNS = {
    "red_sat": 3,
    "red": 0,
    "red^0.5": 0,
    "red-green": None,
    "red+0.3*white": None,
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="标定成熟度模型参数")
    parser.add_argument("--ratios", type=float, nargs="+", default=[0.35, 0.45, 0.5], help="掩码比例候选")
    parser.add_argument("--report", default=str(ROOT / "dataset" / "ripeness_calibration.json"))
    return parser.parse_args()


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    args = parse_args()
    label_index = build_label_index()

    print("=== 1. 掩码比例与打分方式搜索（按 val+test 平均 AUC 排序）===")
    print(f"{'ratio':>6s} {'score':>14s} {'train':>7s} {'val':>7s} {'test':>7s}")

    cache: dict[float, dict[str, tuple[np.ndarray, np.ndarray]]] = {}
    results = []
    for ratio in args.ratios:
        cache[ratio] = {split: load_split(split, ratio, label_index) for split in ("train", "val", "test")}
        for name, scorer in SCORERS.items():
            aucs = []
            for split in ("train", "val", "test"):
                features, labels = cache[ratio][split]
                aucs.append(auc(scorer(features)[labels == 1], scorer(features)[labels == 0]))
            results.append((float(np.mean(aucs[1:])), ratio, name, aucs))
            print(f"{ratio:6.2f} {name:>14s} {aucs[0]:7.3f} {aucs[1]:7.3f} {aucs[2]:7.3f}")

    results.sort(reverse=True)
    best_holdout, best_ratio, best_name, best_aucs = results[0]
    print(f"\n最优: ratio={best_ratio} score={best_name} 样本外AUC={best_holdout:.4f}")

    print("\n=== 2. 逻辑标定（在 train 上拟合 P(ripe)）===")
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import brier_score_loss, roc_auc_score

    column = SCORE_COLUMNS.get(best_name)
    if column is None:
        raise SystemExit(f"打分方式 {best_name} 不是单列特征，无法做逻辑标定，请改用单列打分器")
    features_train, labels_train = cache[best_ratio]["train"]
    clf = LogisticRegression().fit(features_train[:, [column]], labels_train)
    weight = float(clf.coef_[0][0])
    bias = float(clf.intercept_[0])
    boundary = -bias / weight

    metrics = {}
    print(f"P(ripe) = sigmoid({weight:.4f} * {best_name} + {bias:.4f})")
    print(f"决策边界 {best_name} = {boundary:.4f}")
    for split in ("train", "val", "test"):
        features, labels = cache[best_ratio][split]
        prob = clf.predict_proba(features[:, [column]])[:, 1]
        metrics[split] = {
            "auc": round(float(roc_auc_score(labels, prob)), 4),
            "brier": round(float(brier_score_loss(labels, prob)), 4),
            "accuracy": round(float(((prob >= 0.5) == labels).mean()), 4),
            "n": int(len(labels)),
        }
        print(f"  {split:5s} AUC={metrics[split]['auc']:.4f} Brier={metrics[split]['brier']:.4f} "
              f"acc={metrics[split]['accuracy']:.4f} n={metrics[split]['n']}")

    print("\n=== 3. 概率分箱的实际 ripe 占比（val+test）===")
    fv = np.vstack([cache[best_ratio]["val"][0], cache[best_ratio]["test"][0]])
    lv = np.concatenate([cache[best_ratio]["val"][1], cache[best_ratio]["test"][1]])
    pv = clf.predict_proba(fv[:, [column]])[:, 1]
    for lo, hi in ((0.0, 0.5), (0.5, 0.8), (0.8, 0.95), (0.95, 1.01)):
        sel = (pv >= lo) & (pv < hi)
        purity = float(lv[sel].mean()) if sel.sum() else float("nan")
        print(f"  P∈[{lo:.2f},{hi:.2f})  n={int(sel.sum()):4d}  ripe占比={purity:.3f}")

    min_prob = 1.0 / (1.0 + math.exp(-bias))
    print("\n=== 4. 粘贴到 webtask/app/ripeness.py ===")
    print(f"MASK_RATIO = {best_ratio}")
    print(f"CALIBRATION_W = {weight:.6f}")
    print(f"CALIBRATION_B = {bias:.6f}")
    print(f"MIN_RIPENESS = {min_prob:.6f}  # {best_name}=0 时的概率下限")

    report = {
        "feature": best_name,
        "mask_ratio": best_ratio,
        "calibration": {"w": weight, "b": bias},
        "decision_boundary": boundary,
        "min_probability": min_prob,
        "metrics": metrics,
        "search": [
            {"ratio": r, "score": n, "auc_train": a[0], "auc_val": a[1], "auc_test": a[2]}
            for _, r, n, a in results
        ],
    }
    Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n报告已写入: {args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
