// 医生工作台首页的纯逻辑：筛选、排序、统计、演示状态推进与撤销。
//
// 本文件不依赖 React、不读写 DOM、不发起任何请求，因此可以被 Vitest 直接测试，
// 组件只负责渲染与交互状态（任务书 12：数据、逻辑与 JSX 分离）。
//
// 医学边界（任务书 5.9）：这里只处理「演示任务处理状态」。
// 医学审核状态是数据文件里的不可变常量，本文件不读取、不返回、也不修改它。

import {
  demoStatusLabels,
  doctorDemoTasks,
  managedPatientTotal
} from '../data/doctorHomeDemo'
import type {
  DemoTaskStatus,
  DoctorDemoTask,
  TaskKindId
} from '../data/doctorHomeDemo'

/** 任务 ID → 演示处理状态。只存在于页面状态中，刷新即恢复。 */
export type TaskStatusMap = Readonly<Record<string, DemoTaskStatus>>

export type TaskKindFilter = 'all' | TaskKindId
export type TaskStatusFilter = 'all' | DemoTaskStatus

export type TaskFilter = {
  readonly kind: TaskKindFilter
  readonly status: TaskStatusFilter
}

/**
 * 一次可逆的演示状态变更记录，也是操作历史里最小的变更单元。
 * 单步推进产生一条变更；批量事务把多条变更打包进同一个 HistoryEntry。
 */
export type UndoEntry = {
  readonly taskId: string
  readonly from: DemoTaskStatus
  readonly to: DemoTaskStatus
}

const PRIORITY_ORDER: Record<DoctorDemoTask['priority'], number> = {
  urgent: 0,
  high: 1,
  normal: 2,
  low: 3
}

const STAGE_ORDER: Record<DoctorDemoTask['stage'], number> = {
  pre: 0,
  on: 1,
  post: 2
}

/** 演示状态推进顺序：待处理 → 处理中 → 已处理（演示）。 */
const STATUS_ORDER: Record<DemoTaskStatus, number> = {
  pending: 0,
  'in-progress': 1,
  done: 2
}

export function initialTaskStatuses(tasks: readonly DoctorDemoTask[] = doctorDemoTasks): TaskStatusMap {
  const map: Record<string, DemoTaskStatus> = {}
  for (const task of tasks) map[task.id] = task.initialStatus
  return map
}

export function statusOf(taskId: string, statuses: TaskStatusMap): DemoTaskStatus {
  return statuses[taskId] ?? 'pending'
}

export function isUnfinished(taskId: string, statuses: TaskStatusMap): boolean {
  return statusOf(taskId, statuses) !== 'done'
}

/** 下一步演示状态；已处理（演示）是终态，返回 null，界面据此禁用重复操作。 */
export function nextDemoStatus(current: DemoTaskStatus): DemoTaskStatus | null {
  if (current === 'pending') return 'in-progress'
  if (current === 'in-progress') return 'done'
  return null
}

/**
 * 应用一次演示状态变更，返回新的状态表与可撤销记录。
 * 目标状态非法（例如从 pending 直接跳到 done）或任务不存在时返回 null，不产生部分修改。
 */
export function applyStatusChange(
  statuses: TaskStatusMap,
  taskId: string,
  to: DemoTaskStatus
): { statuses: TaskStatusMap; undo: UndoEntry } | null {
  const current = statuses[taskId]
  if (current === undefined) return null
  if (nextDemoStatus(current) !== to) return null
  return {
    statuses: { ...statuses, [taskId]: to },
    undo: { taskId, from: current, to }
  }
}

/** 撤销最近一次变更，恢复该任务操作前的状态；没有可撤销记录时返回 null。 */
export function undoStatusChange(statuses: TaskStatusMap, undo: UndoEntry | null): TaskStatusMap | null {
  if (!undo) return null
  if (statuses[undo.taskId] === undefined) return null
  return { ...statuses, [undo.taskId]: undo.from }
}

/** 恢复全部演示数据到初始状态（用于「全部已处理」后的重置）。 */
export function resetTaskStatuses(tasks: readonly DoctorDemoTask[] = doctorDemoTasks): TaskStatusMap {
  return initialTaskStatuses(tasks)
}

// ---------- 多级撤销 / 重做操作历史（FE-02） ----------
//
// 历史栈取代了原先「只保留最近一次可撤销操作」的单条记录。三条不变量：
// 1. 一条历史记录可以包含多个变更，批量事务整体进出历史，不存在半批状态。
// 2. 任何新的有效操作都会清空重做栈。
// 3. 撤销栈最多保留 HISTORY_LIMIT 条，超出丢弃最旧的；重做栈因此也天然有界。
//
// 这里全部是纯函数：不碰 DOM、不发请求、不写本地存储，刷新页面即回到初始演示值。

/** 可连续撤销的级数上限，也是任务单要求的下限（至少 10 级）。 */
export const HISTORY_LIMIT = 10

/** 历史记录的来源：单步推进，或一次批量事务（当前只有「恢复演示数据」）。 */
export type HistoryEntryKind = 'advance' | 'reset'

export type HistoryEntry = {
  readonly kind: HistoryEntryKind
  readonly changes: readonly UndoEntry[]
}

/** 撤销栈与重做栈都按「最旧在前」存放，栈顶在数组末尾。 */
export type TaskHistory = {
  readonly statuses: TaskStatusMap
  readonly past: readonly HistoryEntry[]
  readonly future: readonly HistoryEntry[]
}

export function initialHistory(statuses: TaskStatusMap = initialTaskStatuses()): TaskHistory {
  return { statuses, past: [], future: [] }
}

export function canUndo(history: TaskHistory): boolean {
  return history.past.length > 0
}

export function canRedo(history: TaskHistory): boolean {
  return history.future.length > 0
}

export function undoDepth(history: TaskHistory): number {
  return history.past.length
}

export function redoDepth(history: TaskHistory): number {
  return history.future.length
}

/** 下一次撤销会还原的记录；栈空时返回 null。 */
export function nextUndoEntry(history: TaskHistory): HistoryEntry | null {
  return history.past.length === 0 ? null : history.past[history.past.length - 1]
}

/** 下一次重做会重放的记录；栈空时返回 null。 */
export function nextRedoEntry(history: TaskHistory): HistoryEntry | null {
  return history.future.length === 0 ? null : history.future[history.future.length - 1]
}

/** 正向重放一组变更。任一变更的前置状态与当前不符就整批放弃，不产生部分修改。 */
function replayForward(statuses: TaskStatusMap, changes: readonly UndoEntry[]): TaskStatusMap | null {
  let current = statuses
  for (const change of changes) {
    if (current[change.taskId] !== change.from) return null
    current = { ...current, [change.taskId]: change.to }
  }
  return current
}

/** 反向还原一组变更，按相反顺序执行，同样要求前置状态匹配。 */
function replayBackward(statuses: TaskStatusMap, changes: readonly UndoEntry[]): TaskStatusMap | null {
  let current = statuses
  for (const change of [...changes].reverse()) {
    if (current[change.taskId] !== change.to) return null
    const reverted = undoStatusChange(current, change)
    if (!reverted) return null
    current = reverted
  }
  return current
}

/** 入栈并按上限丢弃最旧记录。 */
function pushPast(past: readonly HistoryEntry[], entry: HistoryEntry): HistoryEntry[] {
  const next = [...past, entry]
  return next.length > HISTORY_LIMIT ? next.slice(next.length - HISTORY_LIMIT) : next
}

/**
 * 提交一条历史记录。变更集为空、或任一变更与当前状态不符时返回 null。
 * 提交成功即视为「新操作」，重做栈被清空。
 */
export function commitEntry(
  history: TaskHistory,
  kind: HistoryEntryKind,
  changes: readonly UndoEntry[]
): TaskHistory | null {
  if (changes.length === 0) return null
  const statuses = replayForward(history.statuses, changes)
  if (!statuses) return null
  return { statuses, past: pushPast(history.past, { kind, changes }), future: [] }
}

/**
 * 单步推进一个任务的演示状态。任务不存在或已处于终态时返回 null。
 * 状态机方向不变：仍然只允许 待处理 → 处理中 → 已处理（演示）。
 */
export function advanceTask(history: TaskHistory, taskId: string): TaskHistory | null {
  const to = nextDemoStatus(statusOf(taskId, history.statuses))
  if (!to) return null
  const applied = applyStatusChange(history.statuses, taskId, to)
  if (!applied) return null
  return commitEntry(history, 'advance', [applied.undo])
}

/**
 * 「恢复演示数据」作为一条批量事务入栈：把所有与初始演示状态不同的任务一次性还原，
 * 因此一次撤销就能恢复整批。没有任何差异时返回 null，不产生空记录。
 */
export function resetAsTransaction(
  history: TaskHistory,
  tasks: readonly DoctorDemoTask[] = doctorDemoTasks
): TaskHistory | null {
  const initial = resetTaskStatuses(tasks)
  const changes: UndoEntry[] = []
  for (const task of tasks) {
    const from = statusOf(task.id, history.statuses)
    const to = initial[task.id]
    if (to === undefined || from === to) continue
    changes.push({ taskId: task.id, from, to })
  }
  return commitEntry(history, 'reset', changes)
}

/** 撤销栈顶记录：整批还原，并把该记录推入重做栈。栈空或状态不符时返回 null。 */
export function undoStep(history: TaskHistory): TaskHistory | null {
  const entry = nextUndoEntry(history)
  if (!entry) return null
  const statuses = replayBackward(history.statuses, entry.changes)
  if (!statuses) return null
  return { statuses, past: history.past.slice(0, -1), future: [...history.future, entry] }
}

/** 重做栈顶记录：整批重放，并把该记录推回撤销栈。栈空或状态不符时返回 null。 */
export function redoStep(history: TaskHistory): TaskHistory | null {
  const entry = nextRedoEntry(history)
  if (!entry) return null
  const statuses = replayForward(history.statuses, entry.changes)
  if (!statuses) return null
  return { statuses, past: pushPast(history.past, entry), future: history.future.slice(0, -1) }
}

export function matchesFilter(task: DoctorDemoTask, status: DemoTaskStatus, filter: TaskFilter): boolean {
  if (filter.kind !== 'all' && task.kind !== filter.kind) return false
  if (filter.status !== 'all' && status !== filter.status) return false
  return true
}

export function filterTasks(
  tasks: readonly DoctorDemoTask[],
  statuses: TaskStatusMap,
  filter: TaskFilter
): DoctorDemoTask[] {
  return tasks.filter(task => matchesFilter(task, statusOf(task.id, statuses), filter))
}

/**
 * 演示排序：已完成沉底 → 优先级 → 业务阶段（癌前、癌中、癌后）→ 时间 → ID。
 * 阶段先于时间，因此高优先级顺序为 T04、T05、T03、T06（设计文档 6.1）。
 */
export function sortTasks(tasks: readonly DoctorDemoTask[], statuses: TaskStatusMap): DoctorDemoTask[] {
  return [...tasks].sort((a, b) => {
    const aDone = STATUS_ORDER[statusOf(a.id, statuses)] === 2
    const bDone = STATUS_ORDER[statusOf(b.id, statuses)] === 2
    if (aDone !== bDone) return aDone ? 1 : -1
    const priorityDelta = PRIORITY_ORDER[a.priority] - PRIORITY_ORDER[b.priority]
    if (priorityDelta !== 0) return priorityDelta
    const stageDelta = STAGE_ORDER[a.stage] - STAGE_ORDER[b.stage]
    if (stageDelta !== 0) return stageDelta
    const timeDelta = a.sortMinutes - b.sortMinutes
    if (timeDelta !== 0) return timeDelta
    return a.id.localeCompare(b.id)
  })
}

/** 筛选 + 排序，组件直接使用。 */
export function visibleTasks(
  tasks: readonly DoctorDemoTask[],
  statuses: TaskStatusMap,
  filter: TaskFilter
): DoctorDemoTask[] {
  return sortTasks(filterTasks(tasks, statuses, filter), statuses)
}

/** 各类型的任务总数（与状态无关），用于分类筛选按钮上的计数。 */
export function countByKind(tasks: readonly DoctorDemoTask[] = doctorDemoTasks): Record<TaskKindFilter, number> {
  const counts: Record<TaskKindFilter, number> = {
    all: tasks.length,
    'ai-review': 0,
    screening: 0,
    followup: 0,
    'report-check': 0
  }
  for (const task of tasks) counts[task.kind] += 1
  return counts
}

/** 某类型下未完成（待处理 + 处理中）的任务数。 */
export function countUnfinishedByKind(
  kind: TaskKindId,
  tasks: readonly DoctorDemoTask[] = doctorDemoTasks,
  statuses: TaskStatusMap = initialTaskStatuses(tasks)
): number {
  return tasks.filter(task => task.kind === kind && statusOf(task.id, statuses) !== 'done').length
}

export type DoctorHomeStats = {
  /** 固定虚构演示值，不与任务数量联动。 */
  readonly managedPatients: number
  /** 检查与评估未完成数。 */
  readonly screening: number
  /** AI 分析跟进未完成数。 */
  readonly aiReview: number
  /** 康复随访未完成数。 */
  readonly followup: number
}

/**
 * 三项动态统计只统计「待处理 + 处理中」，已完成不再计入（任务书 4.2、5.8）。
 * 两条报告核对任务仍在列表中显示，但不计入这三项业务指标。
 */
export function computeStats(
  tasks: readonly DoctorDemoTask[] = doctorDemoTasks,
  statuses: TaskStatusMap = initialTaskStatuses(tasks)
): DoctorHomeStats {
  return {
    managedPatients: managedPatientTotal,
    screening: countUnfinishedByKind('screening', tasks, statuses),
    aiReview: countUnfinishedByKind('ai-review', tasks, statuses),
    followup: countUnfinishedByKind('followup', tasks, statuses)
  }
}

export type DoctorHomeSummary = {
  /** 未完成待办总数（含报告核对）。 */
  readonly total: number
  readonly urgent: number
  readonly aiReview: number
  readonly allDone: boolean
}

export function computeSummary(
  tasks: readonly DoctorDemoTask[] = doctorDemoTasks,
  statuses: TaskStatusMap = initialTaskStatuses(tasks)
): DoctorHomeSummary {
  const unfinished = tasks.filter(task => statusOf(task.id, statuses) !== 'done')
  return {
    total: unfinished.length,
    urgent: unfinished.filter(task => task.priority === 'urgent').length,
    aiReview: unfinished.filter(task => task.kind === 'ai-review').length,
    allDone: unfinished.length === 0
  }
}

/** 概览区的一句话今日摘要，由演示数据实时计算，不含虚构趋势或环比。 */
export function summarySentence(summary: DoctorHomeSummary): string {
  if (summary.allDone) return '欢迎回来。今日演示待办已全部处理，没有剩余条目。'
  return `欢迎回来。今日共 ${summary.total} 项待办，其中 ${summary.urgent} 项紧急，${summary.aiReview} 项为 AI 分析跟进。`
}

/** 任务行的主操作按钮文字（任务书 5.6）。已完成没有下一步操作。 */
export function taskActionLabel(status: DemoTaskStatus): string | null {
  if (status === 'pending') return '开始处理'
  if (status === 'in-progress') return '标记为已处理（演示）'
  return null
}

// ---------- aria-live 播报文案 ----------
// 文案刻意区分层级：只描述演示待办状态，不使用「审核」「复核完成」等词（设计文档 M1）。

export function announceStart(task: DoctorDemoTask): string {
  return `已开始处理「${task.title}」（演示待办状态，当前为${demoStatusLabels['in-progress']}）。`
}

export function announceDone(task: DoctorDemoTask): string {
  return `已将「${task.title}」标记为已处理（演示）。这不代表医学审核完成。`
}

export function announceUndo(task: DoctorDemoTask, restored: DemoTaskStatus): string {
  return `已撤销上一步演示操作，「${task.title}」恢复为${demoStatusLabels[restored]}。`
}

function findTask(tasks: readonly DoctorDemoTask[], taskId: string): DoctorDemoTask | undefined {
  return tasks.find(item => item.id === taskId)
}

/**
 * 一条历史记录的可读描述，用于撤销/重做按钮的 title 与 aria-label，
 * 让操作前就能知道这一步会动到什么。
 */
export function describeEntry(
  entry: HistoryEntry | null,
  tasks: readonly DoctorDemoTask[] = doctorDemoTasks
): string | null {
  if (!entry || entry.changes.length === 0) return null
  if (entry.changes.length === 1) {
    const task = findTask(tasks, entry.changes[0].taskId)
    return task ? `「${task.title}」` : '该项演示待办'
  }
  return entry.kind === 'reset'
    ? `恢复演示数据（${entry.changes.length} 项）`
    : `${entry.changes.length} 项演示待办`
}

export function announceUndoEntry(
  entry: HistoryEntry,
  tasks: readonly DoctorDemoTask[] = doctorDemoTasks
): string {
  if (entry.changes.length === 1) {
    const change = entry.changes[0]
    const task = findTask(tasks, change.taskId)
    if (task) return announceUndo(task, change.from)
    return '已撤销上一步演示操作。'
  }
  if (entry.kind === 'reset') {
    return `已撤销「恢复演示数据」，${entry.changes.length} 项演示待办回到该操作之前的状态。`
  }
  return `已撤销上一步演示操作，${entry.changes.length} 项演示待办同时恢复。`
}

export function announceRedoEntry(
  entry: HistoryEntry,
  tasks: readonly DoctorDemoTask[] = doctorDemoTasks
): string {
  if (entry.changes.length === 1) {
    const change = entry.changes[0]
    const task = findTask(tasks, change.taskId)
    if (task) return `已重做上一步演示操作，「${task.title}」回到${demoStatusLabels[change.to]}。`
    return '已重做上一步演示操作。'
  }
  if (entry.kind === 'reset') {
    return `已重做「恢复演示数据」，${entry.changes.length} 项演示待办回到初始演示状态。`
  }
  return `已重做上一步演示操作，${entry.changes.length} 项演示待办同时重放。`
}

export function announceReset(count: number): string {
  return `已恢复演示数据，${count} 项待办回到初始演示状态。`
}

export function announceFilter(resultCount: number, total: number): string {
  return resultCount === total
    ? `当前显示全部 ${total} 项演示待办。`
    : `当前筛选下有 ${resultCount} 项待办，共 ${total} 项。`
}
