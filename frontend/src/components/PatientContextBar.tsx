import PatientArt from './patient/PatientArt'
import { useLocation, useNavigate } from 'react-router-dom'
import CareWave from './workflow/CareWave'
import { Heartbeat, User } from '@phosphor-icons/react'
import { patientCareStage } from '../services/patientPresentation'
import { natureLabels, stageLabels } from '../services/breastApi'
import type { BreastCase, BreastProfile } from '../services/breastApi'
import {
  patientDisplayName,
  sexLabels
} from '../layouts/workflowConfig'

type PatientSummary = {
  id: string
  age: number
  sex: string
  name?: string | null
  attending_doctor?: string | null
}

export default function PatientContextBar({
  currentPatient,
  profile,
  patients,
  disabled = false,
  patientRole = false
}: {
  currentPatient: PatientSummary | BreastCase | null
  profile?: BreastProfile | null
  patients: BreastCase[]
  disabled?: boolean
  patientRole?: boolean
}) {
  const location = useLocation()
  const navigate = useNavigate()
  const topic = location.pathname.split('/').filter(Boolean).at(-1) || ''
  const currentId = currentPatient?.id || ''
  const nature = profile?.lesion_nature || 'pending'
  const stage = profile?.management_stage

  function switchPatient(nextId: string) {
    if (!nextId || nextId === currentId) return
    const segments = location.pathname.split('/')
    const index = segments.lastIndexOf('patient')
    if (index < 0 || !segments[index + 1]) return
    segments[index + 1] = nextId
    navigate(segments.join('/') + location.search + location.hash)
  }

  return (
    <section
      className={`bw-case-bar bw-case-bar--${patientRole ? 'personal' : nature}`}
      aria-label="当前患者档案"
    >
      <CareWave />
      {patientRole && ['profile', 'screening', 'reports', 'timeline', 'appointments', 'messages', 'education', 'notifications', 'account'].includes(topic) && <PatientArt topic={topic} />}
      <div className="bw-case-main">
        <span className="bw-case-avatar" aria-hidden="true">
          <User size={27} weight="duotone" />
        </span>
        <div className="bw-case-copy">
          <span className="pt-eyebrow">{patientRole ? '我的健康档案 · MY HEALTH RECORD' : '当前患者 · CURRENT PATIENT'}</span>
          <h2>
            {currentPatient
              ? patientDisplayName(currentPatient)
              : '未选择患者'}
          </h2>
          <div className="bw-case-meta">
            <span>{sexLabels[currentPatient?.sex || ''] || '性别未说明'}</span>
            <span>{currentPatient?.age ?? '—'} 岁</span>
            <span>
              主治医生：{currentPatient?.attending_doctor || '未登记'}
            </span>
          </div>
        </div>
      </div>
      <div className="bw-case-side">
        <div className="bw-case-statuses" aria-label="患者诊疗状态">
          {!patientRole && <span className={`bw-status bw-status--${nature}`}>
            {natureLabels[nature]}
          </span>}
          {stage && <span className="bw-stage-tag"><Heartbeat size={18} aria-hidden="true" />{patientRole && profile ? patientCareStage(profile) : stageLabels[stage]}</span>}
        </div>
        {!patientRole && <label>
          <span>切换患者</span>
          <select
            aria-label="切换当前患者"
            value={currentId}
            disabled={disabled || patients.length <= 1}
            onChange={(event) => switchPatient(event.target.value)}
          >
            {patients.length === 0 && <option value="">暂无可选患者</option>}
            {patients.map((item) => (
              <option value={item.id} key={item.id}>
                {patientDisplayName(item)} · {item.age} 岁 ·{' '}
                {natureLabels[item.profile.lesion_nature]} ·{' '}
                {item.id.slice(0, 8)}
              </option>
            ))}
          </select>
        </label>}
      </div>
    </section>
  )
}
