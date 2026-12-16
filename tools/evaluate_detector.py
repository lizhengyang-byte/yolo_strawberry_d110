"""在固定划分上评测检测模型，可选成熟度门限。

服务默认 `CONF=0.25` 时，旧模型（`run/v8n_strawberry_base`）在 test 集上精确率
只有 0.183：大量低置信度假阳性把果实计数严重抬高。本脚本用于：

1. 比较不同权重、不同置信度阈值下的 P/R/F1；
2. 评估"成熟度门限"——只保留成熟度 ≥ 阈值的 RP 目标——能滤掉多少假阳性；
3. 为 `webtask/app/config.py` 的默认 CONF 与是否启用门限提供依据。

指标按 COCO 惯例：预测框与同类别真值框 IoU ≥ 0.5 记为 TP，一图内一对一匹配。

用法（项目根目录）：
    python -m tools.evaluate_detector
    python -m tools.evaluate_detector --weights run/v8s_strawberry/weights/best.pt
    python -m tools.evaluate_detector --weights run/v8s_strawberry/weights/best.pt \
        --confs 0.25 0.5 --gates 0 0.5 0.8 --split test
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "dataset"

IOU_THRESHOLD = 0.5


def read_image(path: Path) -> np.ndarray | None:
    """Unicode-safe 读取（项目路径含中文，cv2.imread 会失败）。"""
    try:
        buffer = np.fromfile(str(path), dtype=np.uint8)
    except OSError:
        return None
    if buffer.size == 0:
        return None
    return cv2.imdecode(buffer, cv2.IMREAD_COLOR)


def load_split(split: str) -> list[tuple[np.ndarray, list[tuple[int, tuple[float, ...]]]]]:
    """返回 [(图像, [(类别, 像素 xyxy), ...]), ...]。"""
    from webtask.app.ripeness import estimate_ripeness  # noqa: F401  (确保依赖可用)

    label_index = {path.stem: path for path in DATASET.glob("labels/**/*.txt")}
    list_file = DATASET / "splits" / f"{split}.txt"
    if not list_file.is_file():
        raise SystemExit(f"找不到 {list_file}，请先运行: python -m tools.prepare_dataset")

    samples = []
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
        ground_truths: list[tuple[int, tuple[float, ...]]] = []
        for raw in label_path.read_text(encoding="utf-8").strip().split("\n"):
            parts = raw.split()
            if len(parts) < 5:
                continue
            cx, cy, w, h = map(float, parts[1:5])
            ground_truths.append(
                (
                    int(parts[0]),
                    (
                        (cx - w / 2) * width,
                        (cy - h / 2) * height,
                        (cx + w / 2) * width,
                        (cy + h / 2) * height,
                    ),
                )
            )
        samples.append((image, ground_truths))
    return samples


def iou(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def evaluate(model, samples, conf: float, gate: float | None) -> dict:
    """按类别统计 TP/FP/FN，并汇总 P/R/F1。

    @param gate 成熟度门限；None 表示不启用。启用时只保留成熟度 ≥ gate 的 RP 目标。
    """
    from webtask.app.ripeness import estimate_ripeness

    tp = fp = fn = 0
    per_class: dict[int, dict[str, int]] = {}

    for image, ground_truths in samples:
        result = model.predict(image, imgsz=640, conf=conf, iou=0.45, verbose=False)[0]
        predictions: list[tuple[int, tuple[float, ...]]] = []
        for box, cls in zip(result.boxes.xyxy.tolist(), result.boxes.cls.tolist()):
            class_id = int(cls)
            if gate is not None and class_id == 1:  # ripe
                ripeness = estimate_ripeness(
                    image,
                    (int(box[0]), int(box[1]), int(box[2] - box[0]), int(box[3] - box[1])),
                )
                if ripeness is None or ripeness.ripeness < gate:
                    continue
            predictions.append((class_id, tuple(box)))

        used: set[int] = set()
        for class_id, box in predictions:
            stats = per_class.setdefault(class_id, {"tp": 0, "fp": 0, "fn": 0})
            best_iou, best_index = 0.0, -1
            for index, (gt_class, gt_box) in enumerate(ground_truths):
                if index in used or gt_class != class_id:
                    continue
                value = iou(box, gt_box)
                if value >= IOU_THRESHOLD and value > best_iou:
                    best_iou, best_index = value, index
            if best_index >= 0:
                used.add(best_index)
                tp += 1
                stats["tp"] += 1
            else:
                fp += 1
                stats["fp"] += 1

        missed = len(ground_truths) - len(used)
        fn += missed
        for index, (gt_class, _) in enumerate(ground_truths):
            if index not in used:
                per_class.setdefault(gt_class, {"tp": 0, "fp": 0, "fn": 0})["fn"] += 1

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "conf": conf,
        "gate": gate,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "per_class": per_class,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="评测检测模型")
    parser.add_argument(
        "--weights",
        default=str(ROOT / "run" / "v8n_strawberry_base" / "weights" / "best.pt"),
        help="待评测权重",
    )
    parser.add_argument("--split", default="test", choices=["train", "val", "test"])
    parser.add_argument("--confs", type=float, nargs="+", default=[0.25, 0.4, 0.5, 0.6, 0.7])
    parser.add_argument(
        "--gates",
        type=float,
        nargs="*",
        default=[],
        help="成熟度门限候选；0 表示不启用，写多个则与 conf 组合评测",
    )
    parser.add_argument("--report", default=None, help="结果 JSON 输出路径")
    return parser.parse_args()


def main() -> int:
    import sys

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    args = parse_args()
    from ultralytics import YOLO

    model = YOLO(args.weights)
    samples = load_split(args.split)
    print(f"权重: {args.weights}")
    print(f"划分: {args.split}（{len(samples)} 张图）\n")

    gates = args.gates or [0.0]
    print(f"{'conf':>6s} {'gate':>6s} {'TP':>6s} {'FP':>6s} {'FN':>6s} {'P':>7s} {'R':>7s} {'F1':>7s}")
    results = []
    for conf in args.confs:
        for gate in gates:
            metrics = evaluate(model, samples, conf, gate if gate > 0 else None)
            results.append(metrics)
            print(
                f"{conf:6.2f} {gate:6.2f} {metrics['tp']:6d} {metrics['fp']:6d} {metrics['fn']:6d} "
                f"{metrics['precision']:7.3f} {metrics['recall']:7.3f} {metrics['f1']:7.3f}"
            )

    best = max(results, key=lambda item: item["f1"])
    print(
        f"\n最佳 F1={best['f1']:.3f}（conf={best['conf']}, gate={best['gate']}）"
        f" P={best['precision']:.3f} R={best['recall']:.3f}"
    )

    if args.report:
        Path(args.report).write_text(
            json.dumps(
                {"weights": args.weights, "split": args.split, "results": results},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print(f"报告已写入: {args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
