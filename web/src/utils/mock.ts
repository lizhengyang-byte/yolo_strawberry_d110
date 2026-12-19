/**
 * Deterministic demo data for the strawberry pages.
 *
 * Used only when the algo service is unreachable, so the UI stays explorable
 * offline; `/home` never falls back to it. Demo results carry no weight or
 * yield numbers, so nothing here can be mistaken for a measurement or an
 * estimate.
 *
 * The generator is seeded, so the same seed always yields the same numbers.
 */

function createRandom(seed: number) {
  let state = seed % 2147483647;

  if (state <= 0) state += 2147483646;

  return () => {
    state = (state * 16807) % 2147483647;
    return (state - 1) / 2147483646;
  };
}

function randInt(random: () => number, min: number, max: number) {
  return Math.floor(random() * (max - min + 1)) + min;
}

/** a plausible single-image detection result */
export function createMockImageResult(seed: number, overrides: Partial<Api.Strawberry.ImageResult> = {}) {
  const random = createRandom(seed);
  const width = 1280;
  const height = 720;

  const targets: Api.Strawberry.Target[] = [];
  const counts = { RP: randInt(random, 3, 9), UR: randInt(random, 2, 7), PD: randInt(random, 1, 4) };

  (['RP', 'UR', 'PD'] as const).forEach(code => {
    for (let i = 0; i < counts[code]; i += 1) {
      const boxWidth = randInt(random, 60, 150);
      const boxHeight = randInt(random, 60, 150);
      const x = randInt(random, 20, width - boxWidth - 20);
      const y = randInt(random, 20, height - boxHeight - 20);

      targets.push({
        targetCode: code,
        confidence: Number((0.55 + random() * 0.44).toFixed(4)),
        bbox: { x, y, width: boxWidth, height: boxHeight },
        className: code === 'RP' ? 'ripe' : code === 'UR' ? 'unripe' : 'peduncle',
        targetName: code === 'RP' ? '成熟果' : code === 'UR' ? '未成熟果' : '果梗',
        ripeness: code === 'RP' ? '成熟' : code === 'UR' ? '未熟' : '不涉及',
        ripenessScore:
          code === 'RP'
            ? Number((0.8 + random() * 0.2).toFixed(3))
            : code === 'UR'
              ? Number((0.2 + random() * 0.5).toFixed(3))
              : null,
        pixelArea: boxWidth * boxHeight,
        weightAvailable: false
      });
    }
  });

  const ripe = targets.filter(item => item.targetCode === 'RP').length;
  const unripe = targets.filter(item => item.targetCode === 'UR').length;
  const stem = targets.filter(item => item.targetCode === 'PD').length;

  const harvestStatus: Api.Strawberry.HarvestStatus = ripe > 0 ? '可采收' : unripe > 0 ? '暂不可采收' : '无果实';

  return {
    taskId: `MOCK-${seed}`,
    imageName: `mock_${seed}.jpg`,
    modelVersion: 'yolov8s-v2.0.0',
    resultStatus: 'SUCCESS',
    costMs: randInt(random, 35, 180),
    imageWidth: width,
    imageHeight: height,
    harvestStatus,
    targetCount: targets.length,
    fruitCount: ripe + unripe,
    ripeCount: ripe,
    unripeCount: unripe,
    stemCount: stem,
    targets,
    finishedAt: new Date().toISOString(),
    ...overrides
  } satisfies Api.Strawberry.ImageResult;
}

/** a plausible video result with frame-level counts and tracking summary */
export function createMockVideoResult(seed: number, frameCount = 24): Api.Strawberry.VideoResult {
  const random = createRandom(seed);
  const frames: Api.Strawberry.VideoFrameResult[] = [];

  let baseRipe = randInt(random, 4, 10);
  let baseUnripe = randInt(random, 2, 6);

  for (let index = 0; index < frameCount; index += 1) {
    // drift slowly so the curve looks like a camera pan rather than noise
    baseRipe = Math.max(0, baseRipe + randInt(random, -2, 2));
    baseUnripe = Math.max(0, baseUnripe + randInt(random, -1, 1));
    const stem = randInt(random, 0, 3);

    frames.push({
      frameIndex: index * 5,
      timestampMs: index * 500,
      targetCount: baseRipe + baseUnripe + stem,
      ripeCount: baseRipe,
      unripeCount: baseUnripe,
      stemCount: stem,
      targets: null
    });
  }

  const totalDetections = frames.reduce((sum, item) => sum + item.targetCount, 0);
  const ripeDetections = frames.reduce((sum, item) => sum + item.ripeCount, 0);
  const unripeDetections = frames.reduce((sum, item) => sum + item.unripeCount, 0);
  const stemDetections = frames.reduce((sum, item) => sum + item.stemCount, 0);
  const fruitCounts = frames.map(item => item.ripeCount + item.unripeCount);
  const harvestFrames = frames.filter(item => item.ripeCount > 0).length;

  return {
    taskId: `MOCK-VIDEO-${seed}`,
    modelVersion: 'yolov8s-v2.0.0',
    resultStatus: 'SUCCESS',
    costMs: randInt(random, 1800, 6400),
    video: {
      width: 1920,
      height: 1080,
      fps: 30,
      durationMs: frameCount * 500,
      totalFrames: frameCount * 5,
      processedFrames: frameCount,
      sampleFps: 2
    },
    summary: {
      processedFrames: frameCount,
      totalDetections,
      ripeDetections,
      unripeDetections,
      stemDetections,
      maxFruitsInFrame: Math.max(...fruitCounts),
      avgFruitsPerFrame: Number((fruitCounts.reduce((a, b) => a + b, 0) / frameCount).toFixed(2)),
      fruitFrames: fruitCounts.filter(value => value > 0).length,
      harvestFrames,
      harvestRatio: Number((harvestFrames / frameCount).toFixed(4)),
      tracking: {
        enabled: true,
        tracker: 'bytetrack',
        totalTracks: randInt(random, 14, 28),
        uniqueFruits: randInt(random, 12, 24),
        uniqueRipe: randInt(random, 7, 15),
        uniqueUnripe: randInt(random, 5, 11),
        uniqueStems: randInt(random, 2, 6),
        untrackedDetections: randInt(random, 0, 3)
      },
      // Demo mode has no measurements behind it, so it must not show forecast
      // numbers that could be mistaken for real predictions. The real service
      // does output empirical estimates (calibrated=false + note); the demo
      // keeps the fields empty instead.
      yieldForecast: {
        calibrated: false,
        reason: '演示数据：未运行算法服务，不给出天数与产量',
        note: null,
        horizonDays: 14,
        meanTempC: null,
        dailyGdd: null,
        extrapolated: false,
        trackedFruits: randInt(random, 12, 24),
        ripeNow: 0,
        readyWithinHorizon: 0,
        projectedYieldG: null,
        excludedFruits: 0,
        yieldIsPartial: false,
        fruits: []
      }
    },
    frames,
    finishedAt: new Date().toISOString()
  };
}

/** daily yield forecast for the next `days` days, with an uncertainty band */
export function createMockForecast(seed: number, days = 14) {
  const random = createRandom(seed);
  const today = new Date();
  const rows: {
    date: string;
    label: string;
    harvestKg: number;
    lowerKg: number;
    upperKg: number;
    ripeCount: number;
    unripeCount: number;
  }[] = [];

  let level = randInt(random, 30, 46);

  for (let offset = 0; offset < days; offset += 1) {
    const date = new Date(today);
    date.setDate(today.getDate() + offset);

    // a weekly rhythm plus a mild upward trend as fruit ripens
    const wave = Math.sin((offset / 7) * Math.PI * 2) * 5;
    const trend = offset * 0.9;
    const harvestKg = Math.max(4, Number((level + wave + trend + random() * 4).toFixed(1)));
    const spread = Number((harvestKg * (0.12 + random() * 0.06)).toFixed(1));

    rows.push({
      date: date.toISOString().slice(0, 10),
      label: offset === 0 ? '今日' : `${date.getMonth() + 1}/${date.getDate()}`,
      harvestKg,
      lowerKg: Number((harvestKg - spread).toFixed(1)),
      upperKg: Number((harvestKg + spread).toFixed(1)),
      ripeCount: Math.round(harvestKg / 0.022),
      unripeCount: Math.round(harvestKg / 0.016)
    });
  }

  return rows;
}

/** heat distribution of estimated harvestable weight per greenhouse bay */
export function createMockHeatmap(seed: number) {
  const random = createRandom(seed);
  const bays = ['A01', 'A02', 'A03', 'A04', 'B01', 'B02', 'B03', 'B04'];
  const layers = ['一层', '二层', '三层'];

  const cells: { bay: string; layer: string; value: number; ripe: number; unripe: number }[] = [];

  bays.forEach(bay => {
    layers.forEach(layer => {
      const ripe = randInt(random, 4, 22);
      const unripe = randInt(random, 3, 16);

      cells.push({
        bay,
        layer,
        value: Number((ripe * 0.022 + unripe * 0.012).toFixed(2)),
        ripe,
        unripe
      });
    });
  });

  return { bays, layers, cells };
}

/** available regression models for the forecast demo */
export function createMockForecastModelTypes(): Api.Strawberry.ForecastModelType[] {
  return [
    { model: 'linear', label: '线性回归', defaultParams: {} },
    { model: 'ridge', label: '岭回归', defaultParams: { alpha: 1.0 } },
    { model: 'random_forest', label: '随机森林', defaultParams: { n_estimators: 300 } },
    { model: 'gradient_boosting', label: '梯度提升', defaultParams: { n_estimators: 300, learning_rate: 0.05 } },
    { model: 'svr', label: '支持向量回归', defaultParams: { C: 1.0, epsilon: 0.1 } }
  ];
}

/** mock historical datasets for the regression forecast demo */
export function createMockForecastDatasets(): Api.Strawberry.ForecastDataset[] {
  const now = new Date().toISOString();

  return [
    {
      datasetId: 'ds_demo_001',
      name: '1号棚日产量（演示）',
      dateColumn: 'date',
      targetColumn: 'yieldKg',
      featureColumns: ['tempC', 'lightHours'],
      seriesColumn: null,
      frequency: 'D',
      rowCount: 90,
      importedAt: now
    },
    {
      datasetId: 'ds_demo_002',
      name: '2号棚周产量（演示）',
      dateColumn: 'week',
      targetColumn: 'yieldKg',
      featureColumns: ['tempC'],
      seriesColumn: null,
      frequency: 'W',
      rowCount: 52,
      importedAt: now
    }
  ];
}

/** mock trained models for the regression forecast demo */
export function createMockForecastModels(): Api.Strawberry.ForecastModel[] {
  const now = new Date().toISOString();
  const base = {
    datasetId: 'ds_demo_001',
    lags: 3,
    featureNames: [
      'doy_sin',
      'doy_cos',
      'year_offset',
      'tempC',
      'lightHours',
      'target_lag_1',
      'target_lag_2',
      'target_lag_3'
    ],
    dateColumn: 'date',
    targetColumn: 'yieldKg',
    featureColumns: ['tempC', 'lightHours'],
    frequency: 'D',
    nTrain: 72,
    nTest: 18,
    lastDate: new Date().toISOString().slice(0, 10),
    trainedAt: now
  };

  return [
    {
      ...base,
      modelId: 'fc_demo_ridge',
      model: 'ridge',
      modelLabel: '岭回归',
      metrics: { r2: 0.914, rmse: 2.86, mae: 2.31, mape: 6.4, nTest: 18, smallTestSet: false },
      residualStd: 3.1
    },
    {
      ...base,
      modelId: 'fc_demo_rf',
      model: 'random_forest',
      modelLabel: '随机森林',
      metrics: { r2: 0.882, rmse: 3.24, mae: 2.58, mape: 7.1, nTest: 18, smallTestSet: false },
      residualStd: 3.5
    },
    {
      ...base,
      modelId: 'fc_demo_gb',
      model: 'gradient_boosting',
      modelLabel: '梯度提升',
      metrics: { r2: 0.896, rmse: 3.01, mae: 2.4, mape: 6.6, nTest: 18, smallTestSet: false },
      residualStd: 3.3
    }
  ];
}

/** mock prediction curve for the regression forecast demo */
export function createMockForecastPrediction(seed: number, days = 14): Api.Strawberry.ForecastPrediction {
  const rows = createMockForecast(seed, days);

  return {
    modelId: 'fc_demo_ridge',
    model: 'ridge',
    mode: 'horizon',
    frequency: 'D',
    residualStd: 3.1,
    extrapolated: true,
    assumedFeatures: [{ tempC: true, lightHours: true }],
    predictions: rows.map(row => ({
      date: row.date,
      value: row.harvestKg,
      lower: row.lowerKg,
      upper: row.upperKg
    }))
  };
}

export type ReviewKind = 'missed' | 'false-positive' | 'low-confidence';

/** samples flagged for agronomist review */
export function createMockReviewQueue(seed: number, count = 12) {
  const random = createRandom(seed);
  const kinds: ReviewKind[] = ['missed', 'false-positive', 'low-confidence'];
  const bays = ['A01', 'A02', 'A03', 'B01', 'B02', 'B03'];

  return Array.from({ length: count }, (_, index) => {
    const kind = kinds[randInt(random, 0, kinds.length - 1)];
    const base = createMockImageResult(seed * 100 + index);

    return {
      id: `RV-${String(index + 1).padStart(3, '0')}`,
      kind,
      bay: bays[randInt(random, 0, bays.length - 1)],
      capturedAt: new Date(Date.now() - randInt(random, 1, 72) * 3600 * 1000).toISOString(),
      confidence: Number((0.28 + random() * 0.3).toFixed(3)),
      note:
        kind === 'missed'
          ? '遮挡严重，疑似漏检成熟果'
          : kind === 'false-positive'
            ? '反光区域被误判为成熟果'
            : '置信度偏低，建议人工确认',
      result: base,
      status: 'pending' as 'pending' | 'confirmed' | 'rejected'
    };
  });
}
