import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import PatientTreatment from '../patient/PatientTreatment'
import { Link, useNavigate } from 'react-router-dom'
import { Panel } from '../../components/patient/PatientUi'
import { useWorkflow } from '../../layouts/PatientLayout'
import { breastApi, lesionTypeLabels } from '../../services/breastApi'

export default function Stage2() {
  const {
    currentPatient,
    patientRole,
    profile,
    patientId,
    patientBase,
    clinician,
    busy,
    act,
    eventSubmit,
    eventForm,
    events,
    eventCard
  } = useWorkflow()
  const [tnm, setTnm] = useState({ t: 'T2', n: 'N1', m: 'M0' })

  useEffect(() => {
    setTnm({ t: 'T2', n: 'N1', m: 'M0' })
  }, [patientId])
  const birads = profile.birads ?? '未评估'
  const treatmentRecords = events.filter((item) => item.kind === 'treatment').reverse()

  async function submitTnm(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    await act(
      () =>
        breastApi('/workflow/patients/' + patientId + '/events', 'POST', {
          kind: 'treatment',
          title: 'TNM 分期录入',
          notes: `TNM 分期：${tnm.t} ${tnm.n} ${tnm.m}`
        }),
      'TNM 分期已保存到诊疗时间线'
    )
  }

  if (patientRole) return <PatientTreatment />

  if (currentPatient.diseaseStage === 'CLOSED')
    return (
      <Panel title="本轮排查结束">
        <Link className="button button-secondary" to={patientBase + 'profile'}>
          查看档案
        </Link>
      </Panel>
    )

  if (currentPatient.lesionType === 'PENDING')
    return (
      <Panel title="第二阶段尚未开放">
        <p>请先在第一阶段完成诊断分流，确认良性或恶性后再进入建档管理。</p>
        <Link className="button button-secondary" to={patientBase + 'profile'}>
          返回第一阶段完成分流
        </Link>
      </Panel>
    )

  if (currentPatient.lesionType === 'BENIGN')
    return (
      <>
        <div className="pt-welcome">
          <div>
            <span className="pt-eyebrow">STAGE 2 · BENIGN TRACK</span>
            <h1>良性建档视图</h1>
            <p>
              当前分流结论：{lesionTypeLabels[currentPatient.lesionType]} · BI-RADS{' '}
              {birads}
            </p>
          </div>
          <span className="pt-tag pt-tag-teal">良性观察管理</span>
        </div>
        <Panel title="定期观察表单（Mock）">
          {clinician ? (
            <form className="pt-form" onSubmit={eventSubmit}>
              <input type="hidden" name="kind" value="treatment" />
              <input
                type="hidden"
                name="title"
                value="良性定期观察记录"
              />
              <label>
                观察日期
                <input type="datetime-local" name="date" />
              </label>
              <label>
                观察记录
                <textarea
                  name="notes"
                  required
                  placeholder="记录肿块大小、边界、疼痛变化等 Mock 观察内容"
                />
              </label>
              <button className="button" disabled={busy}>
                保存观察记录
              </button>
            </form>
          ) : (
            <p>当前身份为只读，观察记录由授权医生维护。</p>
          )}
        </Panel>
        <Panel title="已归档观察记录">
          {treatmentRecords.length ? treatmentRecords.map(eventCard) : <p>暂无观察记录。</p>}
        </Panel>
        <Panel title="随访计划设置">
          {clinician ? (
            <form className="pt-form" onSubmit={eventSubmit}>
              <input type="hidden" name="kind" value="followup_plan" />
              <input type="hidden" name="title" value="良性随访复查安排" />
              <label>
                下次复查时间
                <input type="datetime-local" name="date" required />
              </label>
              <label>
                计划说明
                <textarea
                  name="notes"
                  required
                  defaultValue="良性病变定期超声复查"
                />
              </label>
              <button className="button button-secondary" disabled={busy}>
                保存随访计划
              </button>
            </form>
          ) : (
            <p>随访计划由授权医生设置，患者可在随访页查看。</p>
          )}
        </Panel>
        {!patientRole && (
          <Panel title="病理切片浏览">
            <p>浏览公开切片并在当前档案中保存人工标注。</p>
            <Link className="button button-secondary" to={patientBase + 'viewer'}>
              打开病理切片
            </Link>
          </Panel>
        )}
        <Stage3Entry />
      </>
    )

  return (
    <>
      <div className="pt-welcome">
        <div>
          <span className="pt-eyebrow">STAGE 2 · MALIGNANT TRACK</span>
          <h1>恶性建档视图</h1>
          <p>
            当前分流结论：{lesionTypeLabels[currentPatient.lesionType]} · BI-RADS{' '}
            {birads}
          </p>
        </div>
        <span className="pt-tag pt-tag-teal">恶性肿瘤诊疗管理</span>
      </div>
      <Panel title="分期录入（TNM）">
        {clinician ? (
          <form className="pt-form" onSubmit={submitTnm}>
            <div className="pt-form-grid">
              <label>
                T
                <select
                  value={tnm.t}
                  onChange={(event) =>
                    setTnm({ ...tnm, t: event.target.value })
                  }
                >
                  {['T0', 'Tis', 'T1', 'T2', 'T3', 'T4'].map((value) => (
                    <option key={value}>{value}</option>
                  ))}
                </select>
              </label>
              <label>
                N
                <select
                  value={tnm.n}
                  onChange={(event) =>
                    setTnm({ ...tnm, n: event.target.value })
                  }
                >
                  {['N0', 'N1', 'N2', 'N3'].map((value) => (
                    <option key={value}>{value}</option>
                  ))}
                </select>
              </label>
              <label>
                M
                <select
                  value={tnm.m}
                  onChange={(event) =>
                    setTnm({ ...tnm, m: event.target.value })
                  }
                >
                  {['M0', 'M1'].map((value) => (
                    <option key={value}>{value}</option>
                  ))}
                </select>
              </label>
            </div>
            <button className="button" disabled={busy}>
              保存 TNM 分期
            </button>
          </form>
        ) : (
          <p>分期录入由授权医生维护。</p>
        )}
      </Panel>
      <Panel title="四项分型">
        <div className="pt-stats">
          <div>
            <span>ER</span>
            <h3>{profile.er_status || '未登记'}</h3>
          </div>
          <div>
            <span>PR</span>
            <h3>{profile.pr_status || '未登记'}</h3>
          </div>
          <div>
            <span>HER2</span>
            <h3>{profile.her2_status || '未登记'}</h3>
          </div>
          <div>
            <span>Ki-67</span>
            <h3>
              {profile.ki67_percent == null
                ? '未登记'
                : profile.ki67_percent + '%'}
            </h3>
          </div>
        </div>
      </Panel>
      <Panel title="恶性肿瘤诊疗方案">
        {clinician && eventForm('treatment', '恶性肿瘤诊疗方案')}
        {treatmentRecords.length ? treatmentRecords.map(eventCard) : <p>暂无诊疗记录。</p>}
      </Panel>
      {!patientRole && <ReportComparison key={patientId + (profile.updated_at ?? '')} />}
      {!patientRole && <Panel title="WSI 切片">
        <p>可查看公开切片，人工标注将关联当前档案。</p>
        <Link className="button button-secondary" to={patientBase + 'viewer'}>
          打开 WSI 切片
        </Link>
      </Panel>}
      <Stage3Entry />
    </>
  )
}

const common = {
  er_status: 'ER 状态', er_percent: 'ER（%）', pr_status: 'PR 状态', pr_percent: 'PR（%）',
  her2_status: 'HER2', ki67_percent: 'Ki-67（%）', molecular_subtype: '分子分型',
  ct_stage: '临床 cT', cn_stage: '临床 cN', grade: '组织学分级', neoadjuvant_regimen: '新辅助方案'
}
const postOnly = {
  ypT: '术后 ypT', ypN: '术后 ypN', mp_grade: 'Miller-Payne 分级',
  rcb_grade: 'RCB 分级', response_text: '缓解评价'
}
type PostRow = { field: string; label: string; post: string | number | null }
type Comparison = {
  rows: (PostRow & { baseline: string | number | null; change: string; note: string })[]
  post_only: PostRow[]
  disclaimer: string
}

function ReportComparison() {
  const { patientId, profile, patientBase } = useWorkflow()
  const [result, setResult] = useState<Comparison>()
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [example, setExample] = useState(false)
  const initial = Object.fromEntries(Object.entries(profile)
    .filter(([key, value]) => Object.hasOwn(common, key) && value != null)
    .map(([key, value]) => [key, String(value)]))
  const [baseline, setBaseline] = useState<Record<string, string>>(initial)
  const [post, setPost] = useState<Record<string, string>>({})

  async function compare(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const clean = (fields: Record<string, string>) => Object.fromEntries(
      Object.entries(fields).filter(([, value]) => value.trim()))
    setLoading(true)
    setError('')
    setResult(undefined)
    try {
      setResult(await breastApi<Comparison>('/patients/' + patientId + '/pcr-compare', 'POST',
        { baseline: clean(baseline), post: clean(post) }))
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setLoading(false)
    }
  }

  return <Panel title="新辅助治疗报告前后字段对比">
    <p>仅供医生复核，不预测 pCR，不写入缓解结论。百分比可保留 &lt;、&gt;、≤、≥ 限定符。</p>
    <form className="pt-form" onSubmit={compare} onChange={() => setResult(undefined)}>
      <fieldset disabled={loading}>
        <button type="button" className="button button-secondary" onClick={() => {
          setExample(!example)
          setResult(undefined)
          setError('')
          setBaseline(example ? initial : { er_status: 'positive', er_percent: '80%', her2_status: '1+', ki67_percent: '30%' })
          setPost(example ? {} : { er_status: 'positive', er_percent: '60%', her2_status: '1+', ki67_percent: '<10%',
            ypT: 'ypT1', ypN: 'ypN0', mp_grade: '4', rcb_grade: 'RCB-I', response_text: '示例，待复核' })
        }}>{example ? '恢复档案基线并清空术后字段' : '填入示例对比字段'}</button>
        {example && <p>正在使用虚构示例。</p>}
        {Object.entries(common).map(([key, label]) => <div className="pt-form-grid" key={key}>
          <label>基线 · {label}<input value={baseline[key] ?? ''} maxLength={key === 'neoadjuvant_regimen' ? 500 : 100}
            onChange={e => setBaseline({ ...baseline, [key]: e.target.value })} /></label>
          <label>术后 / 复查 · {label}<input value={post[key] ?? ''} maxLength={key === 'neoadjuvant_regimen' ? 500 : 100}
            onChange={e => setPost({ ...post, [key]: e.target.value })} /></label>
        </div>)}
        <div className="pt-form-grid">{Object.entries(postOnly).map(([key, label]) =>
          <label key={key}>{label}<input value={post[key] ?? ''} maxLength={key === 'response_text' ? 500 : 100}
            onChange={e => setPost({ ...post, [key]: e.target.value })} /></label>)}</div>
      </fieldset>
      <button className="button" disabled={loading || !Object.values(post).some(value => value.trim())}>
        {loading ? '对比中…' : '对比报告字段'}
      </button>
    </form>
    {error && <p role="alert">{error}</p>}
    {result && <div className="pcr-compare-result">
      <p className="pcr-compare-disclaimer">{result.disclaimer}</p>
      <div className="pcr-compare-scroll">
        <table className="pcr-compare-table">
          <colgroup>
            <col className="pcr-col-field" />
            <col className="pcr-col-value" />
            <col className="pcr-col-value" />
            <col className="pcr-col-note" />
          </colgroup>
          <thead>
            <tr>
              <th scope="col">字段</th>
              <th scope="col">基线</th>
              <th scope="col">术后 / 复查</th>
              <th scope="col">变化与说明</th>
            </tr>
          </thead>
          <tbody>
            {result.rows.map(row => <tr key={row.field}>
              <th scope="row">{row.label}</th>
              <td className={row.baseline == null ? 'is-empty' : undefined}>{row.baseline ?? '—'}</td>
              <td className={row.post == null ? 'is-empty' : undefined}>{row.post ?? '—'}</td>
              <td>
                <span className="pcr-change-main">{row.change}</span>
                {row.note && <span className="pcr-change-note">{row.note}</span>}
              </td>
            </tr>)}
            {result.post_only.map(row => <tr key={row.field} className="is-post-only">
              <th scope="row">{row.label}</th>
              <td className="is-na">不适用</td>
              <td className={row.post == null ? 'is-empty' : undefined}>{row.post ?? '—'}</td>
              <td><span className="pcr-post-only-tag">术后独有，仅展示</span></td>
            </tr>)}
          </tbody>
        </table>
      </div>
    </div>}
    <div className="pcr-compare-footer"><Link to={patientBase + 'profile'}>查看临床档案</Link></div>
  </Panel>
}

function Stage3Entry() {
  const { profile, patientBase, clinician, busy, act, updateProfile } =
    useWorkflow()
  const navigate = useNavigate()
  const [notice, setNotice] = useState('')

  async function advance() {
    if (!clinician) return
    const payload = {
      lesion_nature: profile.lesion_nature,
      management_stage: 'stage3_followup',
      er_status: profile.er_status,
      er_percent: profile.er_percent,
      pr_status: profile.pr_status,
      pr_percent: profile.pr_percent,
      her2_status: profile.her2_status,
      ki67_percent: profile.ki67_percent,
      molecular_subtype: profile.molecular_subtype,
      pcr_response: profile.pcr_response,
      recurrence_risk_score: profile.recurrence_risk_score,
      recurrence_risk_level: profile.recurrence_risk_level,
      clinical_summary: profile.clinical_summary
    }
    const saved = await act(
      () => updateProfile(payload),
      '已转入第三阶段随访'
    )
    if (saved === 'synced') {
      setNotice('已转入第三阶段随访')
      navigate(patientBase + 'stage3')
    }
  }

  return (
    <Panel title="第三阶段随访">
      <p>确认第二阶段建档完成后，将患者转入随访与康复阶段。</p>
      {clinician ? (
        <button className="button" disabled={busy} onClick={() => void advance()}>
          {busy ? '正在转入…' : '转入第三阶段随访'}
        </button>
      ) : (
        <p>转入操作由授权医生执行。</p>
      )}
      {notice && (
        <p role="status" className="pt-success pt-feedback">
          {notice}
        </p>
      )}
    </Panel>
  )
}
