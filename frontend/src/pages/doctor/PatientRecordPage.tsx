import { useEffect, useMemo, useRef, useState } from 'react'
import type { KeyboardEvent as ReactKeyboardEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { FolderOpen } from '@phosphor-icons/react'
import PatientOverviewTab from '../../components/doctor/patients/PatientOverviewTab'
import PatientProfileTab from '../../components/doctor/patients/PatientProfileTab'
import PatientStageTab from '../../components/doctor/patients/PatientStageTab'
import PatientSummaryHeader from '../../components/doctor/patients/PatientSummaryHeader'
import PatientTimeline from '../../components/doctor/patients/PatientTimeline'
import { DOCTOR_PATIENTS_PATH } from '../../data/doctorNavMeta'
import type { CareStageId } from '../../data/doctorHomeDemo'
import { patientStore, usePatientStore } from '../../services/patientStore'
import { timelineForPatient } from '../../services/patientCenterModel'
import '../../styles/patient-center.css'

type TabId = 'overview' | 'timeline' | CareStageId | 'profile'

const tabs: { id: TabId; label: string }[] = [
  { id: 'overview', label: '档案概览' },
  { id: 'timeline', label: '全周期时间轴' },
  { id: 'pre', label: '检查与诊断评估' },
  { id: 'on', label: '按病变性质管理' },
  { id: 'post', label: '癌后康复随访' },
  { id: 'profile', label: '基本资料' }
]

// 独立患者档案（第三批 P3）：顶部摘要 + 六个标签页 + 全周期时间轴。
// 打开档案即向共享 store 记录一次最近访问（同一患者只保留一次并置顶）。
export default function PatientRecordPage() {
  const { patientId } = useParams()
  const { patients } = usePatientStore()
  const [tab, setTab] = useState<TabId>('overview')
  const visitedRef = useRef<string | null>(null)

  const patient = patients.find(item => item.id === patientId)

  useEffect(() => {
    if (!patient || visitedRef.current === patient.id) return
    visitedRef.current = patient.id
    patientStore.recordVisit(patient.id)
  }, [patient])

  const events = useMemo(
    () => (patient ? timelineForPatient(patientStore.getTimeline(), patient.id) : []),
    [patient]
  )

  function onTabKeyDown(event: ReactKeyboardEvent<HTMLDivElement>) {
    const index = tabs.findIndex(item => item.id === tab)
    let next: number | null = null
    if (event.key === 'ArrowRight') next = (index + 1) % tabs.length
    else if (event.key === 'ArrowLeft') next = (index - 1 + tabs.length) % tabs.length
    else if (event.key === 'Home') next = 0
    else if (event.key === 'End') next = tabs.length - 1
    if (next === null) return
    event.preventDefault()
    setTab(tabs[next].id)
    requestAnimationFrame(() => document.getElementById(`dw-pc-tab-${tabs[next].id}`)?.focus())
  }

  if (!patient) {
    return (
      <section className="dw-panel dw-pc__empty" aria-label="患者档案">
        <span className="dw-pc__empty-icon"><FolderOpen size={34} weight="duotone" aria-hidden="true" /></span>
        <h1 className="dw-page-title">未找到该患者档案</h1>
        <p className="dw-caption">编号 {patientId ?? ''} 不在当前演示目录中，可能从未创建或仅存在于其他演示会话。</p>
        <Link className="button" to={DOCTOR_PATIENTS_PATH}>返回患者中心</Link>
      </section>
    )
  }

  return (
    <div className="dw-pc">
      <PatientSummaryHeader patient={patient} />
      <div className="dw-pc__tabs" role="tablist" aria-label="患者档案标签" onKeyDown={onTabKeyDown}>
        {tabs.map(item => (
          <button
            type="button"
            role="tab"
            id={`dw-pc-tab-${item.id}`}
            key={item.id}
            className="dw-pc__tab"
            aria-selected={tab === item.id}
            aria-controls={`dw-pc-panel-${item.id}`}
            tabIndex={tab === item.id ? 0 : -1}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>
      <div
        className="dw-panel dw-pc__tab-panel"
        role="tabpanel"
        id={`dw-pc-panel-${tab}`}
        aria-labelledby={`dw-pc-tab-${tab}`}
        tabIndex={0}
      >
        {tab === 'overview' && <PatientOverviewTab patient={patient} events={events} />}
        {tab === 'timeline' && (events.length > 0 ? <PatientTimeline events={events} /> : <p className="dw-caption">该患者暂无时间轴记录。</p>)}
        {(tab === 'pre' || tab === 'on' || tab === 'post') && (
          <PatientStageTab stage={tab} events={events.filter(event => event.businessStage === tab)} />
        )}
        {tab === 'profile' && <PatientProfileTab patient={patient} />}
      </div>
    </div>
  )
}
