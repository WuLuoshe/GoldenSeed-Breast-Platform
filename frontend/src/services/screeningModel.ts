// 检查与诊断评估的纯逻辑：筛选、排序、统计、校验、编号生成、记录创建、审核保存与追踪聚合。
// 与第三批 patientCenterModel 同分层：不依赖 React、不读写 DOM、不发起请求，可被 Vitest 直接测试。
//
// 医学边界：本文件只处理演示管理资料；AI 状态为不可变常量，审核保存只写审核字段，
// 不生成诊断、风险评分、置信度或病变趋势。

import type { DemoPatient } from '../data/patientsDemo'
import { AI_MODEL_NOT_CONNECTED } from '../data/screeningDemo'
import type {
  ReviewStatus,
  ScreeningImageAsset,
  ScreeningRecord,
  ScreeningRecordStatus,
  ScreeningReview
} from '../data/screeningDemo'

export type AiFilterId = 'not-connected'

export type ScreeningFilter = {
  readonly query: string
  readonly statuses: readonly ScreeningRecordStatus[]
  readonly aiStates: readonly AiFilterId[]
  readonly reviews: readonly ReviewStatus[]
}

export const emptyScreeningFilter: ScreeningFilter = {
  query: '',
  statuses: [],
  aiStates: [],
  reviews: []
}

export function isScreeningFilterActive(filter: ScreeningFilter): boolean {
  return (
    filter.query.trim() !== '' ||
    filter.statuses.length > 0 ||
    filter.aiStates.length > 0 ||
    filter.reviews.length > 0
  )
}

export type PatientLookup = ReadonlyMap<string, DemoPatient>

export function matchesScreeningFilter(record: ScreeningRecord, patients: PatientLookup, filter: ScreeningFilter): boolean {
  const query = filter.query.trim().toLowerCase()
  if (query) {
    const patient = patients.get(record.patientId)
    const hit =
      record.id.toLowerCase().includes(query) ||
      (patient ? patient.name.toLowerCase().includes(query) || patient.patientCode.toLowerCase().includes(query) : false)
    if (!hit) return false
  }
  if (filter.statuses.length > 0 && !filter.statuses.includes(record.status)) return false
  if (filter.reviews.length > 0 && !filter.reviews.includes(record.review.status)) return false
  if (filter.aiStates.length > 0 && record.aiState === AI_MODEL_NOT_CONNECTED && !filter.aiStates.includes('not-connected')) return false
  return true
}

/** 默认按采集时间倒序；同时间以记录编号升序收尾，保证排序稳定。 */
export function sortScreeningRecords(records: readonly ScreeningRecord[]): ScreeningRecord[] {
  return [...records].sort((a, b) => {
    const delta = b.capturedAt.localeCompare(a.capturedAt)
    return delta !== 0 ? delta : a.id.localeCompare(b.id)
  })
}

export function filterScreeningRecords(
  records: readonly ScreeningRecord[],
  patients: readonly DemoPatient[],
  filter: ScreeningFilter
): ScreeningRecord[] {
  const lookup: PatientLookup = new Map(patients.map(patient => [patient.id, patient]))
  return sortScreeningRecords(records.filter(record => matchesScreeningFilter(record, lookup, filter)))
}

export type ScreeningStats = {
  readonly total: number
  readonly pendingReview: number
  readonly reviewed: number
  readonly patientCount: number
}

export function computeScreeningStats(records: readonly ScreeningRecord[]): ScreeningStats {
  return {
    total: records.length,
    pendingReview: records.filter(record => record.review.status === 'pending').length,
    reviewed: records.filter(record => record.review.status === 'reviewed').length,
    patientCount: new Set(records.map(record => record.patientId)).size
  }
}

// ---------- 新建筛查记录 ----------

export type NewScreeningDraft = {
  readonly patientId: string
  readonly capturedAt: string
  readonly note: string
}

export type NewScreeningErrors = {
  patientId?: string
  images?: string
  capturedAt?: string
}

export function validateNewScreening(
  draft: NewScreeningDraft,
  images: readonly Pick<ScreeningImageAsset, 'id'>[],
  nowIso: string
): NewScreeningErrors {
  const errors: NewScreeningErrors = {}
  if (draft.patientId.trim() === '') errors.patientId = '请选择患者'
  if (images.length === 0) errors.images = '请至少添加一张乳腺影像'
  if (draft.capturedAt.trim() === '') errors.capturedAt = '请填写采集时间'
  else if (draft.capturedAt > nowIso) errors.capturedAt = '采集时间不能晚于当前时间'
  return errors
}

const CODE_PATTERN = /^DEMO-S(\d+)$/

/** 记录编号在已有最大序号上递增；无记录时从 DEMO-S101 起。 */
export function nextScreeningCode(records: readonly ScreeningRecord[]): string {
  const max = records.reduce((current, record) => {
    const match = CODE_PATTERN.exec(record.id)
    return match ? Math.max(current, Number(match[1])) : current
  }, 100)
  return `DEMO-S${max + 1}`
}

export function createScreeningRecord(
  draft: NewScreeningDraft,
  images: readonly ScreeningImageAsset[],
  code: string
): ScreeningRecord {
  return {
    id: code,
    patientId: draft.patientId,
    status: 'registered',
    capturedAt: draft.capturedAt,
    note: draft.note.trim(),
    images,
    aiState: AI_MODEL_NOT_CONNECTED,
    review: { status: 'pending', reviewer: null, reviewedAt: null, note: null, log: [] }
  }
}

// ---------- 医生人工审核 ----------

export type ReviewInput = {
  readonly note: string
  readonly actor: string
  readonly at: string
}

/**
 * 保存演示审核记录：只替换 review 字段并追加操作日志。
 * aiState、images、capturedAt、status 原样保留 —— 人工审核不覆盖 AI 原始预测（医学数据边界 3）。
 */
export function saveReview(record: ScreeningRecord, input: ReviewInput): ScreeningRecord {
  const review: ScreeningReview = {
    status: 'reviewed',
    reviewer: input.actor,
    reviewedAt: input.at,
    note: input.note.trim(),
    log: [...record.review.log, { at: input.at, actor: input.actor, action: '保存演示审核记录' }]
  }
  return { ...record, review }
}

// ---------- 病变动态追踪 ----------

export type ScreeningTracking = {
  /** 同一患者的时点记录，按采集时间升序。 */
  readonly records: readonly ScreeningRecord[]
  /** 恒为 false：演示层没有经过验证的病灶—时点对应关系，不输出任何测量值。 */
  readonly measured: false
}

export const TRACKING_NOT_MEASURED_NOTICE = '未测量病灶变化，须由医生核实。'

export function trackingForPatient(records: readonly ScreeningRecord[], patientId: string): ScreeningTracking {
  const related = records
    .filter(record => record.patientId === patientId)
    .sort((a, b) => {
      const delta = a.capturedAt.localeCompare(b.capturedAt)
      return delta !== 0 ? delta : a.id.localeCompare(b.id)
    })
  return { records: related, measured: false }
}
