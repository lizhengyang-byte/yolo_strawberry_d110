# Strawberry AI 智慧草莓工厂驾驶舱

React + Vite + Tailwind CSS 的草莓温室监控驾驶舱前端。**视频智能识别已接入真实 YOLOv8 + FastAPI 算法服务**；产量预测、热力图、人工复核仍为演示数据。

## 运行环境
- Node.js 20.19+ 或 22.12+（项目通过 `.nvmrc` 固定 22.12.0）
- npm
- 可选：草莓果实识别算法服务（FastAPI），用于视频识别与模型状态探测

## 启动前端
```bash
npm install
npm run dev
```
终端会显示本地地址，通常是 `http://localhost:5173/`。

## 启动算法服务（可选，视频识别需要）
算法服务位于独立仓库（`yolo_strawberry_d110-main`），需要 Python 3.12 + torch/CUDA + ultralytics + opencv + python-multipart：

```bash
pip install -r webtask/requirements.txt
python -m uvicorn webtask.app.main:app --host 127.0.0.1 --port 8000
```
启动后可访问 `http://127.0.0.1:8000/docs` 查看 Swagger，`GET /healthz` 返回模型加载状态。

## 前端与后端的连接方式
后端**没有 CORS 中间件**，因此前端不直连 8000 端口，而是通过 Vite 代理转发（见 [vite.config.js](./vite.config.js)）：

| 前端请求路径 | 转发目标 |
| --- | --- |
| `/api/*` | `http://127.0.0.1:8000/api/*` |
| `/healthz` | `http://127.0.0.1:8000/healthz` |
| `/debug/*` | `http://127.0.0.1:8000/debug/*` |

代理目标可用环境变量 `STRAWBERRY_API_URL` 覆盖（默认 `http://127.0.0.1:8000`），例如服务跑在另一台机器时：

```powershell
$env:STRAWBERRY_API_URL = "http://192.168.1.20:8000"; npm run dev
```

前端侧还有两个可选变量（见 `.env.example`）：
- `VITE_API_BASE_URL`：接口前缀。留空即走 Vite 代理；若已由同源反向代理挂载接口，可设为该前缀。
- `VITE_API_CONFIG_ID`：请求中的 `apiConfigId`，默认 `1`。

## 已接入的真实接口
客户端封装见 [src/api/strawberryApi.js](./src/api/strawberryApi.js)。

| 方法 | 路径 | 用途 | 前端使用位置 |
| --- | --- | --- | --- |
| GET | `/healthz` | 模型加载状态、`modelVersion`、`device` | 全站状态徽标（顶栏 / 侧栏 / 总览 / 识别页） |
| POST | `/api/v1/eval/video` | 上传视频同步推理，返回 `summary` 与逐帧 `targets` | 视频智能识别页 |
| POST | `/api/v1/eval/single` | 单图识别（`filePath` 为服务端本地路径） | 已封装，页面暂未使用 |
| POST | `/api/v1/eval/batch` | 批量异步受理，结果经回调 / debug 接口回传 | 已封装，页面暂未使用 |
| GET | `/debug/results/{taskId}` | 查询单任务结果 | 已封装 |
| GET | `/debug/batches/{batchId}` | 查询批次结果 | 已封装 |
| GET | `/debug/callbacks?limit=` | 查询回调记录 | 已封装 |

### 视频识别页行为
1. 选择本地视频后立即调用 `POST /api/v1/eval/video`（`sampleFps=5`、`maxFrames=150`、`includeTargets=true`、`tracking=true`）。
2. 结果按 `summary` 填充统计：果实总数取跨帧去重的 `tracking.uniqueFruits`，成熟果 / 未成熟果 / 果梗分别取 `uniqueRipe` / `uniqueUnripe` / `uniqueStems`。
3. 检测框按后端像素坐标 `bbox` 等比映射到视频实际画面区域（处理 `object-fit: contain` 的留白），并随播放时间选择最近的采样帧；颜色：成熟果红、未成熟果绿、果梗黄。
4. 同步推理耗时较长（150 帧可能数十秒至数分钟），页面显示已用时并保持请求；失败或服务未启动时显示明确提示与重试按钮，且不再展示伪造检测框。

限制：接口只接受 `mp4 / avi / mov / mkv / webm / m4v`，默认上限 200MB；后端未设置 `API_KEY` 时无需鉴权。

## 打包检查
```bash
npm run build
npm run preview
```
`preview` 同样带代理配置，可直接验证打包产物。

## 页面清单
- 总览驾驶舱：指标卡、成熟度占比、14 天演示预测曲线、棚区状态、**算法服务实时状态**
- 视频智能识别：真实视频上传、YOLO 检测框、成熟度统计、模型参数、**服务连接状态**
- 产量预测：7—14 天演示产量曲线与预测表
- 棚区空间热力：棚栋 / 种植层演示分布
- 人工复核：演示待复核样本列表与筛选
