"""训练草莓检测模型（改进版）。

相对原 `train.py` 的改进：
- 使用 `tools/prepare_dataset.py` 生成的分组划分（避免近似重复图像跨 train/val 泄漏）；
- 训练 300 轮并启用 early stopping（原脚本仅 1 轮，mAP@0.5=0.218）；
- 开启数据增强（原脚本 augment=false）；
- 默认 yolov8s（原 yolov8n），显存不足时用 --model yolov8n；
- 训练结束后在独立 test 集上评估并写出指标 JSON。

用法（项目根目录）：
    python -m tools.train_detector
    python -m tools.train_detector --model yolov8n --epochs 100 --batch 8
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ROOT / "dataset" / "data_split.yaml"
DEFAULT_PROJECT = ROOT / "run"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="训练草莓检测模型")
    parser.add_argument("--model", default="yolov8s.pt", help="预训练权重，显存不足用 yolov8n.pt")
    parser.add_argument("--data", default=str(DEFAULT_DATA), help="数据集 yaml")
    parser.add_argument("--epochs", type=int, default=300)
    parser.add_argument("--batch", type=int, default=8, help="4GB 显存建议 8")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--device", default="0", help="GPU 序号，或 cpu")
    parser.add_argument("--workers", type=int, default=0, help="Windows 上 0 最稳")
    parser.add_argument("--patience", type=int, default=50, help="early stopping 轮数")
    parser.add_argument("--name", default="v8s_strawberry")
    parser.add_argument("--project", default=str(DEFAULT_PROJECT))
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if not Path(args.data).is_file():
        raise SystemExit(
            f"找不到数据集配置 {args.data}\n请先运行: python -m tools.prepare_dataset"
        )

    from ultralytics import YOLO

    model = YOLO(args.model)

    results = model.train(
        data=args.data,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        workers=args.workers,
        project=os.path.abspath(args.project),
        name=args.name,
        exist_ok=True,
        patience=args.patience,
        # 数据增强：原脚本关闭了增强，是精度低的原因之一
        augment=True,
        hsv_h=0.015,
        hsv_s=0.7,
        hsv_v=0.4,
        degrees=10.0,
        translate=0.1,
        scale=0.5,
        shear=2.0,
        perspective=0.0,
        flipud=0.0,
        fliplr=0.5,
        mosaic=1.0,
        mixup=0.1,
        copy_paste=0.1,
        close_mosaic=10,
        # 优化器
        optimizer="auto",
        cos_lr=True,
        weight_decay=0.0005,
        seed=42,
        deterministic=False,
        plots=True,
        verbose=True,
    )

    save_dir = Path(results.save_dir)
    best = save_dir / "weights" / "best.pt"
    print(f"\n训练完成: {save_dir}")
    print(f"best.pt: {best}")

    metrics = {
        "model": args.model,
        "epochs": args.epochs,
        "imgsz": args.imgsz,
        "batch": args.batch,
        "data": args.data,
        "val": {k: round(float(v), 5) for k, v in results.results_dict.items()},
    }

    # 在独立 test 集上评估（若 yaml 含 test 字段）
    try:
        test_metrics = model.val(data=args.data, split="test", imgsz=args.imgsz, device=args.device)
        metrics["test"] = {k: round(float(v), 5) for k, v in test_metrics.results_dict.items()}
        print("\n=== test 集指标 ===")
        for key, value in metrics["test"].items():
            print(f"  {key}: {value}")
    except Exception as exc:  # noqa: BLE001 - test 评估失败不应影响已完成的训练
        print(f"\ntest 集评估跳过: {exc}")
        metrics["test"] = None

    (save_dir / "metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\n指标已写入: {save_dir / 'metrics.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
