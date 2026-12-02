/**
 * 草莓果实识别算法服务（FastAPI / YOLOv8）客户端。
 * 接口契约见后端 doc/openapi.json 与 webtask/接口说明.md。
 *
 * 默认使用相对路径（''），由 Vite 的 server.proxy 转发到 http://127.0.0.1:8000，
 * 以规避后端没有 CORS 中间件的问题。若部署时由同源反向代理挂载接口，可设置
 * VITE_API_BASE_URL 指向该前缀。
 */

const BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '')
const DEFAULT_API_CONFIG_ID = Number(import.meta.env.VITE_API_CONFIG_ID) || 1

export class ApiError extends Error {
  constructor(message, { code = 0, status = 0, unreachable = false, cause } = {}) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
    // 网络不可达 / 代理无法连上后端时置为 true，用于 UI 的离线提示。
    this.unreachable = unreachable
    if (cause) this.cause = cause
  }
}

async function readJson(response) {
  const text = await response.text()
  if (!text) return null
  try {
    return JSON.parse(text)
  } catch {
    return null
  }
}

function messageFromPayload(payload, status) {
  if (payload?.msg) return payload.msg
  if (typeof payload?.detail === 'string') return payload.detail
  if (Array.isArray(payload?.detail) && payload.detail[0]?.msg) return payload.detail[0].msg
  return `请求失败（HTTP ${status}）`
}

async function requestJson(path, { method = 'GET', json, body, signal } = {}) {
  const init = { method, signal, headers: { Accept: 'application/json' } }
  if (json !== undefined) {
    init.headers['Content-Type'] = 'application/json'
    init.body = JSON.stringify(json)
  } else if (body !== undefined) {
    // FormData 由浏览器自动追加 boundary，不能手动设置 Content-Type。
    init.body = body
  }

  let response
  try {
    response = await fetch(`${BASE_URL}${path}`, init)
  } catch (error) {
    if (error?.name === 'AbortError') throw error
    throw new ApiError('无法连接算法服务，请确认 FastAPI 服务已在 127.0.0.1:8000 启动', {
      unreachable: true,
      cause: error,
    })
  }

  const payload = await readJson(response)

  if (!response.ok) {
    // 后端未启动时 Vite 代理返回 500 + HTML 错误页，此时应提示“无法连接”而非“请求失败”。
    const unreachable = payload === null && response.status >= 500
    throw new ApiError(
      unreachable
        ? '无法连接算法服务，请确认 FastAPI 服务已在 127.0.0.1:8000 启动'
        : messageFromPayload(payload, response.status),
      {
        code: payload?.code ?? response.status,
        status: response.status,
        unreachable,
      },
    )
  }

  // 业务响应统一为 ApiResponse { code, msg, data }；/healthz 是裸对象，没有 code。
  if (payload && typeof payload.code === 'number' && payload.code !== 200) {
    throw new ApiError(messageFromPayload(payload, response.status), {
      code: payload.code,
      status: response.status,
    })
  }

  return payload
}

export function newTraceId(prefix = 'web') {
  const id =
    typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
      ? crypto.randomUUID()
      : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
  return `${prefix}-${id}`
}

export function newTaskId() {
  return newTraceId('web-task')
}

/** GET /healthz → { status: "ok" | "starting", modelVersion, device } */
export function getHealth(signal) {
  return requestJson('/healthz', { signal })
}

/**
 * POST /api/v1/eval/video（multipart/form-data，同步返回）
 * 返回 data.results[0]（VideoResult）。
 * 注意：resultStatus 可能为 FAILED（例如模型版本不匹配），需由调用方判断。
 */
export async function evalVideo(
  {
    file,
    traceId,
    taskId,
    apiConfigId = DEFAULT_API_CONFIG_ID,
    sampleFps = 5,
    maxFrames = 150,
    includeTargets = true,
    tracking = true,
    modelVersion,
  },
  signal,
) {
  const form = new FormData()
  form.append('file', file)
  form.append('traceId', traceId)
  form.append('taskId', taskId)
  form.append('apiConfigId', String(apiConfigId))
  form.append('sampleFps', String(sampleFps))
  form.append('maxFrames', String(maxFrames))
  form.append('includeTargets', String(includeTargets))
  form.append('tracking', String(tracking))
  if (modelVersion) form.append('modelVersion', modelVersion)

  const payload = await requestJson('/api/v1/eval/video', { method: 'POST', body: form, signal })
  return payload?.data?.results?.[0] ?? null
}

/**
 * POST /api/v1/eval/single
 * filePath 必须是算法服务所在机器上的本地路径，浏览器上传的图片无法直接使用。
 */
export async function evalSingle(request, signal) {
  const payload = await requestJson('/api/v1/eval/single', { method: 'POST', json: request, signal })
  return payload?.data?.results?.[0] ?? null
}

/**
 * POST /api/v1/eval/batch
 * 异步受理，结果通过回调 / debug 接口回传；tasks[].filePath 同样为服务端本地路径。
 */
export function evalBatch(request, signal) {
  return requestJson('/api/v1/eval/batch', { method: 'POST', json: request, signal })
}

/** GET /debug/results/{task_id} */
export async function getDebugResult(taskId, signal) {
  const payload = await requestJson(`/debug/results/${encodeURIComponent(taskId)}`, { signal })
  return payload?.data ?? null
}

/** GET /debug/batches/{batch_id} */
export async function getDebugBatch(batchId, signal) {
  const payload = await requestJson(`/debug/batches/${encodeURIComponent(batchId)}`, { signal })
  return payload?.data ?? null
}

/** GET /debug/callbacks?limit=1..500 */
export async function getDebugCallbacks(limit = 50, signal) {
  const payload = await requestJson(`/debug/callbacks?limit=${encodeURIComponent(limit)}`, { signal })
  return payload?.data?.items ?? []
}

export const apiConfig = { baseUrl: BASE_URL, apiConfigId: DEFAULT_API_CONFIG_ID }
