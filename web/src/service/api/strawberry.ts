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

/**
 * Home dashboard: today's harvestable weight, ripeness composition and the
 * short-term forecast, aggregated from the results stored in the service.
 *
 * There is no demo fallback: when the service has no results the payload says
 * so, and the page shows an empty state instead of made-up numbers.
 */
export function fetchDashboard() {
  return request<Api.Strawberry.Dashboard>({ url: '/api/v1/dashboard' });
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

// ---------------------------------------------------------------------------
// Historical-data regression forecast (webtask/app/forecast.py)
// ---------------------------------------------------------------------------

/** Import a historical dataset from JSON rows (custom fields) */
export function fetchForecastImport(data: Api.Strawberry.ForecastImportRequest) {
  return request<Api.Strawberry.ForecastDataset>({
    url: '/api/v1/forecast/datasets',
    method: 'post',
    data
  });
}

/** Import a historical dataset from CSV text */
export function fetchForecastImportCsv(data: Api.Strawberry.ForecastImportCsvRequest) {
  return request<Api.Strawberry.ForecastDataset>({
    url: '/api/v1/forecast/datasets/csv',
    method: 'post',
    data
  });
}

/** List datasets (without rows) */
export function fetchForecastDatasets() {
  return request<{ datasets: Api.Strawberry.ForecastDataset[] }>({
    url: '/api/v1/forecast/datasets'
  });
}

/** Get a single dataset (with rows) */
export function fetchForecastDataset(datasetId: string) {
  return request<Api.Strawberry.ForecastDataset>({
    url: `/api/v1/forecast/datasets/${datasetId}`
  });
}

/** Train a regression model on a dataset */
export function fetchForecastTrain(data: Api.Strawberry.ForecastTrainRequest) {
  return request<Api.Strawberry.ForecastModel>({
    url: '/api/v1/forecast/train',
    method: 'post',
    data
  });
}

/** List available regression models + default hyperparameters */
export function fetchForecastModelTypes() {
  return request<{ models: Api.Strawberry.ForecastModelType[] }>({
    url: '/api/v1/forecast/model-types'
  });
}

/** List trained models */
export function fetchForecastModels() {
  return request<{ models: Api.Strawberry.ForecastModel[] }>({
    url: '/api/v1/forecast/models'
  });
}

/** Get a single trained model */
export function fetchForecastModel(modelId: string) {
  return request<Api.Strawberry.ForecastModel>({
    url: `/api/v1/forecast/models/${modelId}`
  });
}

/** Predict with a trained model */
export function fetchForecastPredict(data: Api.Strawberry.ForecastPredictRequest) {
  return request<Api.Strawberry.ForecastPrediction>({
    url: '/api/v1/forecast/predict',
    method: 'post',
    data
  });
}
