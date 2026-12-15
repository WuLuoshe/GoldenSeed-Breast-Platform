import { useCallback, useMemo, useRef, useState } from 'react'
import OverviewHeader from './home/OverviewHeader'
import DoctorStats from './home/DoctorStats'
import DoctorTaskPanel from './home/DoctorTaskPanel'
import PatientActivity from './home/PatientActivity'
import RecentPatients from './home/RecentPatients'
import PatientDistribution from './home/PatientDistribution'
import BusinessEntryPanel from './home/BusinessEntryPanel'
import { doctorDemoTasks } from '../../data/doctorHomeDemo'
import type { DoctorDemoTask, TaskKindId } from '../../data/doctorHomeDemo'
import {
  advanceTask,
  announceDone,
  announceFilter,
  announceRedoEntry,
  announceReset,
  announceStart,
  announceUndoEntry,
  canRedo,
  canUndo,
  computeStats,
  computeSummary,
  countByKind,
  describeEntry,
  initialHistory,
  nextRedoEntry,
  nextUndoEntry,
  redoStep,
  resetAsTransaction,
  statusOf,
  undoStep,
  visibleTasks
} from '../../services/doctorHomeModel'
import type { TaskFilter, TaskHistory, TaskKindFilter, TaskStatusFilter } from '../../services/doctorHomeModel'
import '../../styles/doctor-home.css'

// 医生工作台首页（第二批）。替换第一批的临时占位组件，保持默认导出、无 props。
//
// 本组件只负责组合与持有页面状态；数据在 data/doctorHomeDemo.ts，
// 筛选/排序/统计/状态推进/多级撤销与重做等纯逻辑在 services/doctorHomeModel.ts。
// 不接入后端、不调用 API，任务状态只存在于本页 React 状态中，刷新即恢复初始演示值。
export default function DoctorHome() {
  const [history, setHistory] = useState<TaskHistory>(() => initialHistory())
  // ref 镜像最新历史：快速连点时 React 还没重渲染，直接读 state 会拿到同一个旧值，
  // 后一次计算覆盖前一次，表现为「点了没反应」或状态错乱（任务单 FE-02 第 10 条）。
  const historyRef = useRef(history)
  historyRef.current = history
  const [filter, setFilter] = useState<TaskFilter>({ kind: 'all', status: 'all' })
  const [announcement, setAnnouncement] = useState('')
  const taskPanelRef = useRef<HTMLElement>(null)

  const statuses = history.statuses
  // 批量重置能力取决于全量状态差异，与当前筛选、撤销栈是否为空无关。
  const resetAvailable = doctorDemoTasks.some(task => statusOf(task.id, statuses) !== task.initialStatus)
  const kindCounts = useMemo(() => countByKind(), [])
  const stats = useMemo(() => computeStats(doctorDemoTasks, statuses), [statuses])
  const summary = useMemo(() => computeSummary(doctorDemoTasks, statuses), [statuses])
  const tasks = useMemo(() => visibleTasks(doctorDemoTasks, statuses, filter), [statuses, filter])

  const commit = useCallback((next: TaskHistory) => {
    historyRef.current = next
    setHistory(next)
  }, [])

  // 单步推进演示状态：待处理 → 处理中 → 已处理（演示）。
  // 只改这一层，医学审核状态是数据文件里的冻结常量，这里不触碰（任务书 5.9）。
  const advance = useCallback((task: DoctorDemoTask) => {
    const next = advanceTask(historyRef.current, task.id)
    if (!next) return
    commit(next)
    const change = nextUndoEntry(next)?.changes[0]
    if (change) setAnnouncement(change.to === 'in-progress' ? announceStart(task) : announceDone(task))
  }, [commit])

  // 多级撤销：最多连续撤销 HISTORY_LIMIT 步，撤销后统计随状态表一起恢复。
  const undo = useCallback(() => {
    const next = undoStep(historyRef.current)
    if (!next) return
    commit(next)
    // 刚被撤销的记录现在位于重做栈顶。
    const entry = nextRedoEntry(next)
    if (entry) setAnnouncement(announceUndoEntry(entry))
  }, [commit])

  // 连续重做；重做栈会在下一次新操作时被清空（在 commitEntry 里处理）。
  const redo = useCallback(() => {
    const next = redoStep(historyRef.current)
    if (!next) return
    commit(next)
    const entry = nextUndoEntry(next)
    if (entry) setAnnouncement(announceRedoEntry(entry))
  }, [commit])

  // 「恢复演示数据」是一条批量事务：一次撤销即可还原整批。
  const reset = useCallback(() => {
    const next = resetAsTransaction(historyRef.current)
    if (next) commit(next)
    setAnnouncement(announceReset(doctorDemoTasks.length))
  }, [commit])

  const applyFilter = useCallback((next: TaskFilter) => {
    setFilter(next)
    const result = visibleTasks(doctorDemoTasks, statuses, next)
    setAnnouncement(announceFilter(result.length, doctorDemoTasks.length))
  }, [statuses])

  const onKindFilter = useCallback((kind: TaskKindFilter) => {
    applyFilter({ kind, status: filter.status })
  }, [applyFilter, filter.status])

  const onStatusFilter = useCallback((status: TaskStatusFilter) => {
    applyFilter({ kind: filter.kind, status })
  }, [applyFilter, filter.kind])

  const onClearFilters = useCallback(() => {
    applyFilter({ kind: 'all', status: 'all' })
  }, [applyFilter])

  // 点击统计格：把待办筛选切到对应类型并把焦点移到任务面板（真实操作，不是装饰）。
  const onSelectKind = useCallback((kind: TaskKindId) => {
    applyFilter({ kind, status: 'all' })
    requestAnimationFrame(() => taskPanelRef.current?.focus({ preventScroll: false }))
  }, [applyFilter])

  return (
    <div className="dw-home">
      <OverviewHeader summary={summary} />
      <DoctorStats stats={stats} onSelectKind={onSelectKind} />

      <div className="dw-home__body">
        <div className="dw-home__main">
          <DoctorTaskPanel
            tasks={tasks}
            statuses={statuses}
            filter={filter}
            kindCounts={kindCounts}
            totalCount={doctorDemoTasks.length}
            undoneCount={summary.total}
            announcement={announcement}
          undoAvailable={canUndo(history)}
          redoAvailable={canRedo(history)}
            resetAvailable={resetAvailable}
          undoDescription={describeEntry(nextUndoEntry(history))}
          redoDescription={describeEntry(nextRedoEntry(history))}
            onKindFilter={onKindFilter}
            onStatusFilter={onStatusFilter}
            onAdvance={advance}
            onUndo={undo}
          onRedo={redo}
            onReset={reset}
            onClearFilters={onClearFilters}
            panelRef={taskPanelRef}
          />
          {/* 最近访问患者跟在待办任务之后：它是医生处理完待办后最自然的下一个动作，
              放在主栏也补上了任务列表结束后的整块空白（FE-03）。 */}
          <RecentPatients />
        </div>

        <div className="dw-home__aside">
          <PatientActivity />
          <PatientDistribution />
          <BusinessEntryPanel />
        </div>
      </div>
    </div>
  )
}
