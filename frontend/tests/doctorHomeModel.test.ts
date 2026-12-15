import { describe, expect, it } from 'vitest'
import {
  MEDICAL_REVIEW_NOT_CONNECTED,
  doctorBusinessEntries,
  doctorDemoTasks,
  medicalReviewLabel,
  managedPatientTotal
} from '../src/data/doctorHomeDemo'
import { doctorNavPath } from '../src/data/doctorNavMeta'
import type { DoctorDemoTask } from '../src/data/doctorHomeDemo'
import {
  HISTORY_LIMIT,
  advanceTask,
  announceRedoEntry,
  announceUndoEntry,
  applyStatusChange,
  canRedo,
  canUndo,
  commitEntry,
  computeStats,
  computeSummary,
  countByKind,
  countUnfinishedByKind,
  describeEntry,
  filterTasks,
  initialHistory,
  initialTaskStatuses,
  matchesFilter,
  nextDemoStatus,
  nextRedoEntry,
  nextUndoEntry,
  redoDepth,
  redoStep,
  resetAsTransaction,
  resetTaskStatuses,
  sortTasks,
  statusOf,
  taskActionLabel,
  undoDepth,
  undoStatusChange,
  undoStep,
  visibleTasks
} from '../src/services/doctorHomeModel'
import type { TaskHistory, TaskStatusMap, UndoEntry } from '../src/services/doctorHomeModel'

const ALL = { kind: 'all', status: 'all' } as const

function byId(id: string): DoctorDemoTask {
  const task = doctorDemoTasks.find(item => item.id === id)
  if (!task) throw new Error(`缺少演示任务 ${id}`)
  return task
}

describe('医生首页演示数据完整性', () => {
  it('恰好 14 条任务，ID 唯一且连续为 T01–T14', () => {
    expect(doctorDemoTasks).toHaveLength(14)
    const ids = doctorDemoTasks.map(task => task.id)
    expect(new Set(ids).size).toBe(14)
    expect(ids).toEqual(['T01','T02','T03','T04','T05','T06','T07','T08','T09','T10','T11','T12','T13','T14'])
  })

  it('各类型数量与设计文档一致：AI 5、筛查 4、随访 3、报告核对 2', () => {
    expect(countByKind()).toEqual({ all: 14, 'ai-review': 5, screening: 4, followup: 3, 'report-check': 2 })
  })

  it('各优先级数量：紧急 2、高 4、常规 6、低 2', () => {
    const count = (p: DoctorDemoTask['priority']) => doctorDemoTasks.filter(t => t.priority === p).length
    expect(count('urgent')).toBe(2)
    expect(count('high')).toBe(4)
    expect(count('normal')).toBe(6)
    expect(count('low')).toBe(2)
  })

  it('只有 AI 分析类任务带医学审核字段，且恒为「未接入」', () => {
    for (const task of doctorDemoTasks) {
      if (task.kind === 'ai-review') expect(task.medicalReview).toBe(MEDICAL_REVIEW_NOT_CONNECTED)
      else expect(task.medicalReview).toBeUndefined()
    }
    expect(MEDICAL_REVIEW_NOT_CONNECTED).toBe('未接入')
    expect(medicalReviewLabel).toBe('医学审核：未接入')
  })

  it('任务与数据表被冻结，界面代码无法改写原始演示数据', () => {
    expect(Object.isFrozen(doctorDemoTasks)).toBe(true)
    expect(Object.isFrozen(doctorDemoTasks[0])).toBe(true)
  })

  it('初始状态：T02 与 T10 为处理中，其余为待处理', () => {
    const statuses = initialTaskStatuses()
    expect(statusOf('T02', statuses)).toBe('in-progress')
    expect(statusOf('T10', statuses)).toBe('in-progress')
    expect(doctorDemoTasks.filter(t => statusOf(t.id, statuses) === 'pending')).toHaveLength(12)
    expect(doctorDemoTasks.filter(t => statusOf(t.id, statuses) === 'done')).toHaveLength(0)
  })

  // P3-02：首页业务入口的状态必须与侧边栏 doctorNav.ts 一致——只有筛查是开放项。
  it('业务入口只有癌前筛查为开放态，且直接指向真实筛查路由', () => {
    const byId = new Map(doctorBusinessEntries.map(entry => [entry.moduleId, entry]))
    expect(byId.get('screening')?.status).toBe('open')
    expect(byId.get('screening')?.statusLabel).toBe('演示开放')
    expect(byId.get('screening')?.actionLabel).toBe('进入筛查')
    expect(doctorNavPath('screening')).toBe('/doctor/screening')

    for (const id of ['diagnosis', 'rehabilitation'] as const) {
      expect(byId.get(id)?.status).toBe('planned')
      expect(byId.get(id)?.statusLabel).toBe('规划中')
      expect(byId.get(id)?.actionLabel).toBeNull()
      expect(doctorNavPath(id)).toBe(`/doctor/workspace?module=${id}`)
    }
  })
})

describe('统计口径', () => {
  it('初始统计为 128 / 4 / 5 / 3，报告核对不计入三项业务指标', () => {
    expect(computeStats()).toEqual({
      managedPatients: managedPatientTotal,
      screening: 4,
      aiReview: 5,
      followup: 3
    })
    expect(managedPatientTotal).toBe(128)
    expect(countUnfinishedByKind('report-check')).toBe(2)
  })

  it('未完成 = 待处理 + 处理中；已完成不再计入', () => {
    const statuses = initialTaskStatuses()
    // T02（AI）与 T10（筛查）初始即为处理中，仍计入未完成。
    expect(countUnfinishedByKind('ai-review', doctorDemoTasks, statuses)).toBe(5)
    expect(countUnfinishedByKind('screening', doctorDemoTasks, statuses)).toBe(4)

    const done = applyStatusChange(statuses, 'T02', 'done')
    expect(done).not.toBeNull()
    const after = computeStats(doctorDemoTasks, done!.statuses)
    expect(after.aiReview).toBe(4)
    expect(after.screening).toBe(4)
    expect(after.followup).toBe(3)
    expect(after.managedPatients).toBe(128)
  })

  it('管理患者总数固定，不随任务状态联动', () => {
    let statuses: TaskStatusMap = initialTaskStatuses()
    for (const task of doctorDemoTasks) {
      const first = applyStatusChange(statuses, task.id, 'in-progress')
      if (first) statuses = first.statuses
      const second = applyStatusChange(statuses, task.id, 'done')
      if (second) statuses = second.statuses
    }
    expect(computeStats(doctorDemoTasks, statuses).managedPatients).toBe(128)
    expect(computeSummary(doctorDemoTasks, statuses).allDone).toBe(true)
  })

  it('摘要数字由演示数据实时计算', () => {
    expect(computeSummary()).toEqual({ total: 14, urgent: 2, aiReview: 5, allDone: false })
    const done = applyStatusChange(initialTaskStatuses(), 'T01', 'in-progress')!
    expect(computeSummary(doctorDemoTasks, done.statuses).total).toBe(14)
  })
})

describe('任务筛选', () => {
  const statuses = initialTaskStatuses()

  it('全部分类返回 14 条', () => {
    expect(filterTasks(doctorDemoTasks, statuses, ALL)).toHaveLength(14)
  })

  it('按分类筛选只返回对应类型', () => {
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'ai-review', status: 'all' }).map(t => t.id))
      .toEqual(['T01','T02','T04','T07','T08'])
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'screening', status: 'all' }).map(t => t.id))
      .toEqual(['T05','T09','T10','T13'])
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'followup', status: 'all' }).map(t => t.id))
      .toEqual(['T06','T11','T12'])
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'report-check', status: 'all' }).map(t => t.id))
      .toEqual(['T03','T14'])
  })

  it('按状态筛选只返回对应状态', () => {
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'all', status: 'in-progress' }).map(t => t.id))
      .toEqual(['T02','T10'])
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'all', status: 'pending' })).toHaveLength(12)
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'all', status: 'done' })).toHaveLength(0)
  })

  it('分类与状态可以组合，且互不覆盖', () => {
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'screening', status: 'pending' }).map(t => t.id))
      .toEqual(['T05','T09','T13'])
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'screening', status: 'in-progress' }).map(t => t.id))
      .toEqual(['T10'])
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'ai-review', status: 'in-progress' }).map(t => t.id))
      .toEqual(['T02'])
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'followup', status: 'in-progress' })).toHaveLength(0)
  })

  it('matchesFilter 与 filterTasks 判定一致', () => {
    const task = byId('T10')
    expect(matchesFilter(task, 'in-progress', { kind: 'screening', status: 'in-progress' })).toBe(true)
    expect(matchesFilter(task, 'in-progress', { kind: 'screening', status: 'pending' })).toBe(false)
    expect(matchesFilter(task, 'in-progress', { kind: 'followup', status: 'in-progress' })).toBe(false)
  })
})

describe('演示排序', () => {
  it('优先级 → 业务阶段 → 时间；高优先级顺序为 T04、T05、T03、T06', () => {
    const statuses = initialTaskStatuses()
    const ordered = sortTasks(doctorDemoTasks, statuses).map(t => t.id)
    expect(ordered.slice(0, 6)).toEqual(['T01','T02','T04','T05','T03','T06'])
    expect(ordered).toHaveLength(14)
  })

  it('已完成的任务沉到列表底部，其余顺序不变', () => {
    const changed = applyStatusChange(initialTaskStatuses(), 'T01', 'in-progress')!
    const done = applyStatusChange(changed.statuses, 'T01', 'done')!
    const ordered = sortTasks(doctorDemoTasks, done.statuses).map(t => t.id)
    expect(ordered[ordered.length - 1]).toBe('T01')
    expect(ordered.slice(0, 5)).toEqual(['T02','T04','T05','T03','T06'])
  })

  it('多条已处理任务按优先级 → 业务阶段 → 时间排序，且多次排序结果一致', () => {
    let statuses = initialTaskStatuses()
    for (const id of ['T01', 'T05', 'T03']) {
      let current = statusOf(id, statuses)
      while (current !== 'done') {
        const next = nextDemoStatus(current)!
        statuses = applyStatusChange(statuses, id, next)!.statuses
        current = next
      }
    }

    const firstOrder = sortTasks(doctorDemoTasks, statuses).map(task => task.id)
    const secondOrder = sortTasks([...doctorDemoTasks], statuses).map(task => task.id)

    // 已处理任务仍然沉底，内部按优先级 → 业务阶段 → 时间；未处理任务排序保持不变。
    expect(firstOrder.slice(0, 11)).toEqual(['T02','T04','T06','T08','T09','T10','T07','T11','T12','T13','T14'])
    expect(firstOrder.slice(-3)).toEqual(['T01','T05','T03'])
    expect(secondOrder).toEqual(firstOrder)
  })
})

describe('演示状态推进', () => {
  it('待处理 → 处理中 → 已处理（演示），已完成没有下一步', () => {
    expect(nextDemoStatus('pending')).toBe('in-progress')
    expect(nextDemoStatus('in-progress')).toBe('done')
    expect(nextDemoStatus('done')).toBeNull()
  })

  it('操作按钮文案：开始处理 / 标记为已处理（演示）/ 无', () => {
    expect(taskActionLabel('pending')).toBe('开始处理')
    expect(taskActionLabel('in-progress')).toBe('标记为已处理（演示）')
    expect(taskActionLabel('done')).toBeNull()
  })

  it('推进返回新状态表与撤销记录，不修改原对象', () => {
    const statuses = initialTaskStatuses()
    const result = applyStatusChange(statuses, 'T01', 'in-progress')
    expect(result).not.toBeNull()
    expect(result!.statuses.T01).toBe('in-progress')
    expect(result!.undo).toEqual({ taskId: 'T01', from: 'pending', to: 'in-progress' })
    expect(statusOf('T01', statuses)).toBe('pending')
  })

  it('拒绝跳级推进与未知任务，返回 null 且不产生部分修改', () => {
    const statuses = initialTaskStatuses()
    expect(applyStatusChange(statuses, 'T01', 'done')).toBeNull()
    expect(applyStatusChange(statuses, 'T99', 'in-progress')).toBeNull()
    expect(applyStatusChange(statuses, 'T02', 'pending')).toBeNull()
    expect(statuses).toEqual(initialTaskStatuses())
  })

  // 这两个原语本身只处理「一条变更」，多级历史栈叠加在其之上（见下一个 describe）。
  it('undoStatusChange 只还原传入的那一条变更', () => {
    const first = applyStatusChange(initialTaskStatuses(), 'T01', 'in-progress')!
    const second = applyStatusChange(first.statuses, 'T05', 'in-progress')!
    expect(second.undo).toEqual({ taskId: 'T05', from: 'pending', to: 'in-progress' })

    const reverted = undoStatusChange(second.statuses, second.undo)
    expect(reverted).not.toBeNull()
    expect(statusOf('T05', reverted!)).toBe('pending')
    // 原语只还原这一条，T01 的变更保留。
    expect(statusOf('T01', reverted!)).toBe('in-progress')
  })

  it('没有可撤销记录时返回 null；恢复演示数据回到初始状态', () => {
    expect(undoStatusChange(initialTaskStatuses(), null)).toBeNull()
    const changed = applyStatusChange(initialTaskStatuses(), 'T01', 'in-progress')!
    expect(resetTaskStatuses()).toEqual(initialTaskStatuses())
    expect(changed.statuses).not.toEqual(initialTaskStatuses())
  })

  it('撤销后统计同步恢复：筛查待办 4 → 3 → 4', () => {
    let statuses: TaskStatusMap = initialTaskStatuses()
    expect(computeStats(doctorDemoTasks, statuses).screening).toBe(4)

    const started = applyStatusChange(statuses, 'T05', 'in-progress')!
    statuses = started.statuses
    // 进入处理中仍是未完成，统计不变。
    expect(computeStats(doctorDemoTasks, statuses).screening).toBe(4)

    const finished = applyStatusChange(statuses, 'T05', 'done')!
    statuses = finished.statuses
    expect(computeStats(doctorDemoTasks, statuses).screening).toBe(3)

    const undone = undoStatusChange(statuses, finished.undo as UndoEntry)!
    expect(computeStats(doctorDemoTasks, undone).screening).toBe(4)
  })
})

describe('多级撤销与重做操作历史', () => {
  const TWELVE = ['T01','T03','T04','T05','T06','T07','T08','T09','T11','T12','T13','T14'] as const

  function drive(history: TaskHistory, taskIds: readonly string[]): TaskHistory {
    let current = history
    for (const id of taskIds) {
      const next = advanceTask(current, id)
      expect(next, `推进 ${id} 失败`).not.toBeNull()
      current = next!
    }
    return current
  }

  it('初始历史为空，撤销与重做都不可用', () => {
    const history = initialHistory()
    expect(history.statuses).toEqual(initialTaskStatuses())
    expect(canUndo(history)).toBe(false)
    expect(canRedo(history)).toBe(false)
    expect(undoDepth(history)).toBe(0)
    expect(redoDepth(history)).toBe(0)
    expect(undoStep(history)).toBeNull()
    expect(redoStep(history)).toBeNull()
    expect(nextUndoEntry(history)).toBeNull()
    expect(nextRedoEntry(history)).toBeNull()
  })

  it('至少支持连续撤销 10 步，超出上限后最旧记录被丢弃', () => {
    expect(HISTORY_LIMIT).toBeGreaterThanOrEqual(10)
    let history = drive(initialHistory(), TWELVE)
    expect(undoDepth(history)).toBe(HISTORY_LIMIT)

    for (let step = 0; step < HISTORY_LIMIT; step += 1) {
      const next = undoStep(history)
      expect(next, `第 ${step + 1} 次撤销失败`).not.toBeNull()
      history = next!
    }
    expect(canUndo(history)).toBe(false)
    expect(undoStep(history)).toBeNull()

    // 被丢弃的是最旧的 T01、T03，这两步因此无法再撤销，其余全部回到初始值。
    expect(statusOf('T01', history.statuses)).toBe('in-progress')
    expect(statusOf('T03', history.statuses)).toBe('in-progress')
    expect(statusOf('T04', history.statuses)).toBe('pending')
    expect(statusOf('T14', history.statuses)).toBe('pending')
  })

  it('撤销后可以连续重做，最终状态与撤销前完全一致', () => {
    const latest = drive(initialHistory(), ['T01','T05','T09'])
    let history = latest
    for (let step = 0; step < 3; step += 1) history = undoStep(history)!
    expect(history.statuses).toEqual(initialTaskStatuses())
    expect(redoDepth(history)).toBe(3)
    expect(canUndo(history)).toBe(false)

    for (let step = 0; step < 3; step += 1) history = redoStep(history)!
    expect(history.statuses).toEqual(latest.statuses)
    expect(canRedo(history)).toBe(false)
    expect(redoStep(history)).toBeNull()
  })

  it('部分撤销后重做，只重放被撤销的那几步', () => {
    const latest = drive(initialHistory(), ['T01','T05','T09'])
    let history = undoStep(latest)!
    expect(statusOf('T09', history.statuses)).toBe('pending')
    expect(statusOf('T05', history.statuses)).toBe('in-progress')

    history = redoStep(history)!
    expect(history.statuses).toEqual(latest.statuses)
    expect(statusOf('T09', history.statuses)).toBe('in-progress')
  })

  it('撤销之后发生新操作，原有重做历史被清空', () => {
    let history = drive(initialHistory(), ['T01','T05','T09'])
    history = undoStep(history)!
    history = undoStep(history)!
    expect(redoDepth(history)).toBe(2)

    const advanced = advanceTask(history, 'T13')
    expect(advanced).not.toBeNull()
    history = advanced!
    expect(canRedo(history)).toBe(false)
    expect(redoDepth(history)).toBe(0)
    expect(redoStep(history)).toBeNull()

    // 已撤销的不会自己回来，未撤销的与新操作都保留。
    expect(statusOf('T05', history.statuses)).toBe('pending')
    expect(statusOf('T09', history.statuses)).toBe('pending')
    expect(statusOf('T01', history.statuses)).toBe('in-progress')
    expect(statusOf('T13', history.statuses)).toBe('in-progress')
  })

  it('批量事务：一次撤销恢复整批，一次重做重放整批', () => {
    const changed = drive(initialHistory(), ['T01','T02','T05','T10'])
    const beforeReset = changed.statuses
    expect(beforeReset).not.toEqual(initialTaskStatuses())

    const reset = resetAsTransaction(changed)
    expect(reset).not.toBeNull()
    const afterReset = reset!
    expect(afterReset.statuses).toEqual(initialTaskStatuses())
    expect(undoDepth(afterReset)).toBe(5)

    // 四项变更打包成同一条记录，不是四条。
    const entry = nextUndoEntry(afterReset)!
    expect(entry.kind).toBe('reset')
    expect(entry.changes).toHaveLength(4)

    const undone = undoStep(afterReset)!
    expect(undone.statuses).toEqual(beforeReset)
    expect(nextRedoEntry(undone)!.kind).toBe('reset')
    expect(redoStep(undone)!.statuses).toEqual(initialTaskStatuses())
  })

  it('没有任何差异时「恢复演示数据」不产生空记录', () => {
    const history = initialHistory()
    expect(resetAsTransaction(history)).toBeNull()
    expect(canUndo(history)).toBe(false)
  })

  it('批量事务是原子的：任一变更前置状态不符则整批不生效', () => {
    const history = initialHistory()
    const rejected = commitEntry(history, 'reset', [
      { taskId: 'T01', from: 'pending', to: 'in-progress' },
      // T05 当前是待处理，前置条件写成已完成，整批必须被拒绝。
      { taskId: 'T05', from: 'done', to: 'pending' }
    ])
    expect(rejected).toBeNull()
    expect(history.statuses).toEqual(initialTaskStatuses())
    expect(canUndo(history)).toBe(false)
  })

  it('空变更集不入栈', () => {
    expect(commitEntry(initialHistory(), 'reset', [])).toBeNull()
  })

  it('未知任务的变更与推进都被拒绝，不写入历史', () => {
    const history = initialHistory()
    expect(commitEntry(history, 'reset', [{ taskId: 'T99', from: 'pending', to: 'in-progress' }])).toBeNull()
    expect(advanceTask(history, 'T99')).toBeNull()
    expect(undoDepth(history)).toBe(0)
  })

  it('已处理（演示）是终态，不能再推进也不产生历史记录', () => {
    const history = drive(initialHistory(), ['T01','T01'])
    expect(statusOf('T01', history.statuses)).toBe('done')
    expect(undoDepth(history)).toBe(2)
    expect(advanceTask(history, 'T01')).toBeNull()
    expect(undoDepth(history)).toBe(2)
  })

  it('历史操作不修改传入对象，也不改写被冻结的演示数据', () => {
    const history = initialHistory()
    const originalStatuses = history.statuses
    const advanced = advanceTask(history, 'T01')!
    expect(history.statuses).toBe(originalStatuses)
    expect(statusOf('T01', history.statuses)).toBe('pending')

    const undone = undoStep(advanced)!
    expect(advanced.statuses).not.toBe(undone.statuses)
    expect(statusOf('T01', advanced.statuses)).toBe('in-progress')
    expect(Object.isFrozen(doctorDemoTasks)).toBe(true)
    expect(doctorDemoTasks.every(task => task.initialStatus === statusOf(task.id, initialTaskStatuses()))).toBe(true)
  })

  it('撤销与重做后统计同步：筛查待办 4 → 4 → 3 → 4 → 3', () => {
    let history = initialHistory()
    expect(computeStats(doctorDemoTasks, history.statuses).screening).toBe(4)

    history = advanceTask(history, 'T05')!
    expect(computeStats(doctorDemoTasks, history.statuses).screening).toBe(4)

    history = advanceTask(history, 'T05')!
    expect(computeStats(doctorDemoTasks, history.statuses).screening).toBe(3)
    expect(computeSummary(doctorDemoTasks, history.statuses).total).toBe(13)

    history = undoStep(history)!
    expect(computeStats(doctorDemoTasks, history.statuses).screening).toBe(4)
    expect(computeSummary(doctorDemoTasks, history.statuses).total).toBe(14)

    history = redoStep(history)!
    expect(computeStats(doctorDemoTasks, history.statuses).screening).toBe(3)
  })

  it('播报与描述能说明具体撤销、重做了什么', () => {
    const advanced = advanceTask(initialHistory(), 'T01')!
    const entry = nextUndoEntry(advanced)!
    expect(entry.kind).toBe('advance')
    expect(describeEntry(entry)).toBe(`「${byId('T01').title}」`)
    expect(announceUndoEntry(entry)).toContain(byId('T01').title)
    expect(announceUndoEntry(entry)).toContain('待处理')

    const undone = undoStep(advanced)!
    const redoTarget = nextRedoEntry(undone)!
    expect(describeEntry(redoTarget)).toBe(`「${byId('T01').title}」`)
    expect(announceRedoEntry(redoTarget)).toContain(byId('T01').title)
    expect(announceRedoEntry(redoTarget)).toContain('处理中')

    const batch = resetAsTransaction(drive(initialHistory(), ['T01','T02','T05']))!
    const batchEntry = nextUndoEntry(batch)!
    expect(batchEntry.kind).toBe('reset')
    expect(batchEntry.changes).toHaveLength(3)
    expect(describeEntry(batchEntry)).toContain('3 项')
    expect(announceUndoEntry(batchEntry)).toContain('恢复演示数据')
    expect(announceRedoEntry(batchEntry)).toContain('恢复演示数据')
  })

  it('栈空时描述为 null，供按钮禁用态使用', () => {
    const history = initialHistory()
    expect(describeEntry(nextUndoEntry(history))).toBeNull()
    expect(describeEntry(nextRedoEntry(history))).toBeNull()
    expect(describeEntry(null)).toBeNull()
  })

  it('重做栈深度不会超过撤销栈上限', () => {
    let history = drive(initialHistory(), TWELVE)
    for (let step = 0; step < HISTORY_LIMIT; step += 1) history = undoStep(history)!
    expect(redoDepth(history)).toBe(HISTORY_LIMIT)
    for (let step = 0; step < HISTORY_LIMIT; step += 1) history = redoStep(history)!
    expect(undoDepth(history)).toBe(HISTORY_LIMIT)
    expect(canRedo(history)).toBe(false)
  })
})

describe('医学边界：任务状态与医学审核状态严格分离', () => {
  function everyAiTaskMedicalReview(statuses: TaskStatusMap): string[] {
    return doctorDemoTasks
      .filter(task => task.kind === 'ai-review')
      .map(task => `${task.id}:${task.medicalReview}:${statusOf(task.id, statuses)}`)
  }

  // 沿合法路径把一条任务推进到「已处理（演示）」：
  // T02 与 T10 初始即为处理中，不能再走 pending → in-progress 这一步。
  function driveToDone(statuses: TaskStatusMap, taskId: string): TaskStatusMap {
    let current = statuses
    let guard = 0
    while (statusOf(taskId, current) !== 'done') {
      const next = nextDemoStatus(statusOf(taskId, current))
      expect(next).not.toBeNull()
      const result = applyStatusChange(current, taskId, next!)
      expect(result).not.toBeNull()
      current = result!.statuses
      if (++guard > 5) throw new Error(`任务 ${taskId} 无法推进到已完成`)
    }
    return current
  }

    it('多级撤销与重做同样不会改变医学审核状态', () => {
      const baseline = everyAiTaskMedicalReview(initialTaskStatuses()).map(line => line.split(':')[1])
      const reviewsOf = (statuses: TaskStatusMap) =>
        everyAiTaskMedicalReview(statuses).map(line => line.split(':')[1])

      let history = initialHistory()
      for (const task of doctorDemoTasks) {
        const next = advanceTask(history, task.id)
        if (next) history = next
      }
      expect(reviewsOf(history.statuses)).toEqual(baseline)

      while (canUndo(history)) history = undoStep(history)!
      expect(reviewsOf(history.statuses)).toEqual(baseline)

      while (canRedo(history)) history = redoStep(history)!
      expect(reviewsOf(history.statuses)).toEqual(baseline)

      const reset = resetAsTransaction(history)
      if (reset) expect(reviewsOf(reset.statuses)).toEqual(baseline)
    })

  it('推进、完成、撤销与重置都不会改变医学审核状态', () => {
    const baseline = everyAiTaskMedicalReview(initialTaskStatuses())

    let statuses: TaskStatusMap = initialTaskStatuses()
    for (const task of doctorDemoTasks) {
      statuses = driveToDone(statuses, task.id)
      expect(everyAiTaskMedicalReview(statuses).map(line => line.split(':')[1]))
        .toEqual(baseline.map(line => line.split(':')[1]))
    }

    expect(resetTaskStatuses()).toEqual(initialTaskStatuses())
    expect(everyAiTaskMedicalReview(resetTaskStatuses())).toEqual(baseline)
  })

  it('全部任务完成后，AI 任务的医学审核仍是「未接入」', () => {
    let statuses: TaskStatusMap = initialTaskStatuses()
    for (const task of doctorDemoTasks) {
      statuses = driveToDone(statuses, task.id)
    }
    expect(computeSummary(doctorDemoTasks, statuses).allDone).toBe(true)
    for (const task of doctorDemoTasks.filter(t => t.kind === 'ai-review')) {
      expect(task.medicalReview).toBe('未接入')
      expect(statusOf(task.id, statuses)).toBe('done')
    }
  })
})

describe('组件使用的组合选择器', () => {
  it('visibleTasks = 筛选 + 排序，与分开调用结果一致', () => {
    const statuses = initialTaskStatuses()
    const filter = { kind: 'screening' as const, status: 'pending' as const }
    expect(visibleTasks(doctorDemoTasks, statuses, filter))
      .toEqual(sortTasks(filterTasks(doctorDemoTasks, statuses, filter), statuses))
    expect(visibleTasks(doctorDemoTasks, statuses, filter).map(t => t.id)).toEqual(['T05','T09','T13'])
  })
})
