import { Link } from 'react-router-dom'
import { CalendarCheck, ChatsCircle, FileText, Heartbeat, CaretRight } from '@phosphor-icons/react'
import { Panel } from '../../components/patient/PatientUi'
import { useWorkflow } from '../../layouts/PatientLayout'
import { formatDate } from '../../layouts/workflowConfig'

export default function PatientTreatment() {
  const { events, eventCard, profile, patientBase } = useWorkflow()
  const records = events.filter(item => item.kind === 'treatment').reverse()
  const plans = events.filter(item => item.kind === 'followup_plan')
  const answered = new Set(events.filter(item => item.kind === 'feedback').map(item => item.detail.related_id))
  const next = plans.filter(item => !answered.has(item.id) && item.detail.date && Date.parse(item.detail.date) >= Date.now())
    .sort((a,b) => Date.parse(a.detail.date!) - Date.parse(b.detail.date!))[0]

  return (
    <Panel title="我的治疗与复查安排" icon={<CalendarCheck />}>
      <div className="visit-strip">
        <div className="visit-art" aria-hidden="true"><CalendarCheck weight="duotone" /></div>
        <div>
          <strong>{next?.detail.date ? formatDate(next.detail.date) : '暂无后续随访日期'}</strong>
          <span>{next ? next.title : '医生下达随访计划后显示'}</span>
        </div>
        <Link to="/patient/followup">随访计划 · {plans.length} <CaretRight /></Link>
      </div>
      <details className="visit-notes">
        <summary>查看医生复核摘要</summary>
        <p>{profile.clinical_summary || '医疗团队尚未登记诊疗意见。'}</p>
      </details>
      <h3 className="visit-heading"><Heartbeat />医生记录与注意事项 · {records.length}</h3>
      {records.length ? records.map(eventCard) : <p>暂无治疗记录</p>}
      <nav className="care-links" aria-label="诊疗相关功能">
        <Link to={patientBase + 'reports'}><FileText />检查与报告<CaretRight /></Link>
        <Link to={patientBase + 'messages'}><ChatsCircle />联系医疗团队<CaretRight /></Link>
      </nav>
    </Panel>
  )
}
