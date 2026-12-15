import { ArrowLeft } from '@phosphor-icons/react'
import { Link } from 'react-router-dom'
import type { DemoPatient } from '../../../data/patientsDemo'
import { patientDemoNotice } from '../../../data/patientsDemo'
import { DOCTOR_PATIENTS_PATH } from '../../../data/doctorNavMeta'
import { formatDate, formatDateTime } from '../../../services/patientCenterModel'
import { ManagementStatusBadge, PatientStageTags } from './patientBits'

// 档案顶部摘要：紧凑专业，不使用宣传式 Hero（任务书 9.1）。
export default function PatientSummaryHeader({ patient }: { patient: DemoPatient }) {
  return (
    <header className="dw-panel dw-pc__summary">
      <div className="dw-pc__summary-head">
        <div className="dw-pc__summary-id">
          <h1 className="dw-page-title">{patient.name}</h1>
          <p className="dw-pc__code">{patient.patientCode}</p>
        </div>
        <div className="dw-pc__summary-badges">
          <ManagementStatusBadge status={patient.managementStatus} />
          <PatientStageTags stages={patient.businessStages} />
          <span className="dw-demo-badge">虚构演示资料</span>
        </div>
      </div>
      <dl className="dw-pc__summary-meta">
        <div><dt>年龄 / 性别</dt><dd>{patient.age} 岁 · {patient.gender}</dd></div>
        <div><dt>负责医生</dt><dd>{patient.responsibleDoctor}</dd></div>
        <div><dt>建档时间</dt><dd>{formatDate(patient.createdAt)}</dd></div>
        <div><dt>最近活动</dt><dd>{formatDateTime(patient.lastActivityAt)}</dd></div>
      </dl>
      <div className="dw-pc__summary-foot">
        <Link className="text-button" to={DOCTOR_PATIENTS_PATH}>
          <ArrowLeft size={16} aria-hidden="true" />
          返回患者中心
        </Link>
        <p className="dw-caption">{patientDemoNotice}</p>
      </div>
    </header>
  )
}
