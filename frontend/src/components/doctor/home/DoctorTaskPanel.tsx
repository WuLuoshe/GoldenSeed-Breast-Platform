import { useState } from 'react'
import type { Ref } from 'react'
import { ArrowClockwise, ArrowCounterClockwise, CaretDown, Info } from '@phosphor-icons/react'
import {
  demoStatusFilterLabels,
  meaningLayers,
  taskKindLabels,
  taskPanelNotice,
  taskSortNote
} from '../../../data/doctorHomeDemo'
import type { DemoTaskStatus, DoctorDemoTask, TaskKindId } from '../../../data/doctorHomeDemo'
import type { TaskFilter, TaskKindFilter, TaskStatusFilter, TaskStatusMap } from '../../../services/doctorHomeModel'
import { statusOf } from '../../../services/doctorHomeModel'
import DoctorTaskItem from './DoctorTaskItem'
import { kindIcons } from './doctorHomeIcons'

type Props = {
  /** 已按当前筛选与演示排序处理过的任务。 */
  tasks: readonly DoctorDemoTask[]
  statuses: TaskStatusMap
  filter: TaskFilter
  kindCounts: Record<TaskKindFilter, number>
  totalCount: number
  undoneCount: number
  announcement: string
  undoAvailable: boolean
  redoAvailable: boolean
  /** 全量任务是否存在可批量恢复的差异，不使用筛选后的 tasks 判断。 */
  resetAvailable: boolean
  /** 下一步撤销会动到什么，写进 title 与 aria-label；没有可撤销操作时为 null。 */
  undoDescription: string | null
  /** 下一步重做会动到什么；没有可重做操作时为 null。 */
  redoDescription: string | null
  onKindFilter: (kind: TaskKindFilter) => void
  onStatusFilter: (status: TaskStatusFilter) => void
  onAdvance: (task: DoctorDemoTask) => void
  onUndo: () => void
  onRedo: () => void
  onReset: () => void
  onClearFilters: () => void
  panelRef: Ref<HTMLElement>
}

const KIND_FILTERS: TaskKindFilter[] = ['all', 'ai-review', 'screening', 'followup', 'report-check']
const STATUS_FILTERS: TaskStatusFilter[] = ['all', 'pending', 'in-progress', 'done']

function kindFilterLabel(kind: TaskKindFilter): string {
  return kind === 'all' ? '全部任务' : taskKindLabels[kind as TaskKindId]
}

// 首页的操作中心：分类筛选 + 状态筛选可组合使用，行内推进演示状态，
// 并提供多级撤销与重做。所有反馈走同一个 aria-live 区域，不弹模态框。
export default function DoctorTaskPanel({
  tasks,
  statuses,
  filter,
  kindCounts,
  totalCount,
  undoneCount,
  announcement,
  undoAvailable,
  redoAvailable,
  resetAvailable,
  undoDescription,
  redoDescription,
  onKindFilter,
  onStatusFilter,
  onAdvance,
  onUndo,
  onRedo,
  onReset,
  onClearFilters,
  panelRef
}: Props) {
  const [meaningOpen, setMeaningOpen] = useState(false)
  const allDone = undoneCount === 0
  const filtered = filter.kind !== 'all' || filter.status !== 'all'

  return (
    <section className="dw-panel dw-home__tasks" aria-labelledby="dw-home-tasks-title" ref={panelRef} tabIndex={-1}>
      <div className="dw-home__tasks-head">
        <h2 className="dw-panel-title" id="dw-home-tasks-title">待办任务</h2>
        <p className="dw-home__tasks-count">
          显示 <strong>{tasks.length}</strong> 项 / 共 {totalCount} 项
        </p>
        <button
          type="button"
          className="text-button dw-home__meaning-toggle"
          aria-expanded={meaningOpen}
          aria-controls="dw-home-meaning"
          onClick={() => setMeaningOpen(open => !open)}
        >
          <Info size={17} aria-hidden="true" />
          了解三层含义
          <CaretDown size={14} aria-hidden="true" className={meaningOpen ? 'is-open' : undefined} />
        </button>
      </div>
      <p className="dw-caption">{taskPanelNotice}</p>

      <div className="dw-home__meaning" id="dw-home-meaning" hidden={!meaningOpen}>
        <ul>
          {meaningLayers.map(layer => (
            <li key={layer.layer}>
              <strong>{layer.layer}</strong>
              <span>{layer.meaning}</span>
              <em>{layer.behaviour}</em>
            </li>
          ))}
        </ul>
      </div>

      <div className="dw-home__filters">
        <div className="dw-home__filter-group" role="group" aria-label="按任务分类筛选">
          {KIND_FILTERS.map(kind => {
            const KindIcon = kind === 'all' ? null : kindIcons[kind as TaskKindId]
            const pressed = filter.kind === kind
            return (
              <button
                key={kind}
                type="button"
                className={pressed ? 'dw-home__chip is-pressed' : 'dw-home__chip'}
                aria-pressed={pressed}
                onClick={() => onKindFilter(kind)}
              >
                {KindIcon && <KindIcon size={15} aria-hidden="true" />}
                {kindFilterLabel(kind)}
                <span className="dw-home__chip-count">{kindCounts[kind]}</span>
              </button>
            )
          })}
        </div>
      </div>

      <div className="dw-home__filter-bar">
        <p className="dw-caption dw-home__sort-note">{taskSortNote}</p>
        <div className="dw-home__filter-select">
          <label className="dw-caption" htmlFor="dw-home-status-filter">处理状态</label>
          <select
            id="dw-home-status-filter"
            value={filter.status}
            onChange={event => onStatusFilter(event.target.value as DemoTaskStatus | 'all')}
          >
            {STATUS_FILTERS.map(status => (
              <option key={status} value={status}>
                {status === 'all' ? '全部状态' : demoStatusFilterLabels[status as DemoTaskStatus]}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* 常驻的 polite 区域：条件渲染会让读屏器漏掉第一条播报。 */}
      <div className="dw-home__feedback">
        <p className="dw-home__feedback-text" role="status" aria-live="polite">{announcement}</p>
        {/* 撤销与重做常驻并禁用，而不是消失：反馈条高度不跳动，焦点也不会因为按钮被移除而丢失。 */}
        <div className="dw-home__history">
          {/* 批量恢复与单步撤销职责不同，三项操作均常驻，禁用态由各自能力决定。 */}
          <button
            type="button"
            className="text-button dw-home__reset"
            onClick={onReset}
            disabled={!resetAvailable}
            title={resetAvailable ? '将全部任务恢复为初始演示状态，可整体撤销' : '当前已是初始演示状态'}
          >
            <ArrowCounterClockwise size={17} aria-hidden="true" />
            恢复演示数据
          </button>
          <button
            type="button"
            className="text-button dw-home__undo"
            onClick={onUndo}
            disabled={!undoAvailable}
            title={undoAvailable && undoDescription ? `撤销上一步：${undoDescription}` : '没有可撤销的演示操作'}
            aria-label={undoAvailable && undoDescription ? `撤销上一步：${undoDescription}` : '撤销上一步，当前没有可撤销的演示操作'}
          >
            <ArrowCounterClockwise size={17} aria-hidden="true" />
            撤销
          </button>
          <button
            type="button"
            className="text-button dw-home__redo"
            onClick={onRedo}
            disabled={!redoAvailable}
            title={redoAvailable && redoDescription ? `重做上一步：${redoDescription}` : '没有可重做的演示操作'}
            aria-label={redoAvailable && redoDescription ? `重做上一步：${redoDescription}` : '重做上一步，当前没有可重做的演示操作'}
          >
            <ArrowClockwise size={17} aria-hidden="true" />
            重做
          </button>
        </div>
      </div>

      {tasks.length > 0 ? (
        <ul className="dw-home__task-list">
          {tasks.map(task => (
            <DoctorTaskItem key={task.id} task={task} status={statusOf(task.id, statuses)} onAdvance={onAdvance} />
          ))}
        </ul>
      ) : allDone ? (
        <div className="dw-home__empty">
          <p className="dw-home__empty-title">今日演示待办已全部处理</p>
          <p className="dw-caption">
            这只是本页的演示状态，不代表医学审核完成，也没有写入任何记录。
          </p>
        </div>
      ) : (
        <div className="dw-home__empty">
          <p className="dw-home__empty-title">当前筛选下没有待办</p>
          <p className="dw-caption">
            {filtered ? '分类与状态筛选可以组合使用，试着放宽其中一个条件。' : '演示数据中没有匹配的条目。'}
          </p>
          <button type="button" className="button button-secondary button-small" onClick={onClearFilters}>
            显示全部
          </button>
        </div>
      )}
    </section>
  )
}
