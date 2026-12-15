import { ArrowDown, ArrowUp, Clock, Minus, ShieldCheck, WarningCircle } from '@phosphor-icons/react'
import type { Icon } from '@phosphor-icons/react'
import {
  careStageLabels,
  demoStatusLabels,
  medicalReviewLabel,
  taskKindLabels,
  taskPriorityLabels
} from '../../../data/doctorHomeDemo'
import type { DemoTaskStatus, DoctorDemoTask, TaskPriorityId } from '../../../data/doctorHomeDemo'
import { taskActionLabel } from '../../../services/doctorHomeModel'
import { kindIcons, stageIcons, statusIcons } from './doctorHomeIcons'

// 优先级同时用图标与文字表达，不只靠颜色（任务书 5.5）。
const priorityIcons: Record<TaskPriorityId, Icon> = {
  urgent: WarningCircle,
  high: ArrowUp,
  normal: Minus,
  low: ArrowDown
}

type Props = {
  task: DoctorDemoTask
  status: DemoTaskStatus
  onAdvance: (task: DoctorDemoTask) => void
}

// 单条演示待办。只渲染，不持有状态；推进逻辑在 doctorHomeModel 中。
//
// 行结构按已批准设计文档 4.5 分三行：
//   1) 优先级 + AI 演示标记 + 任务标题
//   2) 患者编号 · 业务阶段 · 任务类别 · 医学审核标记
//   3) 时间 + 演示状态 + 操作按钮
// 医学审核标记刻意不与演示状态标签并排混排：一个是只读的灰色虚线标记，
// 一个是可推进的演示状态，视觉上必须能区分（设计文档 2.4）。
// 演示任务状态与医学审核状态是两个独立字段：medicalReview 来自冻结的数据常量，
// 本组件只读展示，任何操作都不会改变它（任务书 5.9）。
export default function DoctorTaskItem({ task, status, onAdvance }: Props) {
  const PriorityIcon = priorityIcons[task.priority]
  const StatusIcon = statusIcons[status]
  const StageIcon = stageIcons[task.stage]
  const KindIcon = kindIcons[task.kind]
  const action = taskActionLabel(status)
  const isAi = task.kind === 'ai-review'
  const titleId = `dw-home-task-${task.id}-title`

  return (
    <li className={`dw-home__task dw-home__task--${task.priority}`} data-status={status} aria-labelledby={titleId}>
      <div className="dw-home__task-headline">
        <span className="dw-home__task-priority">
          <PriorityIcon size={15} aria-hidden="true" />
          {taskPriorityLabels[task.priority]}
        </span>
        {isAi && <span className="dw-home__tag-ai">AI 演示</span>}
        <p className="dw-home__task-title" id={titleId}>{task.title}</p>
      </div>

      <p className="dw-home__task-meta">
        <span className="dw-home__task-patient">{task.patientId} · {task.patientAlias}</span>
        <span className="dw-home__task-stage">
          <StageIcon size={14} aria-hidden="true" />
          {careStageLabels[task.stage]}
        </span>
        <span className="dw-home__task-kind">
          <KindIcon size={14} aria-hidden="true" />
          {taskKindLabels[task.kind]}
        </span>
        {isAi && (
          <span className="dw-home__medical-review">
            <ShieldCheck size={14} aria-hidden="true" />
            {medicalReviewLabel}
          </span>
        )}
      </p>

      <div className="dw-home__task-foot">
        <span className="dw-home__task-due">
          <Clock size={15} aria-hidden="true" />
          {task.dueLabel}
        </span>
        <span className="dw-home__task-status">
          <StatusIcon size={15} aria-hidden="true" />
          {demoStatusLabels[status]}
        </span>
        <span className="dw-home__task-action">
          {action ? (
            <button
              type="button"
              className={status === 'pending' ? 'button button-small' : 'button button-secondary button-small'}
              onClick={() => onAdvance(task)}
            >
              {action}
            </button>
          ) : (
            <span className="dw-home__task-done-note">无需再次操作</span>
          )}
        </span>
      </div>
    </li>
  )
}
