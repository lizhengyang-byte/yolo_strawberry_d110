"""检查数据集中是否存在近似重复图像。

机器人相机连续帧往往高度相似，若随机划分 train/val 会造成泄漏、mAP 虚高。
本脚本用感知哈希找出近似重复簇，供 `prepare_dataset.py` 做分组划分。

用法（项目根目录）：
    python -m tools.check_duplicates
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "dataset"
HASH_SIZE = 16
THRESHOLD = 12  # 汉明距离阈值，越小越严格


def read_image(image_path: Path) -> np.ndarray | None:
    """读取图像。

    `cv2.imread` 在 Windows 上不接受含非 ASCII 字符的路径，而本项目路径含中文，
    因此统一走 `np.fromfile` + `cv2.imdecode`。
    """
    try:
        buffer = np.fromfile(str(image_path), dtype=np.uint8)
    except OSError:
        return None
    if buffer.size == 0:
        return None
    return cv2.imdecode(buffer, cv2.IMREAD_COLOR)


def dhash(image_path: Path) -> str | None:
    """计算差值感知哈希（对亮度变化鲁棒）。"""
    image = read_image(image_path)
    if image is None:
        return None
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (HASH_SIZE + 1, HASH_SIZE), interpolation=cv2.INTER_AREA)
    diff = small[:, 1:] > small[:, :-1]
    return "".join("1" if bit else "0" for bit in diff.flatten())


def hamming(a: str, b: str) -> int:
    return sum(1 for x, y in zip(a, b) if x != y)


def main() -> int:
    records: list[dict] = []
    unreadable: list[str] = []

    for split in ("train", "val", "test"):
        image_dir = DATASET / "images" / split
        if not image_dir.is_dir():
            continue
        for path in sorted(image_dir.glob("*")):
            if path.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
                continue
            digest = dhash(path)
            if digest is None:
                unreadable.append(str(path))
                continue
            records.append({"split": split, "path": path, "hash": digest})

    print(f"图像总数: {len(records)}（不可读 {len(unreadable)}）")

    # 并查集：把互为近似重复的图像并入同一簇
    parent = list(range(len(records)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i: int, j: int) -> None:
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[max(ri, rj)] = min(ri, rj)

    # 按哈希分桶比较，避免 O(n^2) 全量比对
    buckets: dict[str, list[int]] = defaultdict(list)
    for idx, record in enumerate(records):
        buckets[record["hash"][:8]].append(idx)

    pairs = 0
    for indices in buckets.values():
        for i in range(len(indices)):
            for j in range(i + 1, len(indices)):
                a, b = indices[i], indices[j]
                if hamming(records[a]["hash"], records[b]["hash"]) <= THRESHOLD:
                    union(a, b)
                    pairs += 1

    clusters: dict[int, list[int]] = defaultdict(list)
    for idx in range(len(records)):
        clusters[find(idx)].append(idx)

    multi = {k: v for k, v in clusters.items() if len(v) > 1}
    print(f"近似重复对: {pairs}  |  重复簇: {len(multi)}")

    # 跨划分的泄漏：同一簇横跨 train/val 或 train/test
    leaks = []
    for members in multi.values():
        splits = {records[i]["split"] for i in members}
        if len(splits) > 1:
            leaks.append(
                {
                    "splits": sorted(splits),
                    "files": [records[i]["path"].name for i in members][:6],
                    "size": len(members),
                }
            )

    print(f"跨划分泄漏簇: {len(leaks)}")
    for leak in leaks[:10]:
        print(f"  {leak['splits']} x{leak['size']}: {leak['files'][:3]}")

    sizes = sorted((len(v) for v in multi.values()), reverse=True)
    print(f"最大簇大小: {sizes[:10] if sizes else '无'}")

    out = ROOT / "dataset" / "duplicate_report.json"
    out.write_text(
        json.dumps(
            {
                "threshold": THRESHOLD,
                "total_images": len(records),
                "duplicate_clusters": len(multi),
                "cross_split_leaks": leaks,
                "unreadable": unreadable,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"报告已写入: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
