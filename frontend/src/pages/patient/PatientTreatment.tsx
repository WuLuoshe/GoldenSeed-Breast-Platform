import { followupStatus } from '../../services/followupModel'
import { Link } from 'react-router-dom'
import { ArrowRight, CalendarBlank, ChatsCircle, FileText, Heartbeat, CaretDown, Stethoscope, ClipboardText } from '@phosphor-icons/react'
import { useWorkflow } from '../../layouts/PatientLayout'
import { formatDate } from '../../layouts/workflowConfig'
import '../../styles/treatment-plan.css'

function CalendarArt() {
  return (
    <svg className="plan-art" viewBox="0 0 380 200" aria-hidden="true">
      <g fill="none" stroke="#bdf8ff" strokeOpacity=".24">
        {[70, 94, 118, 142].map(r => <circle key={r} cx="231" cy="100" r={r} />)}
        <ellipse cx="231" cy="100" rx="179" ry="50" transform="rotate(-19 231 100)" />
      </g>
      <circle cx="127" cy="44" r="4" fill="#96efe8" />
      <circle cx="335" cy="155" r="5" fill="#cefaff" />
      <g transform="rotate(-9 230 100)">
        <rect x="188" y="48" width="104" height="108" rx="18" fill="#adefff" opacity=".48" />
        <rect x="176" y="54" width="106" height="102" rx="16" fill="#eaf6ff" />
        <path d="M176 84V70Q176 54 192 54H266Q282 54 282 70V84Z" fill="#95d9ff"/>
        <path d="M201 47V65M257 47V65" stroke="#fff" strokeWidth="8" strokeLinecap="round" />
        {[0,1,2,3,4,5,6,7,8,9].map(i => <rect key={i} x={191+i%4*21} y={96+Math.floor(i/4)*18} width="11" height="10" rx="3" fill={i===5?'#3474cd':'#bbd6f4'}/>)}
      </g>
      <circle cx="276" cy="136" r="29" fill="#138f96" stroke="#defafa" strokeWidth="4"/>
      <path d="M276 121V136L287 142" stroke="white" strokeWidth="4" fill="none" strokeLinecap="round"/>
    </svg>
  )
}

export default function PatientTreatment() {
  const { events, eventCard, profile, patientBase } = useWorkflow()
  const records = events.filter(item => item.kind === 'treatment').reverse()
  const { plans, next, past } = followupStatus(events)
  return (
    <section className="treatment-plan" aria-label="我的治疗与复查安排">
      <section className="plan-next">
        <CalendarArt />
        <div>
          <h3><CalendarBlank />下次随访</h3>
          <strong>{next?.scheduledAt ? formatDate(next.scheduledAt) : '暂无后续随访日期'}</strong>
          <p className="plan-description">{next?.title || '医疗团队安排后，您可以在这里查看时间。'}</p>
          <Link to="/patient/followup">查看随访计划 · {plans.length}<ArrowRight /></Link>
          {past.length > 0 && <small>有 {past.length} 项已过期的计划尚未反馈</small>}
        </div>
      </section>
      <div className="plan-body">
        <section className="plan-records">
          <h3><Heartbeat />医生记录与注意事项 <span>{records.length}</span></h3>
          {records.length ? records.map(eventCard) : (
            <div className="plan-empty"><ClipboardText weight="duotone" /><div>
              <strong>暂无治疗记录</strong>
              <p>医生登记后，治疗方案和注意事项会显示在这里。</p>
            </div></div>
          )}
          <details>
            <summary><Stethoscope />查看医生复核摘要<CaretDown /></summary>
            <p>{profile.clinical_summary || '医疗团队尚未登记诊疗意见。'}</p>
          </details>
        </section>
        <nav aria-label="诊疗相关功能">
          <Link to={patientBase + 'reports'}><FileText weight="duotone" />检查与报告<ArrowRight /></Link>
          <Link to={patientBase + 'messages'}><ChatsCircle weight="duotone" />联系医疗团队<ArrowRight /></Link>
        </nav>
      </div>
    </section>
  )
}
