import type { FormEvent } from 'react'
import { Panel } from '../patient/PatientUi'
import { natureLabels, stageLabels } from '../../services/breastApi'
import type { BreastProfile } from '../../services/breastApi'

export function ClinicalSummary({ profile }: { profile: BreastProfile }) {
  const markers = [
    { name: 'ER 阳性比例', value: profile.er_percent, status: profile.er_status },
    { name: 'PR 阳性比例', value: profile.pr_percent, status: profile.pr_status },
    { name: 'Ki-67', value: profile.ki67_percent, status: null }
  ]
  const fields = [
    ['BI-RADS', profile.birads], ['HER2', profile.her2_status],
    ['分子分型', profile.molecular_subtype], ['pCR 疗效', profile.pcr_response],
    ['静态复发风险提示', profile.recurrence_risk_level], ['静态提示数值', profile.recurrence_risk_score]
  ] as const
  return (
    <div className="marker-board">
      <div className="marker-charts">
        {markers.map(({ name, value, status }) => (
          <figure key={name}>
            <div className="marker-ring">
              {value != null && (
                <svg viewBox="0 0 100 100" aria-hidden="true">
                  <circle cx="50" cy="50" r="44" opacity=".13" />
                  <circle cx="50" cy="50" r="44" pathLength="100" strokeDasharray={value + ' 100'} />
                </svg>
              )}
              <strong>{value == null ? '未登记' : value + '%'}</strong>
            </div>
            <figcaption>{name}{name !== 'Ki-67' && <span>{display(status)}</span>}</figcaption>
          </figure>
        ))}
      </div>
      <dl className="marker-fields">
        {fields.map(([label, value]) => (
          <div key={label}><dt>{label}</dt><dd>{display(value)}</dd></div>
        ))}
      </dl>
    </div>
  )
}

const labels: Record<string, string> = {
  positive: '阳性', negative: '阴性', unknown: '未知', low: '低', medium: '中', high: '高',
  pending: '待评估', not_applicable: '不适用', equivocal: '待进一步确认', non_pCR: 'non-pCR'
}

function display(value: string | number | null) {
  return value == null ? '未登记' : labels[String(value)] ?? String(value)
}

export function ClinicalForm({
  profile,
  editable,
  busy,
  onSubmit
}: {
  profile: BreastProfile
  editable: boolean
  busy: boolean
  onSubmit: (event: FormEvent<HTMLFormElement>) => void
}) {
  return (
    <Panel title="乳腺临床档案 · 医生复核">
      <p className="pt-caption">
        {editable
          ? '保存后，患者可查看更新。'
          : '只读 · 由医生维护'}
      </p>
      <ClinicalSummary profile={profile} />
      {editable && (
        <form className="pt-form" key={profile.updated_at || profile.patient_id} onSubmit={onSubmit}>
          <div className="pt-form-grid">
            <label>
              病变性质
              <select name="lesion_nature" defaultValue={profile.lesion_nature}>
                {Object.entries(natureLabels).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              管理阶段
              <select
                name="management_stage"
                defaultValue={profile.management_stage}
              >
                {Object.entries(stageLabels).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            {(['er_status', 'pr_status'] as const).map((key) => (
              <label key={key}>
                {key === 'er_status' ? 'ER 状态' : 'PR 状态'}
                <select name={key} defaultValue={profile[key] || ''}>
                  <option value="">未登记</option>
                  <option value="positive">阳性</option>
                  <option value="negative">阴性</option>
                  <option value="unknown">未知</option>
                </select>
              </label>
            ))}
            {(
              [
                'er_percent',
                'pr_percent',
                'ki67_percent',
                'recurrence_risk_score'
              ] as const
            ).map((key, index) => (
              <label key={key}>
                {
                  [
                    'ER 比例（%）',
                    'PR 比例（%）',
                    'Ki-67（%）',
                    '静态复发风险值（0–1）'
                  ][index]
                }
                <input
                  name={key}
                  type="number"
                  min={0}
                  max={key === 'recurrence_risk_score' ? 1 : 100}
                  step="any"
                  defaultValue={profile[key] ?? ''}
                />
              </label>
            ))}
            <label>
              HER2
              <select
                name="her2_status"
                defaultValue={profile.her2_status || ''}
              >
                <option value="">未登记</option>
                {[
                  '0',
                  '1+',
                  '2+',
                  '3+',
                  'positive',
                  'negative',
                  'equivocal',
                  'unknown'
                ].map((value) => (
                  <option key={value}>{value}</option>
                ))}
              </select>
            </label>
            <label>
              分子分型
              <input
                name="molecular_subtype"
                maxLength={32}
                defaultValue={profile.molecular_subtype || ''}
              />
            </label>
            <label>
              pCR 疗效
              <select name="pcr_response" defaultValue={profile.pcr_response}>
                {['not_applicable', 'pending', 'pCR', 'non_pCR'].map(
                  (value) => (
                    <option key={value}>{value}</option>
                  )
                )}
              </select>
            </label>
            <label>
              静态复发风险档位
              <select
                name="recurrence_risk_level"
                defaultValue={profile.recurrence_risk_level || ''}
              >
                <option value="">未登记</option>
                {['unknown', 'low', 'medium', 'high'].map((value) => (
                  <option key={value}>{value}</option>
                ))}
              </select>
            </label>
          </div>
          <label>
            医生复核摘要
            <textarea
              name="clinical_summary"
              maxLength={1000}
              defaultValue={profile.clinical_summary}
            />
          </label>
          <button className="button" disabled={busy}>
            保存医生复核档案
          </button>
        </form>
      )}
    </Panel>
  )
}
