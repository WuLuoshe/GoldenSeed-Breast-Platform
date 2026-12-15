// 患者中心与患者档案的纯逻辑：筛选、排序、统计、分页、建档校验、编号生成、
// 批量管理、时间轴排序与最近访问去重。
//
// 与第二批 doctorHomeModel.ts 相同：不依赖 React、不读写 DOM、不发起请求，
// 因此可以被 Vitest 直接测试；组件只负责渲染与交互状态。
//
// 医学边界：本文件只处理演示管理资料（管理状态、负责医生、最近访问），
// 不生成诊断、风险评分或治疗建议，也不修改时间轴医学事件。

import { careStageFullLabels, careStageLabels } from '../data/doctorHomeDemo'
import type { CareStageId } from '../data/doctorHomeDemo'
import { demoPatients } from '../data/patientsDemo'
import { managementStatusLabels } from '../data/patientsDemo'
import type { DemoGender, DemoPatient, DemoTimelineEvent, ManagementStatusId } from '../data/patientsDemo'

/** 列表分页大小：12 条演示数据下可演示两页。 */
export const PATIENT_PAGE_SIZE = 8

/** 最近访问保留条数。 */
export const RECENT_VISIT_LIMIT = 5

export type PatientFilter = {
  readonly query: string
  /** 业务阶段多选；空数组表示全部。 */
  readonly stages: readonly CareStageId[]
  /** 管理状态快捷筛选；空数组表示全部。 */
  readonly statuses: readonly ManagementStatusId[]
  readonly ageMin: number | null
  readonly ageMax: number | null
  /** 负责医生；null 表示全部。 */
  readonly doctor: string | null
  /** 建档时间范围，YYYY-MM-DD（含边界）。 */
  readonly createdAtFrom: string | null
  readonly createdAtTo: string | null
  /** 最近活动时间范围，YYYY-MM-DD（含边界）。 */
  readonly activityFrom: string | null
  readonly activityTo: string | null
}

export const emptyPatientFilter: PatientFilter = {
  query: '',
  stages: [],
  statuses: [],
  ageMin: null,
  ageMax: null,
  doctor: null,
  createdAtFrom: null,
  createdAtTo: null,
  activityFrom: null,
  activityTo: null
}

export function isFilterActive(filter: PatientFilter): boolean {
  return (
    filter.query.trim() !== '' ||
    filter.stages.length > 0 ||
    filter.statuses.length > 0 ||
    filter.ageMin !== null ||
    filter.ageMax !== null ||
    filter.doctor !== null ||
    filter.createdAtFrom !== null ||
    filter.createdAtTo !== null ||
    filter.activityFrom !== null ||
    filter.activityTo !== null
  )
}

function dayOf(iso: string): string {
  return iso.slice(0, 10)
}

export function matchesPatientFilter(patient: DemoPatient, filter: PatientFilter): boolean {
  const query = filter.query.trim().toLowerCase()
  if (query && !patient.name.toLowerCase().includes(query) && !patient.patientCode.toLowerCase().includes(query)) return false
  if (filter.stages.length > 0 && !filter.stages.some(stage => patient.businessStages.includes(stage))) return false
  if (filter.statuses.length > 0 && !filter.statuses.includes(patient.managementStatus)) return false
  if (filter.ageMin !== null && patient.age < filter.ageMin) return false
  if (filter.ageMax !== null && patient.age > filter.ageMax) return false
  if (filter.doctor !== null && patient.responsibleDoctor !== filter.doctor) return false
  const created = patient.createdAt
  if (filter.createdAtFrom !== null && created < filter.createdAtFrom) return false
  if (filter.createdAtTo !== null && created > filter.createdAtTo) return false
  const activity = dayOf(patient.lastActivityAt)
  if (filter.activityFrom !== null && activity < filter.activityFrom) return false
  if (filter.activityTo !== null && activity > filter.activityTo) return false
  return true
}

/** 默认按最近活动倒序；同时间以编号升序收尾，保证排序稳定。 */
export function sortPatients(patients: readonly DemoPatient[]): DemoPatient[] {
  return [...patients].sort((a, b) => {
    const delta = b.lastActivityAt.localeCompare(a.lastActivityAt)
    return delta !== 0 ? delta : a.patientCode.localeCompare(b.patientCode)
  })
}

export function filterPatients(patients: readonly DemoPatient[], filter: PatientFilter): DemoPatient[] {
  return sortPatients(patients.filter(patient => matchesPatientFilter(patient, filter)))
}

export type PatientPage<T> = {
  readonly items: readonly T[]
  readonly page: number
  readonly pageCount: number
  readonly total: number
}

export function paginatePatients<T>(items: readonly T[], page: number, pageSize: number = PATIENT_PAGE_SIZE): PatientPage<T> {
  const pageCount = Math.max(1, Math.ceil(items.length / pageSize))
  const safePage = Math.min(Math.max(1, page), pageCount)
  const start = (safePage - 1) * pageSize
  return { items: items.slice(start, start + pageSize), page: safePage, pageCount, total: items.length }
}

export type PatientStats = {
  readonly total: number
  readonly active: number
  readonly contactPending: number
  readonly archived: number
}

/** 四项统计全部来自同一患者数据源，管理状态变化后随快照同步更新。 */
export function computePatientStats(patients: readonly DemoPatient[] = demoPatients): PatientStats {
  const stats = { total: patients.length, active: 0, contactPending: 0, archived: 0 }
  for (const patient of patients) {
    if (patient.managementStatus === 'active') stats.active += 1
    else if (patient.managementStatus === 'contact-pending') stats.contactPending += 1
    else stats.archived += 1
  }
  return stats
}

// ---------- 新增患者建档 ----------

export type NewPatientDraft = {
  readonly name: string
  /** 表单输入原文，校验通过后才转数字。 */
  readonly age: string
  readonly gender: DemoGender | ''
  readonly stages: readonly CareStageId[]
  readonly doctor: string
  readonly status: ManagementStatusId
  readonly phone: string
  readonly note: string
}

export type NewPatientErrors = Partial<Record<'name' | 'age' | 'gender', string>>

export function validateNewPatient(draft: NewPatientDraft): NewPatientErrors {
  const errors: NewPatientErrors = {}
  if (draft.name.trim() === '') errors.name = '请填写患者姓名（演示代号即可）。'
  const age = draft.age.trim()
  const ageNumber = Number(age)
  if (!/^\d{1,3}$/.test(age) || ageNumber < 0 || ageNumber > 120) errors.age = '年龄需为 0 至 120 之间的整数。'
  if (draft.gender === '') errors.gender = '请选择性别。'
  return errors
}

const CODE_PATTERN = /DEMO-P(\d+)$/

/** 演示编号顺序生成：取现有最大序号加一，不足三位补零。 */
export function nextPatientCode(patients: readonly DemoPatient[] = demoPatients): string {
  let max = 0
  for (const patient of patients) {
    const match = CODE_PATTERN.exec(patient.patientCode)
    if (match) max = Math.max(max, Number(match[1]))
  }
  return `DEMO-P${String(max + 1).padStart(3, '0')}`
}

export function createPatient(draft: NewPatientDraft, code: string, nowIso: string): DemoPatient {
  return {
    id: code,
    patientCode: code,
    name: draft.name.trim(),
    age: Number(draft.age.trim()),
    gender: draft.gender === '' ? '其他' : draft.gender,
    businessStages: draft.stages,
    managementStatus: draft.status,
    responsibleDoctor: draft.doctor,
    createdAt: dayOf(nowIso),
    lastActivityAt: nowIso,
    contactPhone: draft.phone.trim() === '' ? undefined : draft.phone.trim(),
    administrativeNote: draft.note.trim() === '' ? undefined : draft.note.trim()
  }
}

// ---------- 批量管理 ----------

/** 批量分配负责医生：只改演示管理字段，返回新数组。 */
export function assignDoctor(patients: readonly DemoPatient[], ids: readonly string[], doctor: string): DemoPatient[] {
  const set = new Set(ids)
  return patients.map(patient => (set.has(patient.id) ? { ...patient, responsibleDoctor: doctor } : patient))
}

/** 批量调整管理状态：只改演示管理字段，返回新数组。 */
export function setManagementStatus(patients: readonly DemoPatient[], ids: readonly string[], status: ManagementStatusId): DemoPatient[] {
  const set = new Set(ids)
  return patients.map(patient => (set.has(patient.id) ? { ...patient, managementStatus: status } : patient))
}

/** 筛选变化后清理不再出现在结果中的选择。 */
export function pruneSelection(selected: readonly string[], visible: readonly DemoPatient[]): string[] {
  const visibleIds = new Set(visible.map(patient => patient.id))
  return selected.filter(id => visibleIds.has(id))
}

// ---------- 时间轴 ----------

/** 时间轴按实际发生时间倒序；同时间以事件 ID 升序收尾。 */
export function sortTimeline(events: readonly DemoTimelineEvent[]): DemoTimelineEvent[] {
  return [...events].sort((a, b) => {
    const delta = b.occurredAt.localeCompare(a.occurredAt)
    return delta !== 0 ? delta : a.id.localeCompare(b.id)
  })
}

export function timelineForPatient(events: readonly DemoTimelineEvent[], patientId: string): DemoTimelineEvent[] {
  return sortTimeline(events.filter(event => event.patientId === patientId))
}

export function eventsForStage(events: readonly DemoTimelineEvent[], patientId: string, stage: CareStageId): DemoTimelineEvent[] {
  return timelineForPatient(events, patientId).filter(event => event.businessStage === stage)
}

// ---------- 最近访问 ----------

export type VisitEntry = {
  readonly patientId: string
  readonly at: string
}

/** 同一患者只保留一次并置顶，最多保留 5 条。 */
export function recordVisit(visits: readonly VisitEntry[], patientId: string, at: string): VisitEntry[] {
  return [{ patientId, at }, ...visits.filter(visit => visit.patientId !== patientId)].slice(0, RECENT_VISIT_LIMIT)
}

// ---------- 展示格式化 ----------

export function formatDate(iso: string): string {
  return dayOf(iso)
}

export function formatDateTime(iso: string): string {
  return `${dayOf(iso)} ${iso.slice(11, 16)}`
}

/** 最近访问时间标签：刚刚 / N 分钟前 / 今天 HH:mm / MM-DD HH:mm。 */
export function formatVisitLabel(at: string, nowIso: string): string {
  const then = new Date(at).getTime()
  const now = new Date(nowIso).getTime()
  if (Number.isNaN(then) || Number.isNaN(now)) return formatDateTime(at)
  const minutes = Math.floor((now - then) / 60000)
  if (minutes < 1) return '刚刚'
  if (minutes < 60) return `${minutes} 分钟前`
  if (dayOf(at) === dayOf(nowIso)) return `今天 ${at.slice(11, 16)}`
  return `${at.slice(5, 10)} ${at.slice(11, 16)}`
}

/** 当前筛选条件摘要，用于筛选区下方的条件 chips。 */
export function filterSummaryParts(filter: PatientFilter): string[] {
  const parts: string[] = []
  const query = filter.query.trim()
  if (query) parts.push(`搜索：${query}`)
  if (filter.stages.length > 0) parts.push(`阶段：${filter.stages.map(stage => careStageLabels[stage]).join('、')}`)
  if (filter.statuses.length > 0) parts.push(`状态：${filter.statuses.map(status => managementStatusLabels[status]).join('、')}`)
  if (filter.ageMin !== null || filter.ageMax !== null) parts.push(`年龄：${filter.ageMin ?? '不限'} - ${filter.ageMax ?? '不限'}`)
  if (filter.doctor !== null) parts.push(`负责医生：${filter.doctor}`)
  if (filter.createdAtFrom !== null || filter.createdAtTo !== null) parts.push(`建档：${filter.createdAtFrom ?? '不限'} 至 ${filter.createdAtTo ?? '不限'}`)
  if (filter.activityFrom !== null || filter.activityTo !== null) parts.push(`最近活动：${filter.activityFrom ?? '不限'} 至 ${filter.activityTo ?? '不限'}`)
  return parts
}

/** 业务阶段标签文字，供组件复用。 */
export function stageLabel(stage: CareStageId): string {
  return careStageLabels[stage]
}

export function stageFullLabel(stage: CareStageId): string {
  return careStageFullLabels[stage]
}
