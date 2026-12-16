# 草莓巡检前端（Soybean Admin）

基于 [Soybean Admin](https://github.com/soybeanjs/soybean-admin)（Vue 3 + Vite + TypeScript + Naive UI + UnoCSS + Pinia）改造的草莓果实识别与产量预测前端，对接 `webtask/` 下的 FastAPI 算法服务。

## 页面

| 路由 | 页面 | 对接接口 |
| --- | --- | --- |
| `/home` | 今日可采收、14 天预测、成熟度构成 | 模拟数据 |
| `/detect` | 单片识别：选图 → 检测框可视化、成熟度分布、采收状态、目标明细 | `POST /api/v1/eval/single` |
| `/batch` | 批量识别：提交批次 → 进度 → 成功/失败明细 | `POST /api/v1/eval/batch`、`GET /debug/results/{taskId}` |
| `/video` | 视频识别：抽帧 → 逐帧计数曲线、跟踪去重汇总、可采收比例 | `POST /api/v1/eval/video` |
| `/forecast` | 产量预测曲线、热力分布、复核标注队列 | 模拟数据（后端未实现） |
| `/settings` | 模型与服务状态、推理参数、API Key、回调记录 | `GET /healthz`、`GET /debug/callbacks` |

## 运行

需要 Node ≥ 20.19 与 pnpm ≥ 10.5。

```bash
cd web
pnpm install
pnpm dev        # http://localhost:9527
pnpm build      # 产物在 web/dist
pnpm typecheck
```

先启动算法服务（项目根目录）：

```bash
python -m uvicorn webtask.app.main:app --host 0.0.0.0 --port 8000
```

开发模式下 Vite 把 `/proxy-default/*` 代理到 `VITE_SERVICE_BASE_URL`（默认 `http://127.0.0.1:8000`），因此不需要后端配置 CORS。

## 演示模式

算法服务不可达时，检测/批量/视频页面会自动回退到**演示数据**并给出提示，顶部状态标签显示“演示模式”。服务恢复后再次操作即为真实推理。`/home` 与 `/forecast` 始终使用模拟数据（对应后端能力尚未实现）。

## 配置

`.env` / `.env.test` / `.env.prod`：

| 变量 | 说明 |
| --- | --- |
| `VITE_SERVICE_BASE_URL` | 算法服务地址 |
| `VITE_SERVICE_SUCCESS_CODE` | 统一响应包络的成功码，本项目为 `200` |
| `VITE_ROUTE_HOME` | 登录后/根路径的默认落地页，本项目为总览页 `home` |

算法服务设置了 `API_KEY` 时，在「系统设置 → 访问鉴权」填入，仅存于浏览器本地。

## 与模板的差异

- 去掉登录鉴权：路由守卫不再要求 token，所有页面可直接访问；顶部用户头像替换为服务状态标签。
- 请求层适配 `{code, msg, data}` 包络（成功码 `200`），并兼容 `/healthz` 的裸对象响应；健康检查为静默请求，不弹错误提示。
- 新增 `src/typings/api/strawberry.d.ts`、`src/service/api/strawberry.ts`、`src/constants/strawberry.ts`、`src/utils/mock.ts`、`src/store/modules/service/`。
- 新增路由 `detect` / `batch` / `video` / `forecast` / `settings`；`src/router/elegant/*` 与 `src/typings/elegant-router.d.ts` 为 elegant-router 生成文件，新增 `src/views/*` 页面后会自动更新。
- 主题：草莓红 `#e5384f`、深色侧边栏、隐藏页脚。

## 已知问题

`pnpm typecheck` 在模板自带的 `src/layouts/modules/theme-drawer/modules/appearance/modules/theme-color.vue` 报 6 处错误（`vue-tsc` 与 Pinia setup store 的类型问题），属于上游模板问题，与本次改造无关，运行与构建均不受影响。
