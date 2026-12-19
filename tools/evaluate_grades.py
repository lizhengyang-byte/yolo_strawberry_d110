"""报告赛题三档（青果 / 转色果 / 成熟果）在指定划分上的纯度。

三档由 `webtask/app/ripeness.py` 的连续颜色分数切出（青果 <0.25、转色果 <0.95、
成熟果 ≥0.95），**不改动 YOLO 类别**——标注只有 ripe / unripe 两类。本脚本回答
一个问题：按颜色分数切出的每一档里，标注类别的一致程度有多高。

口径（引用数字时必须一起说明）：

- 在**标注框**上算颜色分数，不经过检测器，因此结果只反映颜色模型本身，
  不含检测误差；
- 纯度 = 该档内占多数的标注类别所占比例（青果档看 unripe 占比，成熟果档看
  ripe 占比，转色果档取两者较大者）；
- 划分取 `dataset/splits/<split>.txt`（无近似重复泄漏的分组划分），不用目录。

用法（项目根目录）：

    python -m tools.evaluate_grades --split test
    python -m tools.evaluate_grades --split train val test --report doc/grades_result.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from webtask.app.ripeness import (  # noqa: E402
    GRADE_GREEN_MAX,
    GRADE_RIPE_MIN,
    estimate_ripeness,
    grade_of,
)

DATASET = ROOT / "dataset"
GRADES = ("青果", "转色果", "成熟果")


def read_image(path: Path) -> np.ndarray | None:
    """Unicode-safe 读取（项目路径含中文，cv2.imread 会失败）。"""
    try:
        buffer = np.fromfile(str(path), dtype=np.uint8)
    except OSError:
        return None
    if buffer.size == 0:
        return None
    return cv2.imdecode(buffer, cv2.IMREAD_COLOR)


def load_split(split: str) -> list[tuple[np.ndarray, list[tuple[int, tuple[int, int, int, int]]]]]:
    """返回 [(图像, [(类别, 像素 xywh), ...]), ...]；类别 1=ripe，2=unripe。"""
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
        boxes: list[tuple[int, tuple[int, int, int, int]]] = []
        for raw in label_path.read_text(encoding="utf-8").strip().split("\n"):
            parts = raw.split()
            if len(parts) < 5:
                continue
            cls = int(parts[0])
            if cls not in (1, 2):  # 果梗没有成熟度
                continue
            cx, cy, w, h = map(float, parts[1:5])
            boxes.append(
                (
                    cls,
                    (
                        int((cx - w / 2) * width),
                        int((cy - h / 2) * height),
                        int(w * width),
                        int(h * height),
                    ),
                )
            )
        samples.append((image, boxes))
    return samples


def auc(pos: np.ndarray, neg: np.ndarray) -> float:
    """Mann-Whitney U 形式的 AUC（含并列值 0.5 修正）。"""
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    matrix = pos[:, None] - neg[None, :]
    return float((matrix > 0).mean() + 0.5 * (matrix == 0).mean())


def evaluate(split: str) -> dict:
    samples = load_split(split)
    scores: list[float] = []
    labels: list[int] = []
    grades: list[str] = []
    skipped = 0

    for image, boxes in samples:
        for cls, bbox in boxes:
            result = estimate_ripeness(image, bbox)
            if result is None:  # 框过小或无有效像素
                skipped += 1
                continue
            scores.append(result.ripeness)
            labels.append(1 if cls == 1 else 0)
            grades.append(grade_of(result.ripeness) or GRADES[0])

    scores_arr = np.array(scores, dtype=np.float64)
    labels_arr = np.array(labels, dtype=np.int64)

    tiers = []
    for name in GRADES:
        index = np.array([grade == name for grade in grades], dtype=bool)
        n = int(index.sum())
        ripe = int(labels_arr[index].sum()) if n else 0
        unripe = n - ripe
        purity = (max(ripe, unripe) / n) if n else None
        tiers.append(
            {
                "grade": name,
                "n": n,
                "gtRipe": ripe,
                "gtUnripe": unripe,
                "ripeShare": round(ripe / n, 3) if n else None,
                "purity": round(purity, 3) if purity is not None else None,
            }
        )

    return {
        "split": split,
        "images": len(samples),
        "boxes": len(scores),
        "skippedBoxes": skipped,
        "gtRipe": int(labels_arr.sum()),
        "gtUnripe": int(len(labels_arr) - labels_arr.sum()),
        "auc": round(auc(scores_arr[labels_arr == 1], scores_arr[labels_arr == 0]), 3),
        "accuracyAt05": round(float(((scores_arr >= 0.5) == (labels_arr == 1)).mean()), 3),
        "cutPoints": {"greenMax": GRADE_GREEN_MAX, "ripeMin": GRADE_RIPE_MIN},
        "tiers": tiers,
    }


def print_report(report: dict) -> None:
    print(
        f"划分: {report['split']}（{report['images']} 张图，{report['boxes']} 个果实标注框，"
        f"跳过 {report['skippedBoxes']} 个）"
    )
    print(
        f"标注: ripe={report['gtRipe']} unripe={report['gtUnripe']} | "
        f"颜色分数 AUC={report['auc']} 准确率(0.5)={report['accuracyAt05']}"
    )
    print(
        f"切点: 青果 <{report['cutPoints']['greenMax']} <= 转色果 "
        f"<{report['cutPoints']['ripeMin']} <= 成熟果"
    )
    print(f"{'档':>6s} {'n':>5s} {'GT-ripe':>8s} {'GT-unripe':>10s} {'纯度':>7s}")
    for tier in report["tiers"]:
        purity = "—" if tier["purity"] is None else f"{tier['purity']:.3f}"
        print(
            f"{tier['grade']:>6s} {tier['n']:5d} {tier['gtRipe']:8d} "
            f"{tier['gtUnripe']:10d} {purity:>7s}"
        )


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    parser = argparse.ArgumentParser(description="赛题三档成熟度的纯度报告")
    parser.add_argument("--split", nargs="+", default=["test"], choices=["train", "val", "test"])
    parser.add_argument("--report", default=None, help="结果 JSON 输出路径")
    args = parser.parse_args()

    reports = [evaluate(split) for split in args.split]
    for index, report in enumerate(reports):
        if index:
            print()
        print_report(report)

    if args.report:
        out_path = Path(args.report)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps({"reports": reports}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"\n报告已写入: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
