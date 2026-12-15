import { FolderOpen, Info } from '@phosphor-icons/react'
import { careStageFullLabels } from '../../../data/doctorHomeDemo'
import type { CareStageId } from '../../../data/doctorHomeDemo'
import type { DemoTimelineEvent } from '../../../data/patientsDemo'
import { moduleNotConnectedNotice } from '../../../data/patientsDemo'
import PatientTimeline from './PatientTimeline'

type Props = {
  stage: CareStageId
  events: readonly DemoTimelineEvent[]
}

// 三大业务标签页：模块本身尚未接入，只展示该阶段的内置演示业务记录；
// 无记录时给出真实的未接入空状态，不制造无效按钮（任务书 9.6）。
export default function PatientStageTab({ stage, events }: Props) {
  if (events.length === 0) {
    return (
      <div className="dw-pc__stage-empty">
        <span className="dw-pc__empty-icon"><FolderOpen size={32} weight="duotone" aria-hidden="true" /></span>
        <h3 className="dw-panel-title">{careStageFullLabels[stage]}</h3>
        <p className="dw-caption">{moduleNotConnectedNotice}</p>
      </div>
    )
  }
  return (
    <div className="dw-pc__stage">
      <PatientTimeline events={events} />
      <p className="dw-note">
        <Info size={18} aria-hidden="true" />
        {careStageFullLabels[stage]}模块尚未接入，以上为内置演示业务记录，只反映业务处理状态，不构成临床结论。
      </p>
    </div>
  )
}
