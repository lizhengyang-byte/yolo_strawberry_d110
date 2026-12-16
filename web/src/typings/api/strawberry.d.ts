/**
 * Namespace Api
 *
 * Types of the strawberry algo service, mirroring `webtask/app/schemas.py`.
 * The service responds with a unified envelope `{ code, msg, data }`, where
 * `code === 200` means success.
 */
declare namespace Api {
  namespace Strawberry {
    /** target code mapped from the YOLO class name */
    type TargetCode = 'PD' | 'RP' | 'UR' | 'UNKNOWN';

    type ResultStatus = 'SUCCESS' | 'FAILED';

    type HarvestStatus = '可采收' | '暂不可采收' | '无果实';

    interface BBox {
      x: number;
      y: number;
      width: number;
      height: number;
    }

    /** ripeness stage label from the colour model; '不涉及' for peduncles */
    type RipenessStage = '成熟' | '近熟' | '转色' | '未熟' | '不涉及';

    interface Target {
      targetCode: TargetCode;
      confidence: number;
      bbox: BBox;
      className?: string | null;
      targetName?: string | null;
      /** stage label; continuous score lives in ripenessScore */
      ripeness?: RipenessStage | null;
      /** continuous ripeness 0-1, i.e. calibrated P(ripe) */
      ripenessScore?: number | null;
      redRatio?: number | null;
      greenRatio?: number | null;
      whiteRatio?: number | null;
      pixelArea?: number | null;
      /**
       * Whether weight estimation is calibrated. When false every weight
       * field below is absent — the service never falls back to a default.
       */
      weightAvailable?: boolean | null;
      estimatedWeightG?: number | null;
      weightLowerG?: number | null;
      weightUpperG?: number | null;
      areaCm2?: number | null;
      weightConfidence?: number | null;
      trackId?: number | null;
    }

    interface ImageResult {
      taskId: string;
      imageId?: number | null;
      imageName?: string | null;
      modelVersion: string;
      resultStatus: ResultStatus;
      costMs: number;
      imageWidth?: number | null;
      imageHeight?: number | null;
      harvestStatus?: HarvestStatus | null;
      targetCount: number;
      fruitCount?: number | null;
      ripeCount?: number | null;
      unripeCount?: number | null;
      stemCount?: number | null;
      estimatedYieldG?: number | null;
      weightAvailable?: boolean | null;
      weightUnavailableReason?: string | null;
      errorCode?: string | null;
      errorMsg?: string | null;
      targets: Target[];
      finishedAt?: string | null;
    }

    interface SingleRequest {
      traceId: string;
      imageId: number;
      taskId: string;
      apiConfigId: number;
      filePath: string;
      imageName?: string;
      batchName?: string;
      modelVersion?: string;
    }

    interface BatchTask {
      taskId: string;
      filePath: string;
      imageId: number;
      imageName?: string;
    }

    interface BatchRequest {
      traceId: string;
      batchId: number;
      batchName: string;
      apiConfigId: number;
      tasks: BatchTask[];
      modelVersion?: string;
      concurrency?: number;
    }

    interface VideoInfo {
      width: number;
      height: number;
      fps?: number | null;
      durationMs?: number | null;
      totalFrames?: number | null;
      processedFrames: number;
      sampleFps: number;
    }

    interface VideoFrameResult {
      frameIndex: number;
      timestampMs?: number | null;
      targetCount: number;
      ripeCount: number;
      unripeCount: number;
      stemCount: number;
      targets?: Target[] | null;
    }

    interface VideoTrackingSummary {
      enabled: boolean;
      tracker: string;
      totalTracks: number;
      uniqueFruits: number;
      uniqueRipe: number;
      uniqueUnripe: number;
      uniqueStems: number;
      untrackedDetections: number;
    }

    interface FruitProjection {
      trackId?: number | null;
      ripeness: number;
      progress: number;
      remainingGdd: number;
      daysToRipe?: number | null;
      readyWithinHorizon: boolean;
    }

    /**
     * Short-term yield forecast from the phenology/GDD model.
     * When `calibrated` is false, every day/yield field is empty and `reason`
     * says what is missing; the service never invents numbers.
     */
    interface YieldForecast {
      calibrated: boolean;
      reason?: string;
      horizonDays: number;
      meanTempC?: number | null;
      dailyGdd?: number | null;
      extrapolated: boolean;
      trackedFruits: number;
      ripeNow: number;
      readyWithinHorizon: number;
      projectedYieldG?: number | null;
      fruits: FruitProjection[];
    }

    interface VideoSummary {
      processedFrames: number;
      totalDetections: number;
      ripeDetections: number;
      unripeDetections: number;
      stemDetections: number;
      maxFruitsInFrame: number;
      avgFruitsPerFrame: number;
      fruitFrames: number;
      harvestFrames: number;
      harvestRatio: number;
      tracking?: VideoTrackingSummary | null;
      yieldForecast?: YieldForecast | null;
    }

    interface VideoResult {
      taskId: string;
      traceId?: string | null;
      modelVersion: string;
      resultStatus: ResultStatus;
      costMs: number;
      video?: VideoInfo | null;
      summary?: VideoSummary | null;
      frames?: VideoFrameResult[] | null;
      errorCode?: string | null;
      errorMsg?: string | null;
      finishedAt?: string | null;
    }

    interface SingleResponseData {
      traceId: string;
      results: ImageResult[];
    }

    interface VideoResponseData {
      traceId: string;
      results: VideoResult[];
    }

    interface WeightCalibrationInfo {
      available: boolean;
      reason: string;
      model?: Record<string, unknown> | null;
      camera: {
        focal_px: number | null;
        distance_m: number | null;
        valid: boolean;
      };
    }

    interface YieldForecastInfo {
      available: boolean;
      reason: string;
      calibration?: Record<string, unknown> | null;
      literature?: {
        t_base_c: number;
        gdd_total_range: number[];
        sources: string[];
      };
    }

    interface Health {
      status: string;
      modelVersion: string;
      device: string | null;
      weight?: WeightCalibrationInfo | null;
      yieldForecast?: YieldForecastInfo | null;
      mlForecast?: MLForecastInfo | null;
    }

    interface CallbackRecord {
      at: string;
      status: string;
      payload: {
        traceId?: string;
        batchId?: number;
        results: ImageResult[];
      };
    }

    // ------------------------------------------------------------------
    // Historical-data regression forecast (webtask/app/forecast.py)
    // ------------------------------------------------------------------

    interface ForecastDataset {
      datasetId: string;
      name: string;
      dateColumn: string;
      targetColumn: string;
      featureColumns: string[];
      seriesColumn?: string | null;
      frequency?: string | null;
      rowCount: number;
      importedAt: string;
      rows?: Record<string, unknown>[];
    }

    interface ForecastModelType {
      model: string;
      label: string;
      defaultParams: Record<string, unknown>;
    }

    interface ForecastMetrics {
      r2: number;
      rmse: number;
      mae: number;
      mape?: number | null;
      nTest: number;
      smallTestSet: boolean;
    }

    interface ForecastModel {
      modelId: string;
      datasetId: string;
      model: string;
      modelLabel: string;
      lags: number;
      featureNames: string[];
      dateColumn: string;
      targetColumn: string;
      featureColumns: string[];
      frequency?: string | null;
      metrics: ForecastMetrics;
      residualStd: number;
      nTrain: number;
      nTest: number;
      lastDate: string;
      trainedAt: string;
    }

    interface ForecastPrediction {
      modelId: string;
      model: string;
      mode: 'scenario' | 'horizon';
      frequency?: string | null;
      residualStd: number;
      extrapolated: boolean;
      assumedFeatures: Record<string, boolean>[];
      predictions: ForecastPredictionRow[];
    }

    interface ForecastPredictionRow {
      date: string;
      value: number;
      lower: number;
      upper: number;
      [feature: string]: unknown;
    }

    interface ForecastImportRequest {
      name?: string;
      dateColumn: string;
      targetColumn: string;
      featureColumns?: string[];
      seriesColumn?: string | null;
      rows: Record<string, unknown>[];
    }

    interface ForecastImportCsvRequest {
      name?: string;
      dateColumn: string;
      targetColumn: string;
      featureColumns?: string[];
      seriesColumn?: string | null;
      content: string;
    }

    interface ForecastTrainRequest {
      datasetId: string;
      model: string;
      lags?: number;
      testRatio?: number;
      params?: Record<string, unknown>;
    }

    interface ForecastPredictRequest {
      modelId: string;
      mode?: 'scenario' | 'horizon';
      futureRows?: Record<string, unknown>[];
      horizon?: number;
      futureFeatures?: Record<string, unknown>;
    }

    interface MLForecastInfo {
      available: boolean;
      modelTypes: ForecastModelType[];
      datasetCount: number;
      modelCount: number;
      root: string;
    }
  }
}
