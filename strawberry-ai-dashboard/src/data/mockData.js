export const summary = {
  total: 1286, green: 486, turning: 352, ripe: 448,
  todayKg: 36.8, next7Kg: 214.6, next14Kg: 386.2,
  confidence: 96.4, fps: 28,
}

export const yieldData = [
  { day: '12/02', ripe: 28, forecast: 30 },
  { day: '12/03', ripe: 31, forecast: 34 },
  { day: '12/04', ripe: 35, forecast: 38 },
  { day: '12/05', ripe: 39, forecast: 43 },
  { day: '12/06', ripe: 43, forecast: 47 },
  { day: '12/07', ripe: 48, forecast: 51 },
  { day: '12/08', ripe: 52, forecast: 56 },
  { day: '12/09', ripe: 55, forecast: 59 },
  { day: '12/10', ripe: 58, forecast: 63 },
  { day: '12/11', ripe: 61, forecast: 67 },
  { day: '12/12', ripe: 65, forecast: 70 },
  { day: '12/13', ripe: 68, forecast: 74 },
  { day: '12/14', ripe: 72, forecast: 78 },
  { day: '12/15', ripe: 76, forecast: 82 },
]

export const greenhouseRows = [
  { name: 'A1 棚', layers: [72, 88, 64, 91, 56, 78] },
  { name: 'A2 棚', layers: [48, 62, 85, 74, 93, 68] },
  { name: 'B1 棚', layers: [91, 82, 76, 59, 71, 87] },
  { name: 'B2 棚', layers: [55, 69, 73, 88, 62, 79] },
]

export const reviewSamples = [
  { id: 'RV-20261202-001', zone: 'A1棚 / 第2层', type: '疑似漏检', confidence: '—', time: '14:22:08', status: '待复核' },
  { id: 'RV-20261202-002', zone: 'A2棚 / 第4层', type: '成熟度不确定', confidence: '62.1%', time: '14:18:35', status: '待复核' },
  { id: 'RV-20261202-003', zone: 'B1棚 / 第1层', type: '疑似误检', confidence: '51.8%', time: '14:12:19', status: '待复核' },
  { id: 'RV-20261202-004', zone: 'B2棚 / 第3层', type: '遮挡目标', confidence: '—', time: '14:06:42', status: '已标记' },
]
