import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { Panel } from '../patient/PatientUi'
import { useWorkflow } from '../../layouts/PatientLayout'
import {
  breastApi,
  biradsRatings,
  diseaseStageOf,
  lesionNatureOf,
  lesionTypeLabels,
  managementStageOf
} from '../../services/breastApi'
import type { BreastProfile, LesionType } from '../../services/breastApi'

const decisions: LesionType[] = [
  'PENDING',
  'BENIGN',
  'MALIGNANT',
  'EXCLUDED'
]

const descriptions = [
  ['shape', '形状', { oval: '椭圆形', round: '圆形', irregular: '不规则' }],
  ['margin', '边缘', { circumscribed: '清晰', microlobulated: '微分叶', indistinct: '模糊', spiculated: '毛刺' }],
  ['calcification', '钙化', { none: '无', typical_benign: '典型良性', pleomorphic: '多形性', fine_linear_branching: '细线分支状' }]
] as const
const signs = [
  ['asymmetry', '不对称'], ['skin_retraction', '皮肤凹陷'],
  ['nipple_retraction', '乳头回缩'], ['lymph_node_enlarged', '淋巴结肿大']
] as const
const hints = { benign: '倾向良性', indeterminate: '不确定', suspicious: '可疑，待医生核实' }
type Hint = {
  suggestion: keyof typeof hints
  benign_prob: number
  malignant_prob: number
  simulated: boolean
  disclaimer: string
  dataset: { source: string; cbis_available: boolean; cmmd_available: boolean; note: string }
  evidence: Record<string, string[]>
  rule_hits: { rule_id: string; label: string; rationale: string }[]
}

export function triageReceptors({ er_status, pr_status, her2_status, ki67_percent }: BreastProfile) {
  return Object.fromEntries(
    Object.entries({ er_status, pr_status, her2_status, ki67_percent }).filter(
      ([, value]) => value != null && (typeof value !== 'string' || value.trim() !== '')
    )
  )
}

function TriageHint({ fill }: { fill?: (hint: Hint) => void }) {
  const { patientId, profile } = useWorkflow()
  const [hint, setHint] = useState<Hint>()
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function suggest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    const lesion: Record<string, unknown> = {}
    for (const [key, value] of values) {
      if (value !== '') lesion[key] = key === 'size_mm' ? Number(value)
        : value === 'true' ? true : value === 'false' ? false : value
    }
    setHint(undefined)
    setError('')
    setLoading(true)
    try {
      setHint(await breastApi<Hint>('/patients/' + patientId + '/breast-triage', 'POST', {
        lesion, receptors: triageReceptors(profile)
      }))
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setLoading(false)
    }
  }

  return <Panel title="AI 良恶性分流辅助提示">
    <p>使用已保存的 ER、PR、HER2 和 Ki-67。影像描述仅用于本次提示，分流评级需另行核对。</p>
    <form className="pt-form" onSubmit={suggest} onChange={() => setHint(undefined)}>
      <fieldset className="pt-form-grid" disabled={loading}>
        <label>病灶大小（mm）<input type="number" name="size_mm" min="0" max="200" step="any" /></label>
        {descriptions.map(([key, label, choices]) => <label key={key}>{label}
          <select name={key}><option value="">未提供</option>
            {Object.entries(choices).map(([value, title]) => <option key={value} value={value}>{title}</option>)}
          </select>
        </label>)}
        {signs.map(([key, label]) => <label key={key}>{label}
          <select name={key}><option value="">未提供</option><option value="true">有</option><option value="false">无</option></select>
        </label>)}
        <label>辅助分析 BI-RADS<select name="birads" defaultValue={profile.birads ?? ''}>
          <option value="">未评估</option>
          {biradsRatings.map(value => <option key={value}>{value}</option>)}
        </select></label>
      </fieldset>
      <button className="button button-secondary" disabled={loading}>{loading ? '分析中…' : '获取辅助提示'}</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {hint && <div aria-live="polite">
      <h3>{hints[hint.suggestion]}（{hint.suggestion}） · {hint.simulated ? '模拟结果' : '非模拟结果'}</h3>
      <p>良性概率 {hint.benign_prob} · 恶性概率 {hint.malignant_prob}</p>
      <p>数据来源 {hint.dataset.source} · CBIS {hint.dataset.cbis_available ? '可用' : '不可用'} · CMMD {hint.dataset.cmmd_available ? '可用' : '不可用'}。{hint.dataset.note}</p>
      {hint.rule_hits.length ? hint.rule_hits.map(hit => <p key={hit.rule_id}>{hit.label} · {hit.rationale}</p>) : <p>无命中规则</p>}
      {Object.entries(hint.evidence).map(([key, values]) => <p key={key}>{key} · {values.join('、') || '无'}</p>)}
      <p>{hint.disclaimer}</p>
      {fill && <><p>可疑和不确定均预选待定。请医生复核后手动确认分流。</p>
        <button type="button" className="button button-secondary" onClick={() => fill(hint)}>将建议填入分流选项</button></>}
    </div>}
  </Panel>
}

export default function TriageDecisionCard() {
  const { patientId, profile, session } = useWorkflow()
  return <DecisionForm key={[patientId, profile.updated_at, session.role].join('/')} />
}

function DecisionForm() {
  const summary = useRef<HTMLTextAreaElement>(null)
  const { patientRole } = useWorkflow()
  const {
    currentPatient,
    profile,
    patientId,
    patientBase,
    clinician,
    busy,
    updateProfile,
    act
  } = useWorkflow()
  const navigate = useNavigate()
  const [decision, setDecision] = useState<LesionType>(
    currentPatient.lesionType
  )

  useEffect(() => {
    setDecision(currentPatient.lesionType)
  }, [patientId, currentPatient.lesionType])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const values = Object.fromEntries(new FormData(form))
    if (String(values.clinical_summary).length > 1000) {
      window.alert('分流说明超过 1000 字，请精简后确认。')
      return
    }
    const payload = {
      lesion_nature: lesionNatureOf(decision),
      management_stage: managementStageOf(decision),
      birads: values.birads || null,
      er_status: values.er_status || null,
      er_percent:
        values.er_percent === '' || values.er_percent == null
          ? null
          : Number(values.er_percent),
      pr_status: values.pr_status || null,
      pr_percent:
        values.pr_percent === '' || values.pr_percent == null
          ? null
          : Number(values.pr_percent),
      her2_status: values.her2_status || null,
      ki67_percent:
        values.ki67_percent === '' || values.ki67_percent == null
          ? null
          : Number(values.ki67_percent),
      molecular_subtype: profile.molecular_subtype,
      pcr_response: profile.pcr_response,
      recurrence_risk_score: profile.recurrence_risk_score,
      recurrence_risk_level: profile.recurrence_risk_level,
      clinical_summary: String(values.clinical_summary || '').trim()
    }
    let nextStage = ''
    const saved = await act(
      async () => {
        nextStage = diseaseStageOf(await updateProfile(payload))
      },
      '分流已确认，患者档案与阶段已更新'
    )
    if (saved === 'synced' && nextStage === 'STAGE_2')
      navigate(patientBase + 'stage2')
  }

  if (!clinician)
    return (
      <>{!patientRole && <TriageHint />}<Panel title="诊断分流">
        <p>分流结论仅由授权医生确认。当前身份只读。</p>
        <p>
          当前病变性质：{lesionTypeLabels[currentPatient.lesionType]} ·{' '}
          {diseaseStageOf(profile) === 'STAGE_1'
            ? '第一阶段：检查与诊断'
            : '已完成分流'}
        </p>
      </Panel></>
    )

  return (
    <>
    <TriageHint fill={hint => {
      setDecision(hint.suggestion === 'benign' ? 'BENIGN' : 'PENDING')
      const line = 'AI 辅助提示（' + (hint.simulated ? '模拟，' : '') + '待复核）' + hints[hint.suggestion]
      const box = summary.current
      if (box && !box.value.includes(line)) {
        box.value = [box.value, line].filter(Boolean).join('\n')
        box.focus()
      }
    }} />
    <Panel title="诊断分流操作台 · 医生复核">
      <p>
        录入核心免疫组化指标并确认病变性质。选择良性或恶性后，系统会进入第二阶段建档。
      </p>
      <form className="pt-form" key={profile.updated_at || patientId} onSubmit={submit}>
        <div className="pt-form-grid">
          <label>
            ER 状态
            <select name="er_status" defaultValue={profile.er_status || ''}>
              <option value="">未登记</option>
              <option value="positive">阳性</option>
              <option value="negative">阴性</option>
              <option value="unknown">未知</option>
            </select>
          </label>
          <label>
            ER 阳性比例（%）
            <input
              name="er_percent"
              type="number"
              min={0}
              max={100}
              defaultValue={profile.er_percent ?? ''}
            />
          </label>
          <label>
            PR 状态
            <select name="pr_status" defaultValue={profile.pr_status || ''}>
              <option value="">未登记</option>
              <option value="positive">阳性</option>
              <option value="negative">阴性</option>
              <option value="unknown">未知</option>
            </select>
          </label>
          <label>
            PR 阳性比例（%）
            <input
              name="pr_percent"
              type="number"
              min={0}
              max={100}
              defaultValue={profile.pr_percent ?? ''}
            />
          </label>
          <label>
            HER2
            <select
              name="her2_status"
              defaultValue={profile.her2_status || ''}
            >
              <option value="">未登记</option>
              {['0', '1+', '2+', '3+', 'positive', 'negative', 'equivocal', 'unknown'].map(
                (value) => (
                  <option value={value} key={value}>
                    {value}
                  </option>
                )
              )}
            </select>
          </label>
          <label>
            Ki-67（%）
            <input
              name="ki67_percent"
              type="number"
              min={0}
              max={100}
              defaultValue={profile.ki67_percent ?? ''}
            />
          </label>
          <label>
            BI-RADS 评级
            <select
              name="birads"
              defaultValue={profile.birads ?? ''}
            >
              <option value="">未评估</option>
              {biradsRatings.map(
                (value) => (
                  <option value={value} key={value}>
                    {value}
                  </option>
                )
              )}
            </select>
          </label>
        </div>
        <fieldset>
          <legend>病变性质</legend>
          <div className="pt-actions">
            {decisions.map((value) => (
              <label key={value}>
                <input
                  type="radio"
                  name="decision"
                  value={value}
                  checked={decision === value}
                  onChange={() => setDecision(value)}
                />
                {lesionTypeLabels[value]}
              </label>
            ))}
          </div>
        </fieldset>
        <label>
          分流说明
          <textarea
            ref={summary}
            name="clinical_summary"
            maxLength={1000}
            defaultValue={profile.clinical_summary}
            placeholder="记录本次复核依据，例如影像与病理结果"
          />
        </label>
        <button className="button" disabled={busy}>
          {busy ? '正在确认…' : '确认分流'}
        </button>
        <p className="pt-caption">
          BI-RADS 评级随医生复核记录保存，保存后可在临床档案中查看。
        </p>
      </form>
    </Panel>
    </>
  )
}
