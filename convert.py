"""下载并转换草莓数据集。

下载支持断点续传：
- 已完整下载的文件直接复用（基于 .ndjson-assets 中现有数据）；
- 未完成的下载保存在同目录的 .<文件名>.part，下次运行用 HTTP Range 从断点继续；
- 只有完整文件才会被原子替换为正式文件名，转换阶段不会读到半截文件。
"""

import asyncio
import hashlib
import json
import os
from pathlib import Path

import aiohttp
from ultralytics.data.converter import convert_ndjson_to_yolo
from ultralytics.utils import TQDM, clean_url

# 改成你自己的 ndjson 文件路径
NDJSON_FILE = Path("./dataset/strawberry-dataset-for-object-detection.ndjson")
# 输出目录，转换后标准 YOLO 数据集放这里
OUT_DIR = Path("./strawberry_yolo")
# ultralytics 的资产缓存目录（内容哈希命名），复用它即可跳过已下载的数据
ASSET_POOL = OUT_DIR / ".ndjson-assets"

MAX_RETRIES = 5
CONCURRENCY = 16
CHUNK_SIZE = 1 << 20
TIMEOUT = aiohttp.ClientTimeout(sock_connect=30, sock_read=120)


def asset_path(url: str) -> Path:
    """复刻 ultralytics 的资产命名规则，保证下载结果能被转换器直接复用。"""
    source = Path(clean_url(url))
    return ASSET_POOL / f"{hashlib.sha256(str(source).encode()).hexdigest()}{source.suffix}"


def is_complete(path: Path) -> bool:
    """判断文件是否已完整下载：JPEG 校验文件尾 FFD9，避免把中断文件当成完整文件。"""
    try:
        if not path.is_file() or path.stat().st_size == 0:
            return False
        if path.suffix.lower() in {".jpg", ".jpeg"}:
            with path.open("rb") as file:
                file.seek(-2, os.SEEK_END)
                return file.read(2) == b"\xff\xd9"
        return True
    except OSError:
        return False


def total_size(content_range: str) -> int | None:
    """从 Content-Range（如 bytes 100-999/1000）中解析文件总大小。"""
    if "/" in content_range:
        value = content_range.rsplit("/", 1)[-1]
        if value.isdigit():
            return int(value)
    return None


async def download_one(session, semaphore, url, target, bar, stats):
    """下载单个文件；目标已完整则跳过，否则从 .part 断点续传。"""
    async with semaphore:
        if is_complete(target):
            stats["skipped"] += 1
            bar.update(1)
            return True

        part = target.with_name(f".{target.name}.part")
        for attempt in range(1, MAX_RETRIES + 1):
            offset = part.stat().st_size if part.is_file() else 0
            headers = {"Range": f"bytes={offset}-"} if offset else None
            try:
                async with session.get(url, headers=headers, timeout=TIMEOUT) as response:
                    if response.status == 416 and offset:
                        # 断点已经等于/超过文件长度：正好等于则视为下完，否则从头再来
                        expected = total_size(response.headers.get("Content-Range", ""))
                        if expected == offset:
                            os.replace(part, target)
                            stats["downloaded"] += 1
                            bar.update(1)
                            return True
                        part.unlink(missing_ok=True)
                        raise IOError("断点位置无效，重新下载")

                    response.raise_for_status()

                    if response.status == 206:
                        # 服务器接受 Range，从 offset 处继续追加
                        expected = total_size(response.headers.get("Content-Range", ""))
                        start = offset
                    else:
                        # 服务器忽略 Range 或链接已变化，只能从头覆盖下载
                        expected = total_size(response.headers.get("Content-Length", ""))
                        start = 0

                    target.parent.mkdir(parents=True, exist_ok=True)
                    with part.open("ab" if start else "wb") as file:
                        async for chunk in response.content.iter_chunked(CHUNK_SIZE):
                            file.write(chunk)
                        file.flush()
                        os.fsync(file.fileno())

                size = part.stat().st_size
                if expected is not None and size < expected:
                    raise IOError(f"下载不完整（{size}/{expected} 字节）")

                os.replace(part, target)
                stats["downloaded"] += 1
                bar.update(1)
                return True
            except asyncio.CancelledError:
                raise
            except Exception as error:
                if attempt == MAX_RETRIES:
                    stats["failed"] += 1
                    bar.update(1)
                    bar.write(f"❌ 下载失败：{clean_url(url)}（{error}）")
                    return False
                await asyncio.sleep(min(2**attempt, 30))

        return False


async def ensure_assets(records) -> tuple[bool, dict]:
    """基于现有缓存补齐缺失的图片；同一次运行内按 URL 去重。"""
    urls = {}
    for record in records:
        if isinstance(record.get("url"), str) and record["url"]:
            urls.setdefault(str(asset_path(record["url"])), record["url"])
        depth = record.get("depth")
        if isinstance(depth, dict) and isinstance(depth.get("url"), str) and depth["url"]:
            urls.setdefault(str(asset_path(depth["url"])), depth["url"])

    stats = {"skipped": 0, "downloaded": 0, "failed": 0}
    semaphore = asyncio.Semaphore(CONCURRENCY)
    with TQDM(total=len(urls), desc="检查/续传数据集资产", unit="file") as bar:
        async with aiohttp.ClientSession(trust_env=True) as session:
            results = await asyncio.gather(
                *[
                    download_one(session, semaphore, url, Path(path), bar, stats)
                    for path, url in urls.items()
                ]
            )
    return all(results), stats


async def main():
    if not NDJSON_FILE.is_file():
        raise SystemExit(f"找不到 ndjson 文件：{NDJSON_FILE}")

    with NDJSON_FILE.open(encoding="utf-8") as file:
        lines = [json.loads(line) for line in file if line.strip()]
    records = lines[1:]

    ok, stats = await ensure_assets(records)
    print(
        f"资产检查完成：复用 {stats['skipped']} 个，新下载 {stats['downloaded']} 个，"
        f"失败 {stats['failed']} 个"
    )
    if not ok:
        raise SystemExit("部分文件下载失败，.part 断点文件已保留，重新运行本脚本即可继续下载")

    yaml_path = await convert_ndjson_to_yolo(NDJSON_FILE, output_path=OUT_DIR)
    print("✅ 转换完成，yaml 路径：", yaml_path)


if __name__ == "__main__":
    asyncio.run(main())
