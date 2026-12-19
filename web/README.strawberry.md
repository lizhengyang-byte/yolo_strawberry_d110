# 草莓巡检前端（Soybean Admin）

基于 [Soybean Admin](https://github.com/soybeanjs/soybean-admin)（Vue 3 + Vite + TypeScript + Naive UI + UnoCSS + Pinia）改造的草莓果实识别与产量预测前端，对接 `webtask/` 下的 FastAPI 算法服务。

## 页面

| 路由        | 页面                                                                          | 对接接口                                                 |
| ----------- | ----------------------------------------------------------------------------- | -------------------------------------------------------- |
| `/home`     | 今日可采收、成熟度构成、未来 N 天预计可采（聚合看板）                         | `GET /api/v1/dashboard`                                  |
| `/detect`   | 单片识别：选图 → 检测框可视化、成熟度分布、三档构成、估重、采收状态、目标明细 | `POST /api/v1/eval/single`                               |
| `/batch`    | 批量识别：提交批次 → 进度 → 成功/失败明细                                     | `POST /api/v1/eval/batch`、`GET /debug/results/{taskId}` |
| `/video`    | 视频识别：抽帧 → 逐帧计数曲线、跟踪去重汇总、可采收比例、逐果预测             | `POST /api/v1/eval/video`                                |
| `/forecast` | 历史数据回归预测（数据集 → 训练 → 预测）                                      | `POST /api/v1/forecast/*`；算法服务不可达时回退演示数据  |
| `/settings` | 模型与服务状态、推理参数、API Key、回调记录                                   | `GET /healthz`、`GET /debug/callbacks`                   |

`/home` 不再有模拟数据：页面上的每个数字都来自 `GET /api/v1/dashboard`，
该接口把进程内已完成的单片/批量/视频结果聚合起来（服务重启即清空）。
没有结果时页面显示空态，不显示任何编造的数字。

## 运行

需要 Node ≥ 20.19 与 pnpm ≥ 10.5。

```bash
cd web
pnpm install
pnpm dev               # 开发：http://localhost:9527
pnpm build && pnpm preview   # 构建并启动产物：http://localhost:9725
pnpm typecheck
```

先启动算法服务（项目根目录）：

```bash
python -m uvicorn webtask.app.main:app --host 0.0.0.0 --port 8000
```

**前端只通过同源路径 `/proxy-default/*` 访问算法服务**，浏览器不需要直连 8000 端口，
后端也不需要配 CORS：

| 场景                                     | 谁负责转发 `/proxy-default/*`              | 转发目标                                                               |
| ---------------------------------------- | ------------------------------------------ | ---------------------------------------------------------------------- |
| `pnpm dev`                               | Vite 开发服务器                            | `.env.test` 的 `VITE_SERVICE_BASE_URL`（默认 `http://127.0.0.1:8000`） |
| `pnpm preview`                           | Vite 预览服务器（`vite.config.ts` 里配置） | 同上                                                                   |
| Docker（`docker compose up -d --build`） | nginx（`web/nginx.conf`）                  | `http://webtask:8000`                                                  |

生产构建（`.env.prod`）里的 `VITE_SERVICE_BASE_URL=/proxy-default` 是同源相对路径：
换一台机器部署也不需要改前端。算法服务地址改在 `.env.test`（本机预览）或
`docker-compose.yml`（容器）里。

## 演示模式

算法服务不可达时，检测/批量/视频/预测页面会自动回退到**演示数据**并给出提示，顶部状态标签显示“演示模式”。服务恢复后再次操作即为真实推理。`/home` 不回退：没有真实结果就显示空态。

演示数据里**不出现任何估重与产量数字**（`weightAvailable=false`、预测字段为空并注明“演示数据”），避免被当成实测或估算结果。

## 经验估算的展示约定

估重与产量预测在没有标定文件时按文献系数出数（`ESTIMATION_MODE=auto|empirical`）。
接口的每个相关数字都带 `calibrated: false` 与中文说明；前端对应位置一律显示
“经验估算·未标定”标签（`EMPIRICAL_LABEL`）和接口回传的说明文字。标定文件存在
（`WEIGHT_MODEL_PATH` / `PHENOLOGY_PATH`）时标签自动换成“已标定”。

## 配置

`.env` / `.env.test` / `.env.prod`：

| 变量                        | 说明                                                                                                                                  |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| `VITE_SERVICE_BASE_URL`     | 算法服务地址。`.env.test`（开发与本机预览）填绝对地址；`.env.prod` 固定为 `/proxy-default`（同源相对路径，由 nginx 或预览服务器转发） |
| `VITE_SERVICE_SUCCESS_CODE` | 统一响应包络的成功码，本项目为 `200`                                                                                                  |
| `VITE_ROUTE_HOME`           | 登录后/根路径的默认落地页，本项目为总览页 `home`                                                                                      |

算法服务设置了 `API_KEY` 时，在「系统设置 → 访问鉴权」填入，仅存于浏览器本地。

## 与模板的差异

- 去掉登录鉴权：路由守卫不再要求 token，所有页面可直接访问；顶部用户头像替换为服务状态标签。
- 请求层适配 `{code, msg, data}` 包络（成功码 `200`），并兼容 `/healthz` 的裸对象响应；健康检查为静默请求，不弹错误提示。
- 新增 `src/typings/api/strawberry.d.ts`、`src/service/api/strawberry.ts`、`src/constants/strawberry.ts`、`src/utils/mock.ts`、`src/store/modules/service/`。
- 新增路由 `detect` / `batch` / `video` / `forecast` / `settings`；`src/router/elegant/*` 与 `src/typings/elegant-router.d.ts` 为 elegant-router 生成文件，新增 `src/views/*` 页面后会自动更新。
- 主题：草莓红 `#e5384f`、深色侧边栏、隐藏页脚。

## 已知问题

`pnpm typecheck` 在模板自带的 `src/layouts/modules/theme-drawer/modules/appearance/modules/theme-color.vue` 报 6 处错误（`vue-tsc` 与 Pinia setup store 的类型问题），属于上游模板问题，与本次改造无关，运行与构建均不受影响。
