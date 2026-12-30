import PatientTreatment from '../patient/PatientTreatment'
import { Navigate } from 'react-router-dom'
import { Empty, Panel } from '../../components/patient/PatientUi'
import { ClinicalSummary } from '../../components/workflow/Clinical'
import { natureLabels } from '../../services/breastApi'
import { useWorkflow } from '../../layouts/PatientLayout'

export default function Treatment() {
  const {
    profile,
    patientRole,
    clinician,
    eventForm,
    events,
    eventCard,
    currentPatient,
    patientBase
  } = useWorkflow()
  if (patientRole) return <PatientTreatment />
  if (currentPatient.diseaseStage === 'CLOSED')
    return <Navigate to={patientBase + 'profile'} replace />
  if (currentPatient.diseaseStage === 'STAGE_2')
    return <Navigate to={patientBase + 'stage2'} replace />
  return (
    <>
      <Panel title="第二阶段 · 按病变性质管理">
        <span className="pt-tag">{natureLabels[profile.lesion_nature]}</span>
        <h3>
          {profile.lesion_nature === 'benign'
            ? '良性观察与治疗记录'
            : profile.lesion_nature === 'malignant'
              ? '恶性肿瘤诊疗记录'
              : '等待医生明确病变性质'}
        </h3>
        <p>{profile.clinical_summary || '暂无医生复核摘要。'}</p>
        <ClinicalSummary profile={profile} />
      </Panel>
      {clinician && (
        <Panel title="医生维护诊疗记录">
          {eventForm(
            'treatment',
            '观察或治疗方案记录',
            <label>
              治疗 / 观察日期
              <input name="date" type="datetime-local" />
            </label>
          )}
        </Panel>
      )}
      <Panel title="历史诊疗记录">
        {events
          .filter((item) => item.kind === 'treatment')
          .reverse()
          .map(eventCard)}
        {!events.some((item) => item.kind === 'treatment') && (
          <Empty
            title="尚无治疗事件"
            detail="方案和治疗事件仅由授权医生录入，患者可只读查看。"
          />
        )}
      </Panel>
    </>
  )
}
