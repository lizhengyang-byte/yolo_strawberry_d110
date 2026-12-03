# yolo_strawberry_d110

## 项目目标

期望青年团队基于植物工厂巡检机器人/无人机视频流，完成一个**草莓果实识别与短期产量预测**模型/原型。

### 1. 果实检测与计数

- 在视频帧中自动识别草莓果实（含青果、转色果、成熟果三个层级）
- 输出每株/每层的果数与成熟度分布
- 计数准确率在遮挡、反光条件下不低于人工抽检水平

### 2. 产量估算

- 结合像素面积与标定参数，估算单果重区间
- 换算出每层、每栋棚的当日可采收量与未来 7–14 天的预计上市量

### 3. 可交付形态

- 提供可运行的算法模型或轻量 Web/桌面 Demo
- 能导入一段棚内视频或接入 RTSP 流
- 输出按日期的产量预测曲线与热力分布
- 标注漏检/误检样本供农艺员复核

> 不要求改造现有环境控制系统，不要求做大规模 AI 中台，聚焦“看得准、数得清、报得出”三个核心能力。

## 数据集

[platform.ultralytics.com/lizhengyang-byte/datasets/strawberry-dataset-for-object-detection](https://platform.ultralytics.com/lizhengyang-byte/datasets/strawberry-dataset-for-object-detection)

## 运行环境

下表为实测通过的运行环境（Python 3.11 及以上均可运行）。

| 项目 | 版本 / 配置 |
| --- | --- |
| 操作系统 | Windows 11（10.0.26200） |
| Python | 3.13.9（Anaconda，未使用虚拟环境） |
| Python 路径 | `E:\Anaconda\python.exe` |
| GPU | NVIDIA GeForce RTX 5090 D v2（24 GB，compute capability 12.0 / `sm_120`） |
| CUDA | 12.8（PyTorch `cu128` 构建，`torch.cuda.is_available() == True`） |
| Node.js / npm | 22.23.5 / 10.9.9（前端要求 Node ≥ 20.19 或 ≥ 22.12） |

关键依赖版本（完整清单见 [`requirements.txt`](./requirements.txt) 与 [`webtask/requirements.txt`](./webtask/requirements.txt)）：

| 依赖 | 版本 |
| --- | --- |
| ultralytics | 8.4.202 |
| ultralytics-platform | 0.1.102 |
| ultralytics-thop | 2.2.5 |
| torch | 2.11.0+cu128 |
| torchvision | 0.26.0+cu128 |
| opencv-python | 5.0.0.93 |
| numpy | 2.4.6 |
| aiohttp | 3.14.1 |
| PyYAML | 6.0.3 |
| Pillow | 12.3.0 |
| matplotlib | 3.11.0 |
| pandas | 2.3.3 |
| seaborn | 0.13.2 |
| scipy | 1.15.3 |
| tqdm | 4.67.1 |
| fastapi / uvicorn | 0.165.0 / 0.55.0 |
| httpx / python-multipart / lap | 0.28.1 / 0.0.34 / 0.5.14 |

复现安装：

```bash
# 1) 后端 + 算法依赖（含 CUDA 12.8 版 PyTorch）
pip install -r webtask/requirements.txt -r requirements.txt

# 2) 前端依赖
cd strawberry-ai-dashboard
npm install
```

> **CUDA 组必须成对安装。** `torch` / `torchvision` 的 `+cuXXX` 后缀只存在于 PyTorch 官方索引，
> 且不同 CUDA 索引的版本集合互不相交（`cu124` 只有 `2.6.0` / `0.21.0`，`cu128` 才有 `2.11.0` / `0.26.0`），
> 混用会直接报 `No matching distribution found`。RTX 50 系（`sm_120`）必须使用 `cu128` 及以上构建。
>
> **没有 NVIDIA GPU 时**：把 `requirements.txt` 中的 cu128 索引与 `torch` / `torchvision` 两行换成文件里
> 已注释好的 CPU 版本（`torch==2.11.0+cpu`、`torchvision==0.26.0+cpu`），并把 `train.py` 的 `device=0`
> 改成 `"cpu"`；后端无需改代码，`DEVICE=cpu` 环境变量或不设置该变量时 `resolve_device()`
> 会自动回退到 CPU。

训练（可选，产出 `run/v8n_strawberry_base/weights/best.pt`，后端会自动优先加载该权重）：

```bash
python train.py
```

> `train.py` 默认 `device=0`（第一块 NVIDIA GPU）、`imgsz=640`、`batch=8`、`epochs=100`。

## 一键启动前端 + 后端

根目录的 `setup.py` 会同时拉起 FastAPI 后端（`webtask`）与 Vite 前端（`strawberry-ai-dashboard`），
等待两者就绪后打印访问地址；按 `Ctrl+C` 会一起停止这两个服务。

```bash
python setup.py                 # 启动后端 + 前端
python setup.py --install       # 缺少 Python 依赖时先 pip 安装
python setup.py --backend-only  # 只启动后端（--frontend-only 只启动前端）
```

启动后访问：

| 服务 | 地址 |
| --- | --- |
| 前端驾驶舱 | http://127.0.0.1:5173/ |
| 后端 API 文档 | http://127.0.0.1:8000/docs |
| 后端健康检查 | http://127.0.0.1:8000/healthz |

常用参数：

| 参数 | 说明 |
| --- | --- |
| `--host` | 监听地址，默认 `127.0.0.1` |
| `--backend-port` | 后端端口，默认 `8000` |
| `--frontend-port` | 前端端口，默认 `5173` |
| `--api-url` | 前端代理的后端地址，默认由 `--host/--backend-port` 推导 |
| `--no-install` | 前端缺少 `node_modules` 时不自动执行 `npm install` |
| `--backend-timeout` / `--frontend-timeout` | 等待就绪的秒数，默认 180 / 90 |

说明：

- 前端必须通过 Vite 代理访问后端（`webtask` 未开启 CORS），因此请始终从前端端口进入页面。
- 如果后端端口上已经有本项目的实例在运行，`setup.py` 会直接复用，不会重复启动，退出时也不会关闭它。
- 缺少依赖时脚本会给出明确提示：Python 依赖用 `--install`，或手动执行
  `pip install -r webtask/requirements.txt -r requirements.txt`；
  前端依赖用 `npm install`（在 `strawberry-ai-dashboard` 目录下执行）。
