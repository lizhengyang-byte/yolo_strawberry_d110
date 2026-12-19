# 草莓果实识别算法服务（FastAPI）

按 [接口说明.md](接口说明.md) 实现的算法侧服务。模型直接复用项目训练产物
`run/v8s_strawberry/weights/best.pt`（YOLOv8s，3 类：`peduncle` / `ripe` /
`unripe`），版本号 `yolov8s-v2.0.0`。该权重不存在时依次回退
`run/v8n_strawberry_base/weights/best.pt`、`yolov8n.pt`。

## 目录

```text
webtask/
├── 接口说明.md           # 接口契约
├── app/
│   ├── main.py           # FastAPI 路由、异常与鉴权
│   ├── schemas.py        # Pydantic 模型（与接口文档一一对应）
│   ├── detector.py       # YOLO 推理、类别映射、成熟度与估重挂载
│   ├── service.py        # 单片/批量/视频业务逻辑
│   ├── video.py          # 视频抽帧、跟踪去重与统计聚合
│   ├── ripeness.py       # 颜色成熟度（四档阶段 + 赛题三档）
│   ├── weight.py         # 果重估计（标定模型 / 经验系数）
│   ├── yield_forecast.py # 短期产量预测（物候/积温）
│   ├── empirical.py      # 经验系数与出处（文献值，未经本项目标定）
│   ├── forecast.py       # 历史数据回归预测（独立于检测链路）
│   ├── callback.py       # 结果回传客户端（含重试）
│   ├── store.py          # 内存态结果/批次/回调记录
│   ├── config.py         # 环境变量与 apiConfigId 配置
│   └── errors.py
├── smoke_test.py         # 端到端冒烟测试
├── export_openapi.py     # 导出 OpenAPI JSON 与 Swagger UI 页面
├── requirements.txt
└── configs.json.example  # apiConfigId 覆盖参数示例
```

## 运行

服务与训练共用系统 Python 3.12（已含 CUDA 版 torch / ultralytics），FastAPI 相关依赖：

```bash
pip install -r webtask/requirements.txt
```

在**项目根目录**启动（单进程，不要加 `--workers`，模型实例与内存状态都在进程内）：

```bash
python -m uvicorn webtask.app.main:app --host 0.0.0.0 --port 8000
```

启动后：

- 交互式接口文档：<http://127.0.0.1:8000/docs>
- OpenAPI 规范：<http://127.0.0.1:8000/openapi.json>
- 健康检查：`GET /healthz`

## 离线文档

将接口文档与 OpenAPI JSON 导出到项目根目录的 `doc/`（无需启动服务）：

```bash
python -m webtask.export_openapi
```

生成 `doc/openapi.json` 与内嵌规范的 `doc/api.html`，后者可直接双击打开（需联网加载 CDN 资源）。修改路由或 Pydantic 模型后重新执行即可。

## 配置（环境变量）

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `MODEL_PATH` | `run/v8s_strawberry/weights/best.pt`（存在时） | 模型权重路径 |
| `MODEL_VERSION` | `yolov8s-v2.0.0` | 默认模型版本，回调中原样返回；换权重时必须同步设置 |
| `DEVICE` | 自动 | `0` / `cpu`；留空时检测 CUDA |
| `IMGSZ` | `640` | 推理尺寸 |
| `CONF` | `0.25` | 置信度阈值（test 集上该值 F1 最优） |
| `IOU` | `0.45` | NMS IoU 阈值 |
| `MAX_DET` | `300` | 单图最大检测数 |
| `API_KEY` | 空 | 设置后，所有接口要求 `Authorization: Bearer <API_KEY>` |
| `PLATFORM_CALLBACK_URL` | 空 | 完整回调地址，如 `http://platform/api/ai/algo/callback/eval-result`；为空时回调只存内存 |
| `PLATFORM_TOKEN` | 空 | 回调时携带的 Bearer Token |
| `CALLBACK_RETRIES` | `5` | 回调最大重试次数 |
| `CALLBACK_TIMEOUT` | `10` | 单次回调超时（秒） |
| `CALLBACK_BACKOFF` | `1,5,30,120,600` | 重试间隔（秒） |
| `MAX_CONCURRENCY` | `2` | 批量推理并发上限（4GB 显存建议 1–2） |
| `MAX_VIDEO_MB` | `200` | 视频上传大小上限（MB） |
| `ESTIMATION_MODE` | `auto` | `auto` 有标定用标定、否则用文献经验系数；`empirical` 强制经验系数；`off` 未标定就拒绝出数 |
| `WEIGHT_MODEL_PATH` | `models/weight_model.json` | 果重标定模型（需现场实测果重标定） |
| `PHENOLOGY_PATH` | `models/phenology.json` | 物候标定文件（需田间跟踪数据） |
| `CAMERA_FOCAL_PX` | 空 | 相机内参 fx（像素）；与 `CAMERA_DISTANCE_M` 同时给出时按相机尺度估重 |
| `CAMERA_DISTANCE_M` | 空 | 相机到果实的工作距离（米） |
| `FORECAST_DIR` | `models/forecast` | 历史数据回归的数据集与模型目录 |
| `API_CONFIGS_FILE` | `webtask/configs.json` | `apiConfigId` 覆盖参数文件 |

`apiConfigId` 覆盖文件格式见 [configs.json.example](configs.json.example)；未命中时使用默认参数。

## 估重与产量预测的两种模式

**没有标定数据时默认也会出数，但每个数字都标着"经验估算·未标定"。**

| 模块 | 标定 | 经验估算（`auto` / `empirical`） | 关闭（`off`） |
| --- | --- | --- | --- |
| 估重 | `models/weight_model.json` + 相机参数 → `weightCalibrated=true` | 文献系数（密度 0.93 g/cm³、果厚/果宽 0.90、参考果宽 28.6 mm）→ `weightCalibrated=false` + 说明 | 不出数，`weightUnavailableReason` 说明缺什么 |
| 产量预测 | `models/phenology.json` → `calibrated=true` | 文献锚点（Jia 等 2016 发育分期 + 536–558 度·日）→ `calibrated=false` + `note` | 只返回 `trackedFruits` 等可观测事实 |

系数取值与出处见 `webtask/app/empirical.py` 文件头，以及 `GET /healthz` 的
`empiricalCoefficients` 字段。经验估重超过文献实测上限 33.0 g 的果实会被拒估
（`weightAvailable=false`，不带数字），因为那说明自标定像素尺度在该图不成立。

## 接口

| 方法 | 路径 | 方向 | 说明 |
| --- | --- | --- | --- |
| POST | `/api/v1/eval/single` | 平台 → 算法 | 单片同步识别 |
| POST | `/api/v1/eval/batch` | 平台 → 算法 | 批量异步识别，受理后立即返回 |
| POST | `/api/v1/eval/video` | 平台 → 算法 | 视频上传，抽帧识别并同步返回汇总 |
| POST | `/ai/algo/callback/eval-result` | 算法 → 平台 | 由本服务**主动调用**平台，不对外提供该路径 |
| GET | `/healthz` | — | 健康检查（含标定状态与经验系数） |
| GET | `/debug/results/{taskId}` | — | 查看内存中的单图结果 |
| GET | `/debug/batches/{batchId}` | — | 查看批次状态 |
| GET | `/debug/callbacks?limit=50` | — | 查看最近回调（未配置回调地址时为 `local`） |
| — | `/api/v1/forecast/*` | 平台 → 算法 | 历史数据回归预测，见接口说明第八节 |

单片请求示例：

```bash
curl -X POST http://127.0.0.1:8000/api/v1/eval/single \
  -H "Content-Type: application/json" \
  -d '{
    "traceId": "9f2c1a4b7d3e",
    "imageId": 1024,
    "imageName": "W01-03.jpg",
    "taskId": "ST20261202113000123",
    "apiConfigId": 1,
    "filePath": "dataset/images/val/02a0f159d9da12590be8a3266406782f_658.jpg"
  }'
```

## 行为约定

- **单片失败语义**：`filePath` 不存在返回 `404`；文件可定位但解码/推理失败返回 `200`，`resultStatus = FAILED`。
- **批量**：`code = 200` 仅表示受理；每张图最终都会通过回调回传一次（`SUCCESS` 或 `FAILED`）。
- **幂等**：`taskId` 绑定结果；`batchId` 处理中或已完成时重复提交返回 `409`。
- **回调分组**：当前按"单图一次回调"发送，同一 `traceId` / `batchId` 多次回调，平台按 `taskId` 合并。
- **视频**：`multipart/form-data` 上传，按 `sampleFps` 抽帧、`maxFrames` 封顶；同步返回逐帧计数与汇总，不发送回调。默认启用 ByteTrack 跟踪，`summary.tracking.unique*` 为单段视频内按 `trackId` 去重的结果；传 `tracking=false` 可关闭。逐帧检测数仍是累计值。产量预测需要 `tracking=true` 与 `meanTempC`。
- **状态存储**：结果、批次、回调记录都在内存，服务重启即清空；生产环境如需持久化可替换 `store.py`。

## 冒烟测试

在项目根目录执行（会加载真实模型并跑一张真实图片）：

```bash
python -m webtask.smoke_test
```

覆盖：单片成功、单片文件不存在（404）、批量成功 + 批量单图失败、批次重复提交（409）、视频上传识别（含跟踪开/关、带/不带气温）、错误模型版本、参数校验、本地回调留存、经验估算的"未标定"标记与拒估上限、`ESTIMATION_MODE=off` 拒绝出数、历史数据预测全链路。

## 真实视频端到端

用一段真实田间视频跑完整条链路，并核对估重是否落在文献范围内：

```bash
python -m tools.field_video_e2e --video <视频路径> --out doc/field_e2e_result.json --temp 18
```

## 已知限制

- 只加载一个模型实例；`apiConfigId` 目前只覆盖 `conf` / `iou` / `imgsz` / `maxDet`，不支持按配置切换权重文件（`modelVersion` 始终回传实际加载版本）。
- 经验估重与产量预测的系数来自公开文献，**没有在本项目场景标定**，只能当趋势参考；标定分别需要现场实测果重（`tools/calibrate_weight.py`）与田间跟踪数据（`models/phenology.json`）。
- 自标定像素尺度假设"图中成熟果短边中位数 = 文献均值果宽 28.6 mm"。手持相机移动时同帧内远近果实混在一起，尺度会失真——超过 33.0 g 的果实会被拒估，而不是给出离谱数字。
- 视频跟踪去重只在单段视频内有效；镜头绕回或跨视频会重复计数，`unique*` 不等于全棚唯一果实数。
- 跟踪对抽帧率敏感，建议视频请求使用 `sampleFps ≥ 5`。
- 适用于单进程部署；多进程下内存状态与结果不共享。
