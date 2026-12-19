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

    /** competition three-tier grade cut from ripenessScore; absent for peduncles */
    type RipenessGrade = '青果' | '转色果' | '成熟果';

    interface Target {
      targetCode: TargetCode;
      confidence: number;
      bbox: BBox;
      className?: string | null;
      targetName?: string | null;
      /** four-tier stage label; continuous score lives in ripenessScore */
      ripeness?: RipenessStage | null;
      /** competition three-tier grade (青果 / 转色果 / 成熟果) */
      ripenessGrade?: RipenessGrade | null;
      /** continuous ripeness 0-1, i.e. calibrated P(ripe) */
      ripenessScore?: number | null;
      redRatio?: number | null;
      greenRatio?: number | null;
      whiteRatio?: number | null;
      pixelArea?: number | null;
      /**
       * Whether a weight was produced for this fruit. When false every weight
       * number below is absent; `weightEstimateNote` then explains why.
       */
      weightAvailable?: boolean | null;
      /** true only when the weight comes from a real calibration */
      weightCalibrated?: boolean | null;
      /**
       * Chinese note shown next to the number: the "经验估算·未标定" statement
       * for empirical estimates, or the refusal reason when no number is given.
       */
      weightEstimateNote?: string | null;
      estimatedWeightG?: number | null;
      weightLowerG?: number | null;
      weightUpperG?: number | null;
      areaCm2?: number | null;
      /** `camera` or `median_fruit_width[_few]` (self-calibrated pixel scale) */
      weightScaleSource?: string | null;
      /** box is too elongated: the fruit is most likely partly occluded */
      occluded?: boolean | null;
      /** calibration model R2; absent for empirical estimates */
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
      estimatedYieldLowerG?: number | null;
      estimatedYieldUpperG?: number | null;
      weightAvailable?: boolean | null;
      /** false means the weights are empirical estimates, not measurements */
      weightCalibrated?: boolean | null;
      weightUnavailableReason?: string | null;
      /** fruits whose weight was refused (above the literature maximum) */
      weightRefusedCount?: number | null;
      /** "经验估算·未标定" statement; must be shown next to weight numbers */
      weightEstimateNote?: string | null;
      /** competition three-tier counts, cut from ripenessScore */
      greenCount?: number | null;
      turningCount?: number | null;
      ripeGradeCount?: number | null;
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
      /** null when no temperature was given (GDD cannot be converted to days) */
      daysToRipe?: number | null;
      /** assumption band for daysToRipe (empirical mode only) */
      daysToRipeLower?: number | null;
      daysToRipeUpper?: number | null;
      readyWithinHorizon: boolean;
      /** per-fruit weight; null when it could not be estimated */
      weightG?: number | null;
      weightLowerG?: number | null;
      weightUpperG?: number | null;
    }

    /**
     * Short-term yield forecast from the phenology/GDD model.
     *
     * `calibrated` false means every number is an empirical estimate built on
     * published coefficients: `note` says so and must be shown next to the
     * numbers. `reason` explains why days or a total are missing.
     */
    interface YieldForecast {
      calibrated: boolean;
      note?: string | null;
      reason?: string;
      horizonDays: number;
      meanTempC?: number | null;
      dailyGdd?: number | null;
      extrapolated: boolean;
      trackedFruits: number;
      ripeNow: number;
      readyWithinHorizon: number;
      projectedYieldG?: number | null;
      projectedYieldLowerG?: number | null;
      projectedYieldUpperG?: number | null;
      /** harvestable fruits without a weight estimate */
      excludedFruits: number;
      /** true when the total covers only the weighed fruits */
      yieldIsPartial: boolean;
      fruits: FruitProjection[];
    }

    /** competition three-tier statistics for a clip */
    interface VideoGradeSummary {
      greenDetections: number;
      turningDetections: number;
      ripeDetections: number;
      uniqueGreen: number;
      uniqueTurning: number;
      uniqueRipe: number;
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
      grades?: VideoGradeSummary | null;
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
      /** can produce numbers (calibrated or empirical) */
      available: boolean;
      /** true only for a real calibration; false means empirical estimate */
      calibrated: boolean;
      estimationMode: EstimationMode;
      reason: string;
      note?: string | null;
      model?: Record<string, unknown> | null;
      camera: {
        focal_px: number | null;
        distance_m: number | null;
        valid: boolean;
      };
    }

    interface YieldForecastInfo {
      available: boolean;
      calibrated: boolean;
      estimationMode: EstimationMode;
      reason: string;
      note?: string | null;
      calibration?: Record<string, unknown> | null;
      literature?: {
        t_base_c: number;
        gdd_total_range: number[];
        progress_band?: number;
        sources: string[];
      };
    }

    interface EmpiricalSource {
      coefficient: string;
      source: string;
      url: string;
    }

    interface EmpiricalCoefficients {
      fruitDensityGCm3: number;
      thicknessWidthRatio: number;
      referenceFruitWidthMm: number;
      progressOffset: number;
      progressScale: number;
      progressBand: number;
      sources: EmpiricalSource[];
    }

    /** `auto` | `empirical` | `off`, from the service's ESTIMATION_MODE */
    type EstimationMode = 'auto' | 'empirical' | 'off';

    interface Health {
      status: string;
      modelVersion: string;
      device: string | null;
      estimationMode: EstimationMode;
      weight?: WeightCalibrationInfo | null;
      yieldForecast?: YieldForecastInfo | null;
      mlForecast?: MLForecastInfo | null;
      empiricalCoefficients?: EmpiricalCoefficients | null;
    }

    // ------------------------------------------------------------------
    // Dashboard (GET /api/v1/dashboard) — aggregates stored results only
    // ------------------------------------------------------------------

    interface GradeCounts {
      green: number;
      turning: number;
      ripe: number;
    }

    interface DashboardEstimation {
      mode: EstimationMode;
      weightCalibrated: boolean;
      weightNote?: string | null;
      yieldCalibrated: boolean;
      yieldNote?: string | null;
    }

    interface DashboardHarvestToday {
      imagesG?: number | null;
      imagesLowerG?: number | null;
      imagesUpperG?: number | null;
      imagesWithYield: number;
      imagesUnweighed: number;
      videosG?: number | null;
      videosLowerG?: number | null;
      videosUpperG?: number | null;
      videosRipeNow: number;
      videosUnweighedFruits: number;
      totalG?: number | null;
      lowerG?: number | null;
      upperG?: number | null;
    }

    interface DashboardDay {
      /** 0 is today, k is the k-th day from today */
      day: number;
      date: string;
      fruits: number;
      unweighedFruits: number;
      yieldG: number;
      lowerG: number;
      upperG: number;
    }

    interface DashboardForecast {
      available: boolean;
      calibrated: boolean;
      note?: string | null;
      reason: string;
      horizonDays: number;
      meanTempC?: number | null;
      temperatures: number[];
      clips: number;
      trackedFruits: number;
      ripeNow: number;
      readyWithinHorizon: number;
      unweighedFruits: number;
      days: DashboardDay[];
      totalG?: number | null;
      lowerG?: number | null;
      upperG?: number | null;
    }

    interface Dashboard {
      generatedAt: string;
      date: string;
      scope: string;
      caveats: string[];
      estimation: DashboardEstimation;
      images: { total: number; success: number; failed: number; today: number };
      videos: { total: number; success: number; failed: number; today: number };
      harvestToday: DashboardHarvestToday;
      grades: { images: GradeCounts; videos: GradeCounts; total: GradeCounts };
      forecast: DashboardForecast;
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
