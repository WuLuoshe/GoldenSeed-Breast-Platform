import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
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
      <Panel title="新辅助治疗 pCR 对比">
        <p>pCR 对比视图为预留位，后续接入治疗前后影像与病理结果。</p>
        <button className="button button-secondary" disabled>
          查看 pCR 对比（预留）
        </button>
      </Panel>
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
