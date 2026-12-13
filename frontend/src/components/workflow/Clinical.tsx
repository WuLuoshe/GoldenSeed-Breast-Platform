import type { FormEvent } from 'react'
import { Panel } from '../patient/PatientUi'
import { natureLabels, stageLabels } from '../../services/breastApi'
import type { BreastProfile } from '../../services/breastApi'

export function ClinicalSummary({ profile }: { profile: BreastProfile }) {
  return (
    <dl className="bw-clinical-grid">
      {[
        ['BI-RADS', profile.birads],
        ['ER', profile.er_status],
        [
          'ER 阳性比例',
          profile.er_percent == null ? '未登记' : profile.er_percent + '%'
        ],
        ['PR', profile.pr_status],
        [
          'PR 阳性比例',
          profile.pr_percent == null ? '未登记' : profile.pr_percent + '%'
        ],
        ['HER2', profile.her2_status],
        [
          'Ki-67',
          profile.ki67_percent == null ? '未登记' : profile.ki67_percent + '%'
        ],
        ['分子分型', profile.molecular_subtype],
        ['pCR 疗效', profile.pcr_response],
        ['静态复发风险提示', profile.recurrence_risk_level],
        ['静态提示数值', profile.recurrence_risk_score]
      ].map(([label, value]) => (
        <div key={String(label)}>
          <dt>{label}</dt>
          <dd>
            {value == null
              ? '未登记'
              : {
                  positive: '阳性',
                  negative: '阴性',
                  unknown: '未知',
                  low: '低',
                  medium: '中',
                  high: '高',
                  pending: '待评估',
                  not_applicable: '不适用',
                  equivocal: '待进一步确认'
                }[String(value)] || String(value)}
          </dd>
        </div>
      ))}
    </dl>
  )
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
          ? '保存后进入同一个 Python 数据库，患者端刷新可见。'
          : '当前为只读展示，患者自述不会覆盖医学诊断。'}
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
