import { Brain, Heartbeat, Scan, Users } from '@phosphor-icons/react'
import type { Icon } from '@phosphor-icons/react'
import { aiStatNote, statCaliberNote } from '../../../data/doctorHomeDemo'
import type { TaskKindId } from '../../../data/doctorHomeDemo'
import type { DoctorHomeStats } from '../../../services/doctorHomeModel'

type Props = {
  stats: DoctorHomeStats
  // 点击后三格时切换待办筛选并把焦点移到任务列表（真实操作，不是装饰）。
  onSelectKind: (kind: TaskKindId) => void
}

type Cell = {
  key: string
  label: string
  value: number
  icon: Icon
  note: string
  kind?: TaskKindId
}

// 统计带：一个面板内四格、竖线分隔、统一高度，不做四张相同的营销卡片。
// 管理患者总数是固定虚构值且不参与联动，因此不可点击；
// 后三格由 14 条演示待办实时计算（未完成 = 待处理 + 处理中），点击可筛选任务列表。
export default function DoctorStats({ stats, onSelectKind }: Props) {
  const cells: Cell[] = [
    { key: 'patients', label: '管理患者', value: stats.managedPatients, icon: Users, note: '固定虚构演示值' },
    { key: 'screening', label: '筛查待办', value: stats.screening, icon: Scan, note: '演示待办口径', kind: 'screening' },
    { key: 'ai-review', label: 'AI 分析跟进', value: stats.aiReview, icon: Brain, note: aiStatNote, kind: 'ai-review' },
    { key: 'followup', label: '康复随访', value: stats.followup, icon: Heartbeat, note: '演示待办口径', kind: 'followup' }
  ]

  return (
    <section className="dw-panel dw-home__stats" aria-labelledby="dw-home-stats-title">
      <h2 className="dw-sr-only" id="dw-home-stats-title">核心统计</h2>
      <div className="dw-home__stat-grid">
        {cells.map(cell => {
          const CellIcon = cell.icon
          const body = (
            <>
              <span className="dw-home__stat-icon" aria-hidden="true"><CellIcon size={18} /></span>
              <span className="dw-home__stat-value">{cell.value}</span>
              <span className="dw-home__stat-label">{cell.label}</span>
              <span className="dw-home__stat-note">{cell.note}</span>
            </>
          )
          return cell.kind ? (
            <div className="dw-home__stat-cell" key={cell.key}>
              <button
                type="button"
                className="dw-home__stat-button"
                onClick={() => onSelectKind(cell.kind as TaskKindId)}
                aria-label={`${cell.label} ${cell.value} 项，筛选待办任务列表`}
              >
                {body}
              </button>
            </div>
          ) : (
            <div className="dw-home__stat-cell dw-home__stat-cell--static" key={cell.key}>
              {body}
            </div>
          )
        })}
      </div>
      <p className="dw-caption dw-home__stat-caliber">{statCaliberNote}</p>
    </section>
  )
}
