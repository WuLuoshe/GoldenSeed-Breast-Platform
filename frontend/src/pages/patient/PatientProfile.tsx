import { useState } from 'react'
import type { FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import AnimatedCheckbox from '../../components/AnimatedCheckbox'
import {
  Panel,
  UploadField,
  AttachmentList,
  Empty
} from '../../components/patient/PatientUi'
import { patientApi, dateTime } from '../../services/patientApi'
import type { Attachment, Profile } from '../../services/patientApi'
import { usePatient } from '../../services/PatientContext'

export default function PatientProfile() {
  const { data, busy, act } = usePatient()
  const profile = data?.profile
  const navigate = useNavigate()
  const [diagnosed, setDiagnosed] = useState(profile?.selfDiagnosed || false)
  const [consent, setConsent] = useState(profile?.consent || false)
  const [files, setFiles] = useState<Attachment[]>([])
  const [uploading, setUploading] = useState(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = Object.fromEntries(new FormData(event.currentTarget))
    const saved = await act(
      () =>
        patientApi<Profile>('/profile', 'PUT', {
          ...values,
          age: Number(values.age),
          selfDiagnosed: diagnosed,
          consent
        }),
      '健康档案已保存'
    )
    if (saved && !profile) navigate('/patient/workspace', { replace: true })
  }
  async function document(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const values = Object.fromEntries(new FormData(form))
    const saved = await act(
      () =>
        patientApi('/documents', 'POST', {
          ...values,
          files: files.map((file) => file.id)
        }),
      '检查资料已归档'
    )
    if (saved) {
      setFiles([])
      form.reset()
    }
  }
  return (
    <div className="pt-stack">
      <Panel title={profile ? '个人与乳腺健康档案' : '先建立您的健康档案'}>
        <p className="pt-caption">
          以下为患者自述资料。医学诊断与治疗信息由授权医生核实维护。
        </p>
        <form className="pt-form" onSubmit={submit}>
          <fieldset disabled={busy}>
            <legend>基本信息</legend>
            <div className="pt-form-grid">
              <label>
                姓名
                <input
                  name="name"
                  required
                  maxLength={50}
                  defaultValue={profile?.name}
                />
              </label>
              <label>
                年龄
                <input
                  name="age"
                  type="number"
                  min={1}
                  max={120}
                  required
                  defaultValue={profile?.age}
                />
              </label>
              <label>
                性别
                <select
                  name="gender"
                  defaultValue={profile?.gender || '未说明'}
                >
                  <option>未说明</option>
                  <option>女</option>
                  <option>男</option>
                </select>
              </label>
              <label>
                联系手机号
                <input
                  name="contact"
                  type="tel"
                  pattern="1[3-9][0-9]{9}"
                  maxLength={11}
                  defaultValue={profile?.contact}
                />
              </label>
            </div>
          </fieldset>
          <fieldset disabled={busy}>
            <legend>健康情况 · 自述</legend>
            <div className="pt-form-grid">
              <label>
                既往乳腺疾病史
                <textarea
                  name="breastHistory"
                  maxLength={2000}
                  defaultValue={profile?.breastHistory}
                  placeholder="例如曾经的乳腺问题；无则填无"
                />
              </label>
              <label>
                当前乳腺异常症状
                <textarea
                  name="symptoms"
                  maxLength={2000}
                  defaultValue={profile?.symptoms}
                  placeholder="描述部位、持续时间与变化"
                />
              </label>
              <label>
                既往病史
                <textarea
                  name="history"
                  maxLength={2000}
                  defaultValue={profile?.history}
                />
              </label>
              <div className="pt-stack">
                {(['smoking', 'drinking'] as const).map(
                  (key, index) => (
                    <label key={key}>
                      {['吸烟', '饮酒'][index]}
                      <select name={key} defaultValue={profile?.[key] || '无'}>
                        <option>无</option>
                        <option>既往有，已停止</option>
                        <option>目前有</option>
                        <option>不愿透露</option>
                      </select>
                    </label>
                  )
                )}
                <label>
                  乳腺癌家族史
                  <select name="family_history" defaultValue={profile?.family_history || '不清楚'}>
                    <option>无</option>
                    <option>有</option>
                    <option>不清楚</option>
                    <option>不愿透露</option>
                  </select>
                </label>
              </div>
            </div>
          </fieldset>
          <label className="pt-check">
            <AnimatedCheckbox
              checked={diagnosed}
              onChange={(event) => setDiagnosed(event.target.checked)}
              disabled={busy}
            />
            <span>我曾被告知确诊乳腺癌（患者自述，待医生核实）</span>
          </label>
          {diagnosed && (
            <div className="pt-form-grid">
              <label>
                自述确诊日期
                <input
                  name="diagnosisDate"
                  type="date"
                  max={new Date().toISOString().slice(0, 10)}
                  defaultValue={profile?.diagnosisDate}
                />
              </label>
              <label>
                就诊医院
                <input
                  name="hospital"
                  maxLength={100}
                  defaultValue={profile?.hospital}
                />
              </label>
            </div>
          )}
          <label className="pt-check">
            <AnimatedCheckbox
              checked={consent}
              onChange={(event) => setConsent(event.target.checked)}
              required
              disabled={busy}
            />
            <span>我同意本地服务保存上述健康信息用于本人的健康管理。</span>
          </label>
          <button className="button" disabled={busy}>
            保存健康档案
          </button>
        </form>
      </Panel>
      <Panel title="医生核实记录">
        {data?.clinical ? (
          <>
            <span className="pt-tag">{data.clinical.label} · 医生来源演示</span>
            <h3>{data.clinical.diagnosis}</h3>
            <p>{data.clinical.doctor}</p>
          </>
        ) : (
          <Empty
            title="暂无医生核实的诊断"
            detail="患者自述的确诊情况单独保存，不会自动转为医生核实结论。"
          />
        )}
      </Panel>
      <Panel title="检查与病理资料">
        <form className="pt-form" onSubmit={document}>
          <div className="pt-form-grid">
            <label>
              资料名称
              <input name="title" required maxLength={100} />
            </label>
            <label>
              资料类型
              <select name="category">
                <option>检查资料</option>
                <option>病理报告</option>
                <option>其他资料</option>
              </select>
            </label>
          </div>
          <UploadField
            files={files}
            onChange={setFiles}
            onBusy={setUploading}
          />
          <button
            className="button button-secondary"
            disabled={busy || uploading || !files.length}
          >
            保存到档案
          </button>
        </form>
        <div className="pt-stack">
          {data?.documents.map((item) => (
            <article className="pt-list-card" key={item.id}>
              <div className="pt-between">
                <h3>{item.title}</h3>
                <span className="pt-tag">{item.category}</span>
              </div>
              <p>
                {dateTime(item.created)} · {item.source}
              </p>
              <AttachmentList files={item.files} />
            </article>
          ))}
        </div>
      </Panel>
    </div>
  )
}
