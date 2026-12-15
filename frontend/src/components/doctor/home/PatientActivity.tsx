import { activityTypeLabels, careStageLabels, doctorActivityEvents } from '../../../data/doctorHomeDemo'
import type { DoctorActivityEvent } from '../../../data/doctorHomeDemo'
import { activityIcons, stageIcons } from './doctorHomeIcons'

function ActivityRow({ event }: { event: DoctorActivityEvent }) {
  const TypeIcon = activityIcons[event.type]
  const StageIcon = stageIcons[event.stage]
  return (
    <li className="dw-home__activity-item">
      <span className="dw-home__activity-icon" aria-hidden="true"><TypeIcon size={17} /></span>
      <div className="dw-home__activity-body">
        <p className="dw-home__activity-line">
          <span className="dw-home__activity-type">{activityTypeLabels[event.type]}</span>
          <span className="dw-home__activity-patient">{event.patientId} · {event.patientAlias}</span>
        </p>
        <p className="dw-home__activity-status">{event.statusText}</p>
        <p className="dw-home__activity-meta">
          <span className="dw-home__activity-stage">
            <StageIcon size={13} aria-hidden="true" />
            {careStageLabels[event.stage]}
          </span>
          <span className="dw-home__activity-time">{event.dayLabel} {event.time}</span>
        </p>
      </div>
    </li>
  )
}

// 只读时间线，不放操作按钮，形态上与待办区明确区分（设计文档 4.7）。
// 事件文字只描述业务处理状态，不出现诊断结论，也不表示医学审核完成。
export default function PatientActivity() {
  const days = ['今天', '昨天'] as const

  return (
    <section className="dw-panel dw-home__activity" aria-labelledby="dw-home-activity-title">
      <div className="dw-home__panel-head">
        <h2 className="dw-panel-title" id="dw-home-activity-title">最近患者动态</h2>
        <span className="dw-home__panel-tag">演示事件</span>
      </div>
      {days.map(day => {
        const events = doctorActivityEvents.filter(event => event.dayLabel === day)
        if (events.length === 0) return null
        return (
          <div className="dw-home__activity-group" key={day}>
            <h3 className="dw-home__activity-day">{day}</h3>
            <ul>
              {events.map(event => <ActivityRow key={event.id} event={event} />)}
            </ul>
          </div>
        )
      })}
      <p className="dw-caption">
        动态为虚构演示事件，只反映业务处理状态，不构成诊断结果，也不代表医学审核已完成。
      </p>
    </section>
  )
}
