/**
 * Domain constants shared by the strawberry pages.
 *
 * Colors follow the ripeness semantics used across the UI: ripe fruit is
 * strawberry red, unripe fruit is leaf green, peduncles are woody brown.
 */

export const TARGET_COLORS = {
  RP: '#e5384f',
  UR: '#5bb974',
  PD: '#a67c52',
  UNKNOWN: '#8a8f98'
} as const;

/** competition three-tier grade colors (青果 / 转色果 / 成熟果) */
export const GRADE_COLORS = {
  green: '#5bb974',
  turning: '#f0a04b',
  ripe: '#e5384f'
} as const;

export const GRADE_LABELS = {
  green: '青果',
  turning: '转色果',
  ripe: '成熟果'
} as const;

export const GRADE_ORDER = ['green', 'turning', 'ripe'] as const;

export type GradeKey = keyof typeof GRADE_COLORS;

/** label shown next to every number that comes from literature coefficients */
export const EMPIRICAL_LABEL = '经验估算·未标定';

export const TARGET_LABELS = {
  RP: '成熟果',
  UR: '未成熟果',
  PD: '果梗',
  UNKNOWN: '未知目标'
} as const;

export const TARGET_ICONS = {
  RP: 'mdi:fruit-cherries',
  UR: 'mdi:sprout-outline',
  PD: 'mdi:leaf',
  UNKNOWN: 'mdi:help-circle-outline'
} as const;

/** the order used by legends, stacked bars and summary tiles */
export const TARGET_ORDER = ['RP', 'UR', 'PD'] as const;

export type TargetCodeKey = keyof typeof TARGET_COLORS;

export const HARVEST_STATUS_META = {
  可采收: { type: 'success', color: '#5bb974', icon: 'mdi:basket-check-outline' },
  暂不可采收: { type: 'warning', color: '#e6a23c', icon: 'mdi:clock-outline' },
  无果实: { type: 'default', color: '#8a8f98', icon: 'mdi:close-circle-outline' }
} as const;

/** error codes returned by the algo service, mapped to readable hints */
export const ERROR_HINTS: Record<string, string> = {
  IMAGE_NOT_FOUND: '图像文件不存在，请确认算法服务能访问该路径',
  IMAGE_DECODE_FAILED: '图像损坏或格式不受支持',
  INFERENCE_FAILED: '模型推理失败，请查看算法服务日志',
  UNSUPPORTED_MODEL_VERSION: '请求的模型版本与当前加载的权重不一致'
};

export function getTargetColor(code: string): string {
  return TARGET_COLORS[code as TargetCodeKey] ?? TARGET_COLORS.UNKNOWN;
}

export function getTargetLabel(code: string): string {
  return TARGET_LABELS[code as TargetCodeKey] ?? TARGET_LABELS.UNKNOWN;
}

export function getTargetIcon(code: string): string {
  return TARGET_ICONS[code as TargetCodeKey] ?? TARGET_ICONS.UNKNOWN;
}
