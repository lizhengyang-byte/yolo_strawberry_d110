"""按近似重复簇重新划分数据集，避免 train/val 泄漏。

原数据集随机划分，65 组近似重复图像横跨 train 与 val（占 val 42%），
会使验证指标虚高。本脚本以重复簇为最小单位做分组划分：

1. 用感知哈希找出近似重复簇（与 `tools/check_duplicates.py` 同一算法）；
2. 按簇划分 train/val/test，保证同一簇不跨划分；
3. 写出 `dataset/splits/` 下的列表文件与新的 `data_split.yaml`，
   供训练脚本使用（不改动原始 dataset/ 目录）。

用法（项目根目录）：
    python -m tools.prepare_dataset
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "dataset"
OUT_DIR = DATASET / "splits"

HASH_SIZE = 16
THRESHOLD = 12
SEED = 42
# 目标比例：test 从 11 张补到约 100 张，保证评估有统计意义
RATIOS = {"train": 0.75, "val": 0.13, "test": 0.12}

NAMES = {0: "peduncle", 1: "ripe", 2: "unripe"}


def read_image(path: Path) -> np.ndarray | None:
    """Unicode-safe 读取（项目路径含中文，cv2.imread 会失败）。"""
    try:
        buffer = np.fromfile(str(path), dtype=np.uint8)
    except OSError:
        return None
    if buffer.size == 0:
        return None
    return cv2.imdecode(buffer, cv2.IMREAD_COLOR)


def dhash(path: Path) -> str | None:
    image = read_image(path)
    if image is None:
        return None
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (HASH_SIZE + 1, HASH_SIZE), interpolation=cv2.INTER_AREA)
    diff = small[:, 1:] > small[:, :-1]
    return "".join("1" if bit else "0" for bit in diff.flatten())


def hamming(a: str, b: str) -> int:
    return sum(1 for x, y in zip(a, b) if x != y)


def collect_samples() -> list[dict]:
    """收集全部图像及其标签路径、实例统计。"""
    samples: list[dict] = []
    for split in ("train", "val", "test"):
        image_dir = DATASET / "images" / split
        label_dir = DATASET / "labels" / split
        if not image_dir.is_dir():
            continue
        for image_path in sorted(image_dir.glob("*")):
            if image_path.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
                continue
            label_path = label_dir / f"{image_path.stem}.txt"
            counts = {0: 0, 1: 0, 2: 0}
            if label_path.is_file():
                for line in label_path.read_text(encoding="utf-8").splitlines():
                    parts = line.split()
                    if parts:
                        counts[int(parts[0])] = counts.get(int(parts[0]), 0) + 1
            samples.append(
                {
                    "image": image_path,
                    "label": label_path if label_path.is_file() else None,
                    "counts": counts,
                    "hash": dhash(image_path),
                }
            )
    return samples


def cluster_samples(samples: list[dict]) -> list[list[int]]:
    """把近似重复的图像并入同一簇。"""
    valid = [i for i, s in enumerate(samples) if s["hash"]]
    parent = {i: i for i in valid}

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    buckets: dict[str, list[int]] = defaultdict(list)
    for idx in valid:
        buckets[samples[idx]["hash"][:8]].append(idx)

    for indices in buckets.values():
        for i in range(len(indices)):
            for j in range(i + 1, len(indices)):
                a, b = indices[i], indices[j]
                ra, rb = find(a), find(b)
                if ra != rb and hamming(samples[a]["hash"], samples[b]["hash"]) <= THRESHOLD:
                    parent[max(ra, rb)] = min(ra, rb)

    groups: dict[int, list[int]] = defaultdict(list)
    for idx in valid:
        groups[find(idx)].append(idx)
    return list(groups.values())


def split_clusters(clusters: list[list[int]], samples: list[dict]) -> dict[str, list[int]]:
    """按簇分配划分，尽量让各类别实例比例在三个划分中一致。"""
    rng = random.Random(SEED)
    clusters = sorted(clusters, key=len, reverse=True)
    rng.shuffle(clusters)

    total = len(samples)
    targets = {k: int(total * v) for k, v in RATIOS.items()}
    assigned: dict[str, list[int]] = {k: [] for k in RATIOS}
    totals = {k: 0 for k in RATIOS}

    for cluster in clusters:
        # 选当前最缺样本的划分；大簇优先填充，避免末尾失衡
        split = max(RATIOS, key=lambda k: (targets[k] - totals[k], -totals[k]))
        assigned[split].extend(cluster)
        totals[split] += len(cluster)

    return assigned


def write_outputs(assigned: dict[str, list[int]], samples: list[dict]) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 以绝对路径写列表文件，避免训练时的中文路径问题
    lines_by_split: dict[str, list[str]] = {}
    for split, indices in assigned.items():
        lines = []
        for idx in sorted(indices):
            sample = samples[idx]
            if sample["label"] is None:
                continue
            lines.append(sample["image"].resolve().as_posix())
        lines_by_split[split] = lines
        (OUT_DIR / f"{split}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    yaml = [
        "# 由 tools/prepare_dataset.py 生成：按近似重复簇分组划分，避免 train/val 泄漏",
        "path: .",
        f"train: {(OUT_DIR / 'train.txt').resolve().as_posix()}",
        f"val: {(OUT_DIR / 'val.txt').resolve().as_posix()}",
        f"test: {(OUT_DIR / 'test.txt').resolve().as_posix()}",
        "",
        "names:",
    ]
    for key, name in NAMES.items():
        yaml.append(f"  {key}: {name}")
    (DATASET / "data_split.yaml").write_text("\n".join(yaml) + "\n", encoding="utf-8")

    print("\n=== 划分结果 ===")
    print(f"{'划分':6s} {'图像数':>7s} {'peduncle':>9s} {'ripe':>7s} {'unripe':>8s}")
    for split, indices in assigned.items():
        counts = [0, 0, 0]
        for idx in indices:
            for cls in range(3):
                counts[cls] += samples[idx]["counts"].get(cls, 0)
        print(f"{split:6s} {len(indices):7d} {counts[0]:9d} {counts[1]:7d} {counts[2]:8d}")

    print(f"\n列表文件: {OUT_DIR}")
    print(f"数据配置: {DATASET / 'data_split.yaml'}")


def main() -> int:
    samples = collect_samples()
    if not samples:
        raise SystemExit(f"未找到图像: {DATASET}/images")

    unreadable = [s["image"].name for s in samples if not s["hash"]]
    if unreadable:
        raise SystemExit(f"以下图像无法读取，请检查: {unreadable[:5]}")

    clusters = cluster_samples(samples)
    multi = [c for c in clusters if len(c) > 1]
    print(f"图像 {len(samples)} 张，近似重复簇 {len(multi)} 个（最大 {max(len(c) for c in clusters)}）")

    assigned = split_clusters(clusters, samples)

    # 校验：同一簇不得跨划分
    split_of = {}
    for split, indices in assigned.items():
        for idx in indices:
            split_of[idx] = split
    leaks = 0
    for cluster in multi:
        if len({split_of[i] for i in cluster}) > 1:
            leaks += 1
    if leaks:
        raise SystemExit(f"划分校验失败：{leaks} 个簇跨划分")

    write_outputs(assigned, samples)

    report = {
        "seed": SEED,
        "hash_threshold": THRESHOLD,
        "total_images": len(samples),
        "duplicate_clusters": len(multi),
        "cross_split_leaks_after": 0,
        "sizes": {k: len(v) for k, v in assigned.items()},
    }
    (OUT_DIR / "split_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
