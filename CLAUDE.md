# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

草莓果实识别与短期产量预测原型：用 YOLOv8n 训练检测模型（3 类：`peduncle`/果梗、`ripe`/成熟果、`unripe`/未成熟果），并通过一个 FastAPI 服务对外提供单片/批量/视频识别接口。代码分两层：

- **训练层**（仓库根目录脚本）：`train.py`、`check_dataset.py`、`convert.py`，产出权重 `run/v8n_strawberry_base/weights/best.pt`。
- **推理服务层**（`webtask/`）：FastAPI 算法服务，直接复用训练产物，接口契约见 `webtask/接口说明.md`。

运行环境固定为 Windows 11 + Python 3.12（系统解释器，无虚拟环境）+ CUDA 12.4（torch `cu124` 构建）。所有命令都用系统 `python`，并在**项目根目录**执行——模块路径（`webtask.app.main`）与脚本内的 `ROOT = parents[1]` 都依赖这一前提。

## 常用命令

```bash
# 训练（默认 device=0 用 GPU；无 GPU 时改 train.py 的 device="cpu"）
python train.py

# 改进版训练：用无泄漏分组划分 + 数据增强 + early stopping（推荐）
python -m tools.prepare_dataset      # 先按近似重复簇重新划分
python -m tools.train_detector       # 产出 run/v8s_strawberry/weights/best.pt

# 数据检查与标定
python -m tools.check_duplicates     # 找近似重复与跨划分泄漏
python -m tools.calibrate_ripeness   # 标定成熟度模型（掩码比例 + 逻辑系数）
python -m tools.evaluate_detector    # 评测 P/R/F1，可加 --gates 试成熟度门限

# 只验证、不训练（检查标注/路径是否正常）
python check_dataset.py

# 下载并转换 Ultralytics ndjson 数据集（需先有 dataset/strawberry-dataset-for-object-detection.ndjson）
python convert.py

# 安装服务依赖
pip install -r webtask/requirements.txt

# 启动算法服务（单进程，不要加 --workers；模型实例与内存状态都在进程内）
python -m uvicorn webtask.app.main:app --host 0.0.0.0 --port 8000

# 端到端冒烟测试（加载真实模型、跑真实图片，覆盖单片/批量/视频/鉴权等）
python -m webtask.smoke_test

# 导出离线接口文档到 doc/（openapi.json + api.html）
python -m webtask.export_openapi
```

没有 linter、没有 pytest 测试框架；`webtask/smoke_test.py` 是唯一测试入口，用 FastAPI 的 `TestClient` 直接驱动应用。`doc/` 目录由脚本自动生成，**不要手工编辑**。

## 架构要点

### 类别映射（贯穿训练与推理）
训练数据 `dataset/data.yaml` 定义 `0: peduncle / 1: ripe / 2: unripe`。推理侧在 `webtask/app/detector.py` 把这些类名映射为业务编码：`peduncle → PD(果梗)`、`ripe → RP(成熟果)`、`unripe → UR(未成熟果)`。下游计数、采收状态判断、估重都基于 `targetCode`（RP/UR/PD），不是基于原始类名。

### 模型版本与默认权重
服务默认加载 `run/v8s_strawberry/weights/best.pt`（版本号 `yolov8s-v2.0.0`），不存在时回退 `v8n_strawberry_base`，再回退 `yolov8n.pt`。`modelVersion` 由 `config._default_model_version()` 跟随实际权重生成——用 `MODEL_PATH` 指定其它权重时**必须同时设置 `MODEL_VERSION`**，否则响应里的版本号会与权重不符。

test 集（98 张，无泄漏分组划分）实测，conf=0.25：

| 模型 | P | R | F1 | 假阳性 |
| --- | --- | --- | --- | --- |
| yolov8n（旧，原随机划分） | 0.183 | 0.380 | 0.247 | 863 |
| yolov8s（新，无泄漏划分） | **0.687** | **0.679** | **0.683** | **157** |

各类别 F1：ripe 0.853 / unripe 0.583 / peduncle 0.505。默认置信度 `CONF=0.25` 在新模型上 F1 最优，无需调整。成熟度门限（`tools/evaluate_detector --gates`）在旧模型上能提 F1，在新模型上略降（0.683→0.675），**不启用**。

### 成熟度、估重、产量预测（三个"不编造"的模块）
这三个模块都遵循同一原则：**没有标定数据就不输出数字**，并在响应里明确说明缺什么，而不是回退到默认系数。

- **成熟度** `webtask/app/ripeness.py`：检测框内用颜色特征估计连续成熟度。特征是**饱和度加权的红色占比**，经逻辑回归标定为 `P(ripe)`（`CALIBRATION_W/B`）。实测 test 集 AUC 0.956；绿色与白色占比是**负信息**（标注框普遍混入叶片背景），不参与打分。`ripeness` 字段是阶段标签（成熟/近熟/转色/未熟），连续值在 `ripenessScore`。重新标定：`python -m tools.calibrate_ripeness`。
- **估重** `webtask/app/weight.py`：`果重 = a·area_cm2^b·(1+c·(ripeness-0.5))+d`，面积由像素面积经相机标定换算。未标定时 `weightAvailable=false` 且所有重量字段缺失。预测区间在超出标定面积范围时自动放宽。标定：`python -m tools.calibrate_weight --samples <实测CSV>`（**需现场采集实测果重**）。
- **产量预测** `webtask/app/yield_forecast.py`：物候/积温模型，基点温度 3°C、开花到成熟 536–558 度·日（文献值）。仅在**视频跟踪模式**下可用（需 `trackId` 跨帧去重）。未标定时只返回 `trackedFruits` 等可观测事实。标定文件 `models/phenology.json`（**需田间跟踪数据**）。

标定状态统一通过 `GET /healthz` 的 `weight` / `yieldForecast` 字段查询。

### 历史数据回归预测 `webtask/app/forecast.py`（第四个"不编造"模块）
与上面的物候/积温模型**不同**，这是一个独立于检测链路的**通用历史数据回归**引擎：
导入自定义字段的历史数据（JSON `rows` 或 CSV `content`）→ 选一个 sklearn 回归器拟合 → 预测未来。
- 数据集持久化到 `models/forecast/datasets/<id>.json`，模型（joblib 管道 + meta.json）到 `models/forecast/models/<id>/`，重启不丢失；目录由 `FORECAST_DIR` 环境变量覆盖。
- 五个模型：`linear`/`ridge`/`random_forest`/`gradient_boosting`/`svr`，统一 `TransformedTargetRegressor(StandardScaler 目标) + StandardScaler 特征` 管道——SVR/岭回归对尺度敏感，标准化后各模型都能工作。`_build_registry()` 惰性导入 sklearn，避免拖慢启动。
- 训练按**时间顺序**切分（`testRatio` 测试段），评估 R²/RMSE/MAE/MAPE，`residual_std` 用于预测区间 `±1.96σ`；有效样本不足（训练 <15 或测试 <3）直接 `ForecastError` 拒绝。
- 预测两种模式：`scenario`（显式未来行）与 `horizon`（按频率生成日期）；horizon 缺失特征用最近观测值回填并逐特征标记 `assumedFeatures`，绝不假装已知。滞后特征滚动回填。
- 端点（见 `webtask/接口说明.md` 第八节）：`POST /api/v1/forecast/datasets[/csv]`、`GET .../datasets[/{id}]`、`POST .../train`、`GET .../model-types`、`GET .../models[/{id}]`、`POST .../predict`；`ForecastError` 统一转 `ApiError(400)`。`GET /healthz` 的 `mlForecast` 字段返回引擎状态。
- `webtask/smoke_test.py` 用合成数据覆盖导入→训练→预测全链路（引擎切到临时目录，不污染仓库 `models/forecast/`）。

### 中文路径陷阱（Windows + cp936）
项目路径含中文，进程 locale 为 cp936 时 `cv2.imread(str(path))` 对**绝对路径**必然失败（按 GBK 编码 UTF-8 字符串，文件找不到），对相对路径则正常。全部读取统一走 `np.fromfile` + `cv2.imdecode`（见 `detector.read_image`、`tools/*.py` 的 `read_image`）。新增读图代码时不要用 `cv2.imread`。

同理，GBK 控制台下打印 `R²` 等字符会抛 `UnicodeEncodeError`——运行期输出用 ASCII（`R2`）。

### 推理服务（webtask/app/）的单例模型 + 线程串行模型
`main.py` 的 `lifespan` 在启动时加载**一个** `Detector`（`detector.py`）挂在 `app.state.service` 上。ultralytics 推理是同步且不保证可重入，所以 `Detector` 用 `threading.Lock` 串行化所有 `predict` 调用，端点通过 `asyncio.to_thread` 把推理丢到工作线程。视频跟踪用**独立的** `track_model` 实例（`bytetrack.yaml`），避免 track 状态泄漏到普通 `predict`，并用 `video_track_lock` 保证同一时刻只有一个视频占用 tracker。新增推理路径时不要绕过这把锁。

### 请求流转与错误语义
`service.py` 是业务核心：单片同步、批量异步（`asyncio.create_task` 后台跑，`code=200` 只表示已受理）、视频抽帧聚合。关键语义约定（违反会破坏接口契约）：
- 单片 `filePath` 不存在 → HTTP `404`；文件存在但解码/推理失败 → HTTP `200` + `resultStatus="FAILED"` + `errorCode`。
- 幂等：`taskId` 绑定结果；`batchId` 处理中/已完成重复提交 → `409`。
- 每个批量单图最终都要通过回调回传一次（成功或失败，见 `callback.py` 的重试）。
- 统一响应包络 `ApiResponse{code, msg, data}`；`schemas.py` 里的 Pydantic 模型与 `接口说明.md` 一一对应，改路由/模型后需重新 `python -m webtask.export_openapi`。

### 配置与状态
- 配置全部来自环境变量，集中在 `config.py` 的 `load_settings()`；`apiConfigId` 只覆盖 `conf/iou/imgsz/maxDet`，**不**支持按配置切换权重文件（`model_version` 始终回传实际加载版本）。覆盖文件格式见 `webtask/configs.json.example`。
- 状态（结果/批次/回调）全部在内存 `store.py`，重启即清空；这是刻意的单机无状态设计，需要持久化时替换 `store.py`。
- `API_KEY` 设置后所有接口要求 `Authorization: Bearer <API_KEY>`。

## 数据与权重（体积大，别误提交）
- `dataset/` 提交了海量图片资产（`dataset/.ndjson-assets/`）与标签（`dataset/labels/{train,test}/`、`data.yaml` 指向 `images/{train,val,test}`）。
- 权重 `yolov8n.pt`、`run/v8n_strawberry_base/weights/{best,last}.pt` 均已入库，服务默认加载 `best.pt`，不存在时回退 `yolov8n.pt`。
- `convert.py` 的输出目录是 `strawberry_yolo/`（而非 `dataset/`），会从 ndjson 断点续传下载资产后调用 `convert_ndjson_to_yolo` 生成标准 YOLO 数据集。

## Docker 启动

```bash
docker compose up -d --build   # 构建并启动两个容器
docker compose logs -f webtask # 查看算法服务日志
docker compose down            # 停止
```

- `webtask`（`Dockerfile`，端口 8000）：Python 3.12 + torch CPU + ultralytics，默认加载 `run/v8s_strawberry/weights/best.pt`、`DEVICE=cpu`。容器内 `filePath` 必须是容器内路径（如 `/app/run/v8s_strawberry/...`），宿主机图片需挂载。
- `web`（`web/Dockerfile`，nginx，端口 9527）：构建产物 + `/proxy-default/` 反代到 `webtask:8000`，访问 http://localhost:9527 。前端页面在浏览器端拼的 `http://127.0.0.1:8000` 在容器内不可用，所以必须走 nginx 反代路径。
