import { request } from '../request';

/**
 * Single image detection (synchronous)
 *
 * `filePath` must be a path readable by the algo service process.
 */
export function fetchDetectSingle(data: Api.Strawberry.SingleRequest) {
  return request<Api.Strawberry.SingleResponseData>({
    url: '/api/v1/eval/single',
    method: 'post',
    data
  });
}

/**
 * Batch detection (asynchronous)
 *
 * A `code` of 200 only means accepted; each image reports back via callback.
 */
export function fetchDetectBatch(data: Api.Strawberry.BatchRequest) {
  return request<null>({
    url: '/api/v1/eval/batch',
    method: 'post',
    data
  });
}

/**
 * Video detection (synchronous, multipart upload)
 */
export function fetchDetectVideo(data: FormData) {
  return request<Api.Strawberry.VideoResponseData>({
    url: '/api/v1/eval/video',
    method: 'post',
    data
  });
}

/** Health check; silent because the UI shows the status itself */
export function fetchHealth() {
  return request<Api.Strawberry.Health>({ url: '/healthz', silentError: true });
}

/** Debug: a single image result stored in memory */
export function fetchDebugResult(taskId: string) {
  return request<Api.Strawberry.ImageResult>({ url: `/debug/results/${taskId}` });
}

/** Debug: batch status */
export function fetchDebugBatch(batchId: number) {
  return request<{ batchId: number; status: string }>({ url: `/debug/batches/${batchId}` });
}

/** Debug: recent callbacks */
export function fetchDebugCallbacks(limit = 50) {
  return request<{ items: Api.Strawberry.CallbackRecord[] }>({
    url: '/debug/callbacks',
    params: { limit }
  });
}
