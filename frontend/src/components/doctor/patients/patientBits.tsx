import { Archive, CheckCircle, PhoneCall } from '@phosphor-icons/react'
import type { Icon } from '@phosphor-icons/react'
import { careStageLabels } from '../../../data/doctorHomeDemo'
import type { CareStageId } from '../../../data/doctorHomeDemo'
import { managementStatusLabels } from '../../../data/patientsDemo'
import type { ManagementStatusId } from '../../../data/patientsDemo'
import { stageIcons } from '../home/doctorHomeIcons'

// 患者中心与档案共用的两个小展示件：阶段标签与管理状态标记。
// 状态始终「文字 + 图标」双重表达，不只依赖颜色（任务书 6.6）。

const statusIcons: Record<ManagementStatusId, Icon> = {
  active: CheckCircle,
  'contact-pending': PhoneCall,
  archived: Archive
}

export function PatientStageTags({ stages }: { stages: readonly CareStageId[] }) {
  if (stages.length === 0) return <span className="dw-pc__muted">未选择阶段</span>
  return (
    <span className="dw-pc__tags">
      {stages.map(stage => {
        const StageIcon = stageIcons[stage]
        return (
          <span className="dw-pc__tag" key={stage}>
            <StageIcon size={13} aria-hidden="true" />
            {careStageLabels[stage]}
          </span>
        )
      })}
    </span>
  )
}

export function ManagementStatusBadge({ status }: { status: ManagementStatusId }) {
  const StatusIcon = statusIcons[status]
  return (
    <span className={`dw-pc__status dw-pc__status--${status}`}>
      <StatusIcon size={14} aria-hidden="true" />
      {managementStatusLabels[status]}
    </span>
  )
}
