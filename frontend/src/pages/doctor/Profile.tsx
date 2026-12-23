import { Link, useNavigate } from 'react-router-dom'
import { HealthProgress, Segments } from '../../components/RecordStats'
import { timelineStats } from '../../services/workspaceStats'
import { Panel } from '../../components/patient/PatientUi'
import { ClinicalForm } from '../../components/workflow/Clinical'
import TriageDecisionCard from '../../components/workflow/TriageDecisionCard'
import { useWorkflow } from '../../layouts/PatientLayout'

export default function Profile() {
  const navigate = useNavigate()
  const { data, events, patientRole,
    profile,
    session,
    clinician,
    busy,
    saveProfile,
    currentPatient,
    patientBase
  } = useWorkflow()
  const riskLabels: Record<string, string> = {
    family_history_breast_cancer: '乳腺癌家族史',
    prior_benign_biopsy: '既往良性活检',
    skin_dimpling_or_retraction: '皮肤凹陷或回缩',
    axillary_lymph_node_enlarged: '腋窝淋巴结肿大',
    hormone_therapy: '激素治疗史',
    palpable_mobile_lump: '自述可触及活动肿块'
  }
  return (
    <>
      {patientRole && <HealthProgress data={data} base={patientBase} />}
      {clinician && <div className="rs-box"><Segments title="患者事件分布" items={timelineStats(events.map(e=>e.kind))}
        choose={recordKind=>navigate(patientBase+'timeline',{state:{recordKind}})}/></div>}
      <Panel title="风险因素">
        <p>
          {Object.entries(currentPatient.risk_factors)
            .filter(([, value]) => value)
            .map(([key]) => riskLabels[key] || '其他登记项（' + key + '）')
            .join('、') || '未登记阳性风险因素'}
        </p>
      </Panel>
      {profile.patient_guidance && (
        <Panel title={session.role === 'patient' ? '医疗团队的健康建议' : profile.patient_guidance.headline}>
          <p>{profile.patient_guidance.summary}</p>
          <ul>
            {profile.patient_guidance.checklist.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </Panel>
      )}
      {!!profile.conflict_warnings?.length && (
        <Panel title="待医生复核的档案冲突">
          <ul>
            {profile.conflict_warnings.map((item) => (
              <li key={item.code}>{item.title} · {item.detail}</li>
            ))}
          </ul>
        </Panel>
      )}
      <ClinicalForm
        profile={profile}
        editable={clinician}
        busy={busy}
        onSubmit={saveProfile}
      />
      {session.role !== 'patient' && (currentPatient.diseaseStage === 'CLOSED' ? (
        <Panel title="本轮排查结束">
          <p>本轮排查已结束，可在诊疗时间线查看复核记录。</p>
        </Panel>
      ) : currentPatient.diseaseStage === 'STAGE_1' ? (
        <TriageDecisionCard />
      ) : currentPatient.diseaseStage === 'STAGE_2' && (
        <Panel title="诊断分流已完成">
          <p>当前患者已进入第二阶段，可继续查看良恶性建档视图。</p>
          <Link className="button button-secondary" to={patientBase + 'stage2'}>
            进入第二阶段建档
          </Link>
        </Panel>
      ))}
      {session.role !== 'patient' && <Panel title="病理阅片与报告提取">
        <p>
          浏览公开切片并保存人工标注，或粘贴病理报告文字核对字段。
        </p>
        <div className="pt-actions">
          <Link
            className="button button-secondary"
            to={patientBase + 'viewer'}
          >
            打开病理阅片
          </Link>
          <Link className="button button-secondary" to={patientBase + 'ocr'}>
            报告文字提取
          </Link>
        </div>
      </Panel>}
    </>
  )
}
