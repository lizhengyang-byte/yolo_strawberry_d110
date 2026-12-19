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

### 经验估算怎么算

**估重**（`webtask/app/empirical.py: empirical_weight`）

1. 果形按三轴椭球：长 L = 外接框长边、宽 W = 短边、厚 T = 0.902·W，
   体积 V = (π/6)·L·W·T，果重 = 0.93 g/cm³ × V。
2. 像素尺度（mm/px）二选一：
   - 相机内参与工作距离都给出（`CAMERA_FOCAL_PX` / `CAMERA_DISTANCE_M`）→ 尺度已知；
   - 否则自标定：取本图/本帧**成熟果**外接框短边的中位数（长宽比 > 1.6 的遮挡果
     不参与），假设它等于文献均值果宽 28.6 mm。没有成熟果就不出数。
3. 估重 > 33.0 g（文献实测上限）→ 拒估，不给数字。

**产量预测**（`webtask/app/yield_forecast.py: YieldPredictor._predict_empirical`）

1. 发育进度 `d = clip(0.786 + 0.4756·(ripenessScore − 0.5), 0, 1)`；
2. 剩余积温 = 547 度·日 × (1 − d)，547 是文献区间 536–558 的中值；
3. 剩余天数 = 剩余积温 / (平均气温 − 3°C)；`ripenessScore ≥ 0.95` 视为已成熟（0 天）；
4. 视频里按 `trackId` 去重：成熟度取该果观测到的最高值，果重取各帧估重的中位数。

### 假设带（不是置信区间）

经验估算返回的上下界是**假设带**：由下面几组假设系数直接算出，没有误差统计，
**不对应任何置信水平**，不能当作"95% 区间"引用。

| 数字 | 假设带 | 来源 |
| --- | --- | --- |
| 单果估重（相机尺度） | `[0.7×, 1.4×]` | 本项目假设值，无文献或标定数据支撑 |
| 单果估重（自标定尺度，成熟果 ≥ 3 个） | `[0.5×, 2.0×]` | 本项目假设值，无文献或标定数据支撑 |
| 单果估重（自标定尺度，成熟果 1–2 个，`*_few`） | `[0.34×, 2.7×]` | 文献实测果重范围 4.2–33.0 g（均值 12.3 g） |
| 单果估重（`occluded=true`） | 上界至少 `2.7×` | 本项目假设值：只看到果实一条，真值必然更大 |
| 预计天数 | 发育进度 ±0.05 换算 | 本项目假设值（Jia 2016 相邻两期相差 3 天，取其一半） |
| 预计总重 | 各果假设带之和 | 随单果假设带；未估出重量的可采果点估计与下界按 0 计，上界按 33.0 g 补足，并标 `yieldIsPartial=true` |

标定模式下（`models/weight_model.json`）区间才是统计意义上的 95% 预测区间，
并随外推程度放宽。

### 没有文献出处的系数（项目假设）

下列取值**不是文献系数**，是本项目为让链路能出数而取的假设，引用时必须说明：

- 假设带 `[0.5×, 2.0×]`、`[0.7×, 1.4×]`、遮挡果上界 `2.7×`、发育进度带宽 ±0.05；
- 颜色分数 ↔ 发育分期的对应（0.23→0.63、0.50→0.786、0.95→1.0）及其线性形式。
  Jia 2016 只给出开花后天数分期，没有"颜色分数 ↔ 分期"的关系；
  `ripenessScore < 0.50` 属于外推（颜色分不出青果与白果）；
- 自标定尺度的参考果下限 `MIN_REFERENCE_FRUITS = 3`；
- 遮挡判定 `MAX_FRUIT_ASPECT_RATIO = 1.6`（取自本数据集 813 张图 GT 框长宽比
  p95 = 1.63）；
- 拒估只卡上限 33.0 g、不卡下限 4.2 g（卡下限会误伤约 41% 的未成熟果）；
- 经验模式下"气温超出 5–30°C 记为外推"的边界；
- 果形按三轴椭球、视频按 `trackId` 取果重中位数。

### 适用范围

经验估算只在下列条件同时成立时可用，条件不成立时宁缺勿滥：

- 品种、栽培方式与文献样本接近（密度 0.93 g/cm³、均值果宽 28.6 mm 来自文献样本，
  换品种后均值会变）；
- 果实基本正对相机、没有被严重遮挡（遮挡果带 `occluded=true`，上界放宽）；
- 图/帧里有成熟果可供自标定，且同一图/帧内果实远近相近（手持相机推近拉远时
  尺度失真，表现为大量拒估）；
- 产量预测只在**视频跟踪模式**（`tracking=true`）且请求带 `meanTempC` 时出数；
  跨度 ≤ 14 天；气温 ≤ 3°C 或缺失时不给天数，也不给总重。

不适用：没有相机标定且图中没有成熟果（不出数）；跨视频、镜头绕回时的全局去重
（`unique*` 只在单段视频内有效）；把经验数字当实测值或统计区间使用。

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

脚本直接驱动 FastAPI 应用（`TestClient`），不需要先起服务；视频按原文件上传，不改动。

本次提交实测（2026-12-19，GPU，权重 `yolov8s-v2.0.0`，完整结果见
[`doc/field_e2e_result.json`](../doc/field_e2e_result.json)）：

| 项 | 实测 |
| --- | --- |
| 视频 | `field-test-4k.mp4`，1920×1080，25 fps，48 s，22.0 MB |
| 请求 | `sampleFps=5`、`maxFrames=120`、`tracking=true`、`meanTempC=18` |
| 处理 | 120 帧，wall 5.38 s，接口内 `costMs=5275`，吞吐 22.31 帧/秒 |
| 检测（逐帧累计） | 总 633；成熟 555 / 未成熟 69 / 果梗 9；`harvestRatio=0.95` |
| 跟踪去重 | `totalTracks=64`，去重果实 62（成熟 60 / 未成熟 2） |
| 赛题三档 | 逐帧 青果 2 / 转色果 136 / 成熟果 486；去重 0 / 14 / 48 |
| 逐次检测估重 | n=596，min 2.28 g，中位 10.59 g，均值 10.84 g，max 32.85 g |
| 按果去重估重 | n=61，min 2.76 g，中位 10.28 g，均值 12.2 g，max 29.21 g |
| 拒估 | 28 / 624 次果实检测（超出文献实测上限 33.0 g） |
| 产量预测（经验估算） | `calibrated=false`，跟踪 62 果，已成熟 48，14 天内可采 62；`projectedYieldG=744.3`，假设带 [363.7, 1545.9]，`yieldIsPartial=true`（1 果未估出重量） |

说明：

- 视频是手持拍摄的田间视频，不是同一张图重复出来的合成视频；
- 视频文件不在仓库里（体积大且来自竞赛目录），上表数字可用任意一段棚内视频复跑；
- 所有估重与产量数字都是**经验估算·未标定**，假设带不是置信区间（见上文）；
- 逐次检测估重里 79 次低于文献下限 4.2 g（多为未成熟果或被遮挡的局部视图），
  拒估只卡上限，合计偏保守。

## 推理速度基准

GPU 与 CPU 各跑一遍服务实际使用的推理路径，输出 FPS 与单帧耗时：

```bash
python -m tools.benchmark_inference --out doc/benchmark_result.json
```

两条路径都在 test 划分（`dataset/splits/test.txt`，98 张）上计时，预热 3 张不计入：

- `single`：单片接口路径——读图解码 + 检测 + 成熟度 + 估重；
- `track`：视频抽帧路径——ByteTrack + 成熟度 + 逐帧估重。帧先解码好（不含视频
  解码），每张图前重置跟踪器（不含跨帧关联）；整段视频的吞吐见上一节。

本次提交实测（2026-12-19，机器空闲，完整结果见
[`doc/benchmark_result.json`](../doc/benchmark_result.json)）：

| 设备 | 路径 | FPS | 均值 ms | 中位 ms | p95 ms | 最大 ms |
| --- | --- | --- | --- | --- | --- | --- |
| NVIDIA T1200 Laptop GPU | single | 28.55 | 35.03 | 21.40 | 79.75 | 84.07 |
| NVIDIA T1200 Laptop GPU | track | 48.36 | 20.68 | 17.33 | 31.48 | 152.12 |
| CPU | single | 9.98 | 100.22 | 81.22 | 161.99 | 173.86 |
| CPU | track | 12.09 | 82.70 | 80.62 | 105.06 | 285.88 |

环境：Windows 11 10.0.26300、Python 3.12.10、torch 2.6.0+cu124、ultralytics 8.4.202。
数字随机器负载波动，引用时以 `doc/benchmark_result.json` 里的那次运行为准。

## 赛题三档纯度

三档（青果 / 转色果 / 成熟果）由 `ripeness.py` 的连续颜色分数切出，不改动 YOLO 类别：

```bash
python -m tools.evaluate_grades --split train val test --report doc/grades_result.json
```

在**标注框**上算颜色分数（不经过检测器），纯度 = 该档内占多数的标注类别所占比例
（完整结果见 [`doc/grades_result.json`](../doc/grades_result.json)）：

| 划分 | 图片 | 标注框 | AUC | 准确率@0.5 | 青果 | 转色果 | 成熟果 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| train | 609 | 2073 | 0.956 | 0.906 | n=429 / 0.951 | n=784 / 0.786 | n=860 / 0.981 |
| val | 106 | 335 | 0.979 | 0.934 | n=58 / 0.948 | n=122 / 0.795 | n=155 / 0.994 |
| test | 98 | 300 | 0.956 | 0.880 | n=57 / 0.912 | n=109 / 0.807 | n=134 / 1.000 |

转色果一档纯度偏低（test 0.807）：颜色分数在这个区间分不开"正在转色的未成熟果"
与"标注为 ripe 但着色不均的果"。切点（0.25 / 0.95）在 train+val 上选定，test 只做报告。

## 检测精度

```bash
python -m tools.evaluate_detector --weights run/v8s_strawberry/weights/best.pt --split test --confs 0.25
```

test 划分（98 张，IoU 0.5，conf 0.25，不启用成熟度门限），完整结果见
[`doc/detector_test_result.json`](../doc/detector_test_result.json)：

| 类别 | TP | FP | FN | P | R | F1 |
| --- | --- | --- | --- | --- | --- | --- |
| 全部 | 345 | 157 | 163 | 0.687 | 0.679 | 0.683 |
| peduncle | 95 | 73 | 113 | 0.565 | 0.457 | 0.505 |
| ripe | 206 | 50 | 21 | 0.805 | 0.907 | 0.853 |
| unripe | 44 | 34 | 29 | 0.564 | 0.603 | 0.583 |

## 已知限制

- 只加载一个模型实例；`apiConfigId` 目前只覆盖 `conf` / `iou` / `imgsz` / `maxDet`，不支持按配置切换权重文件（`modelVersion` 始终回传实际加载版本）。
- 经验估重与产量预测的系数来自公开文献，**没有在本项目场景标定**，只能当趋势参考；标定分别需要现场实测果重（`tools/calibrate_weight.py`）与田间跟踪数据（`models/phenology.json`）。
- 自标定像素尺度假设"图中成熟果短边中位数 = 文献均值果宽 28.6 mm"。手持相机移动时同帧内远近果实混在一起，尺度会失真——超过 33.0 g 的果实会被拒估，而不是给出离谱数字。
- 视频跟踪去重只在单段视频内有效；镜头绕回或跨视频会重复计数，`unique*` 不等于全棚唯一果实数。
- 跟踪对抽帧率敏感，建议视频请求使用 `sampleFps ≥ 5`。
- 适用于单进程部署；多进程下内存状态与结果不共享。
- 没有接入 RTSP：视频以文件上传（`POST /api/v1/eval/video`），不支持实时流。
- 果重标定模型（`models/weight_model.json`）与物候标定（`models/phenology.json`）
  都没有随仓库提供：标定需要现场实测果重与田间跟踪数据，属于要补的数据。
- 赛题三档的转色果一档纯度偏低（test 0.807，见上文"赛题三档纯度"）。
- 运行环境的 numpy 2.5.5 高于 scipy 1.15.3 声明的上限（<2.5.0），启动时会打印一条
  `UserWarning`；当前所有脚本与测试都能跑通，但升级 scipy 前不要升级 numpy。
