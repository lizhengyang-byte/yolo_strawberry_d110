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

当前实测通过的运行环境如下。

| 项目 | 版本 / 配置 |
| --- | --- |
| 操作系统 | Windows 11（10.0.26200） |
| Python | 3.12.10（系统解释器，未使用虚拟环境） |
| Python 路径 | `C:\Users\30353\AppData\Local\Programs\Python\Python312\python.exe` |
| GPU | NVIDIA T1200 Laptop GPU |
| CUDA | 12.4（PyTorch `cu124` 构建） |

关键依赖版本：

| 依赖 | 版本 |
| --- | --- |
| ultralytics | 8.4.202 |
| ultralytics-platform | 0.1.102 |
| ultralytics-thop | 2.2.5 |
| torch | 2.6.0+cu124 |
| torchvision | 0.21.0+cu124 |
| opencv-python | 5.0.0.93 |
| numpy | 2.4.6 |
| aiohttp | 3.14.1 |
| PyYAML | 6.0.3 |
| Pillow | 12.3.0 |
| matplotlib | 3.11.0 |
| pandas | 2.3.3 |
| seaborn | 0.13.2 |
| scipy | 1.15.3 |
| tqdm | 4.68.3 |

复现安装：

```bash
pip install torch==2.6.0 torchvision==0.21.0 --index-url https://download.pytorch.org/whl/cu124
pip install ultralytics==8.4.202 ultralytics-platform==0.1.102 aiohttp==3.14.1
```

> `train.py` 默认 `device=0` 使用上述 NVIDIA GPU；无 GPU 时把 `device` 改成 `"cpu"`。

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
- 缺少依赖时脚本会给出明确提示：Python 依赖用 `--install` 或 `pip install -r webtask/requirements.txt`，
  前端依赖用 `npm install`（在 `strawberry-ai-dashboard` 目录下执行）。
