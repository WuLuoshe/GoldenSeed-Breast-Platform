import { ArrowLeft } from '@phosphor-icons/react'
import { Link } from 'react-router-dom'
import type { DemoPatient } from '../../../data/patientsDemo'
import { DOCTOR_PATIENTS_PATH } from '../../../data/doctorNavMeta'
import { formatDate, formatDateTime } from '../../../services/patientCenterModel'
import { ManagementStatusBadge, PatientStageTags } from './patientBits'

// 基本资料标签：只读展示演示管理资料，并提供清晰的返回入口（任务书 9.7）。
// 本轮不提供编辑：医学历史与演示管理资料的编辑边界留待后续讨论。
export default function PatientProfileTab({ patient }: { patient: DemoPatient }) {
  return (
    <div className="dw-pc__profile">
      <dl className="dw-pc__ov-list">
        <div><dt>患者姓名</dt><dd>{patient.name}</dd></div>
        <div><dt>患者编号</dt><dd>{patient.patientCode}</dd></div>
        <div><dt>年龄 / 性别</dt><dd>{patient.age} 岁 · {patient.gender}</dd></div>
        <div><dt>管理状态</dt><dd><ManagementStatusBadge status={patient.managementStatus} /></dd></div>
        <div><dt>业务阶段</dt><dd><PatientStageTags stages={patient.businessStages} /></dd></div>
        <div><dt>负责医生</dt><dd>{patient.responsibleDoctor}</dd></div>
        <div><dt>建档时间</dt><dd>{formatDate(patient.createdAt)}</dd></div>
        <div><dt>最近活动</dt><dd>{formatDateTime(patient.lastActivityAt)}</dd></div>
        <div><dt>联系手机号</dt><dd>{patient.contactPhone ?? '未填写'}（演示字段）</dd></div>
        <div><dt>管理备注</dt><dd>{patient.administrativeNote ?? '无'}</dd></div>
      </dl>
      <p className="dw-caption">以上均为虚构演示管理资料；医学历史记录不在本页维护。</p>
      <Link className="button button-secondary" to={DOCTOR_PATIENTS_PATH}>
        <ArrowLeft size={16} aria-hidden="true" />
        返回患者中心
      </Link>
    </div>
  )
}
