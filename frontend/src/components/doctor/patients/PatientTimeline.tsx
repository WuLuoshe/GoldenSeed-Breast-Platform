import { careStageLabels } from '../../../data/doctorHomeDemo'
import type { DemoTimelineEvent } from '../../../data/patientsDemo'
import { patientMedicalReviewLabel, timelineEventTypeLabels, timelineProcessingLabels } from '../../../data/patientsDemo'
import { formatDateTime } from '../../../services/patientCenterModel'

// 全周期历史时间轴：按实际发生时间倒序（排序在 model 中完成），
// 不强制患者依次经过三个阶段；AI 分析事件单独挂「医学审核：未接入」标记。
export default function PatientTimeline({ events }: { events: readonly DemoTimelineEvent[] }) {
  return (
    <ol className="dw-pc__timeline">
      {events.map(event => (
        <li className="dw-pc__timeline-item" key={event.id}>
          <span className="dw-pc__timeline-dot" aria-hidden="true" />
          <div className="dw-pc__timeline-body">
            <p className="dw-pc__timeline-title">{event.title}</p>
            <p className="dw-pc__timeline-meta">
              <span>{formatDateTime(event.occurredAt)}</span>
              <span className="dw-pc__tag">{careStageLabels[event.businessStage]}</span>
              <span className="dw-pc__tag">{timelineEventTypeLabels[event.eventType]}</span>
              <span className={`dw-pc__proc dw-pc__proc--${event.processingStatus}`}>{timelineProcessingLabels[event.processingStatus]}</span>
            </p>
            <p className="dw-pc__timeline-desc">{event.description}</p>
            <p className="dw-pc__timeline-foot">
              <span>来源：{event.source}</span>
              {event.medicalReview && <span className="dw-pc__review">{patientMedicalReviewLabel}</span>}
            </p>
          </div>
        </li>
      ))}
    </ol>
  )
}
