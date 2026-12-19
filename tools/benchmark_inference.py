"""推理速度基准：GPU 与 CPU 各跑一遍，输出 FPS 与单帧耗时。

为什么需要这个脚本：提交材料里的"识别速度"必须是实测数字，不能凭显卡型号
估算。本脚本用**服务实际使用的推理路径**（`Detector.detect` / `Detector.track_frame`，
含解码、成熟度、估重）计时，而不是只给模型前向计时：

- `single`：单片接口路径——读图解码 + 检测 + 成熟度 + 估重；
- `track`：视频抽帧路径——ByteTrack 跟踪 + 成熟度 + 逐帧估重（`track_frame`
  内部已含后两步）。帧在计时前先解码好，所以不含视频解码；每张图前重置
  跟踪器，所以也不含跨帧关联。整段视频的端到端吞吐见
  `tools/field_video_e2e`（含解码、抽帧、预测聚合）。

两种路径都在 test 划分（`dataset/splits/test.txt`）上跑，权重、imgsz、conf 与
服务默认一致。CPU 与 GPU 分两次加载模型，各自预热后计时；预热不计入统计。

用法（项目根目录）：

    python -m tools.benchmark_inference --out doc/benchmark_result.json
    python -m tools.benchmark_inference --devices cpu --limit 30

输出为 ASCII（GBK 控制台打印 `°`、中文会抛 UnicodeEncodeError），完整结果写 JSON。
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import time
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from webtask.app.config import load_settings, resolve_inference_config  # noqa: E402
from webtask.app.detector import Detector, read_image  # noqa: E402

DEFAULT_SPLIT = ROOT / "dataset" / "splits" / "test.txt"
WARMUP_IMAGES = 3


def load_images(split_file: Path, limit: int | None) -> list[Path]:
    """读取划分文件里的图片路径（划分文件是评测口径，不用目录）。"""
    if not split_file.is_file():
        raise SystemExit(f"找不到 {split_file}，请先运行: python -m tools.prepare_dataset")
    paths = [Path(line.strip()) for line in split_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    missing = [path for path in paths if not path.is_file()]
    if missing:
        raise SystemExit(f"划分文件里有 {len(missing)} 张图不存在，例如 {missing[0]}")
    return paths[:limit] if limit else paths


def summarize(latencies_ms: list[float]) -> dict:
    """单帧耗时统计（毫秒）与折算 FPS。"""
    ordered = sorted(latencies_ms)
    total = sum(ordered)
    return {
        "frames": len(ordered),
        "meanMs": round(statistics.fmean(ordered), 2),
        "medianMs": round(statistics.median(ordered), 2),
        "p95Ms": round(ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))], 2),
        "maxMs": round(ordered[-1], 2),
        "minMs": round(ordered[0], 2),
        "fps": round(len(ordered) * 1000.0 / total, 2) if total else None,
    }


def benchmark_device(device: str, images: list[Path], imgsz: int, conf: float) -> dict:
    """在指定设备上跑两种推理路径，返回各自耗时统计。"""
    import torch

    settings = load_settings()
    # 设备、imgsz、conf 与服务默认一致，只覆盖 device。
    settings = replace(settings, device=device, imgsz=int(imgsz), conf=float(conf))
    detector = Detector(settings)
    cfg = resolve_inference_config(settings, {}, api_config_id=0)
    resolved = detector.device
    device_name = resolved
    if str(resolved) not in {"cpu"} and torch.cuda.is_available():
        device_name = torch.cuda.get_device_name(int(resolved))

    # 预热：首帧包含 cudnn/cpu 线程池初始化，不计入统计。
    for path in images[:WARMUP_IMAGES]:
        detector.detect(str(path), cfg)

    single_ms: list[float] = []
    for path in images:
        started = time.perf_counter()
        detector.detect(str(path), cfg)
        single_ms.append((time.perf_counter() - started) * 1000.0)

    # 视频路径：同一批图当作帧送进跟踪器；每张图前重置跟踪状态，避免上一张的
    # 轨迹影响下一张的关联耗时。track_frame 内部已做成熟度与逐帧估重。
    track_ms: list[float] = []
    for path in images:
        frame = read_image(path)
        detector.reset_tracker()
        started = time.perf_counter()
        detector.track_frame(frame, cfg)
        track_ms.append((time.perf_counter() - started) * 1000.0)

    return {
        "device": str(resolved),
        "deviceName": device_name,
        "single": summarize(single_ms),
        "track": summarize(track_ms),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="推理速度基准（GPU / CPU）")
    parser.add_argument("--split-file", default=str(DEFAULT_SPLIT), help="图片清单（默认 test 划分）")
    parser.add_argument("--devices", nargs="*", default=None, help="设备列表，如 0 cpu；默认自动（有 GPU 则 GPU+CPU）")
    parser.add_argument("--limit", type=int, default=None, help="只跑前 N 张图")
    parser.add_argument("--imgsz", type=int, default=None, help="推理尺寸（默认取服务配置）")
    parser.add_argument("--conf", type=float, default=None, help="置信度阈值（默认取服务配置）")
    parser.add_argument("--out", default=str(ROOT / "doc" / "benchmark_result.json"), help="结果 JSON 路径")
    args = parser.parse_args()

    import torch
    import ultralytics

    settings = load_settings()
    imgsz = args.imgsz or settings.imgsz
    conf = args.conf if args.conf is not None else settings.conf
    images = load_images(Path(args.split_file), args.limit)

    devices = args.devices
    if not devices:
        devices = ["0", "cpu"] if torch.cuda.is_available() else ["cpu"]

    print(f"weights={settings.model_path}")
    print(f"modelVersion={settings.model_version} imgsz={imgsz} conf={conf} images={len(images)}")
    print(f"torch={torch.__version__} ultralytics={ultralytics.__version__}")

    runs = []
    for device in devices:
        print(f"[{device}] running ...")
        result = benchmark_device(device, images, imgsz, conf)
        runs.append(result)
        for mode, label in (("single", "single-image path"), ("track", "video-frame path (ByteTrack)")):
            stats = result[mode]
            print(
                f"[{device}] {label}: fps={stats['fps']} mean={stats['meanMs']}ms "
                f"median={stats['medianMs']}ms p95={stats['p95Ms']}ms max={stats['maxMs']}ms "
                f"frames={stats['frames']}"
            )

    payload = {
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "weights": settings.model_path,
        "modelVersion": settings.model_version,
        "imgsz": int(imgsz),
        "conf": float(conf),
        "images": len(images),
        "splitFile": str(Path(args.split_file)),
        "warmupImages": WARMUP_IMAGES,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "torch": torch.__version__,
            "ultralytics": ultralytics.__version__,
            "cudaAvailable": bool(torch.cuda.is_available()),
        },
        "note": (
            "single = decode + detect + ripeness + weight; "
            "track = ByteTrack + ripeness + per-frame weight on pre-decoded frames, "
            "tracker reset before each frame"
        ),
        "runs": runs,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"written {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
