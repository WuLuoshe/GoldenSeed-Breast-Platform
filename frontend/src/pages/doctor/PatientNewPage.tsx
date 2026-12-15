import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeft, CheckCircle, UserPlus } from '@phosphor-icons/react'
import PatientForm from '../../components/doctor/patients/PatientForm'
import { DOCTOR_PATIENTS_PATH, doctorPatientRecordPath } from '../../data/doctorNavMeta'
import { demoDoctors, patientDemoNotice } from '../../data/patientsDemo'
import type { DemoPatient } from '../../data/patientsDemo'
import { nextPatientCode } from '../../services/patientCenterModel'
import { patientStore, usePatientStore } from '../../services/patientStore'
import '../../styles/patient-center.css'

// 新增患者建档：独立页面、统一工作台布局（任务书 7）。
// 创建成功后给出明确反馈，并保证目录、统计、搜索与档案立即可见。
export default function PatientNewPage() {
  const { patients } = usePatientStore()
  const [created, setCreated] = useState<DemoPatient | null>(null)
  const nextCode = useMemo(() => nextPatientCode(patients), [patients])

  return (
    <div className="dw-pc">
      <header className="dw-pc__head">
        <div>
          <h1 className="dw-page-title">新增患者</h1>
          <p className="dw-caption">{patientDemoNotice}</p>
        </div>
        <Link className="button button-secondary" to={DOCTOR_PATIENTS_PATH}>
          <ArrowLeft size={16} aria-hidden="true" />
          返回患者中心
        </Link>
      </header>

      {created ? (
        <section className="dw-panel dw-pc__success" aria-labelledby="dw-pc-success-title">
          <span className="dw-pc__success-icon"><CheckCircle size={34} weight="duotone" aria-hidden="true" /></span>
          <h2 className="dw-panel-title" id="dw-pc-success-title">建档成功（演示）</h2>
          <p className="dw-pc__success-line">
            {created.name}（{created.patientCode}）已进入患者目录，统计与搜索已同步更新。
          </p>
          {created.contactPhone && (
            <p className="dw-caption">手机号仅保存为演示字段；本原型未发送短信，也未创建真实账号。</p>
          )}
          <div className="dw-pc__form-actions">
            <Link className="button" to={doctorPatientRecordPath(created.id)}>查看患者档案 <UserPlus size={16} aria-hidden="true" /></Link>
            <Link className="button button-secondary" to={DOCTOR_PATIENTS_PATH}>返回患者中心</Link>
            <button type="button" className="text-button" onClick={() => setCreated(null)}>继续新增一位</button>
          </div>
        </section>
      ) : (
        <PatientForm doctors={demoDoctors} nextCode={nextCode} onSubmit={draft => setCreated(patientStore.addPatient(draft))} />
      )}
    </div>
  )
}
