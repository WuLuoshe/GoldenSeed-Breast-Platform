import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import {
  Link,
  Navigate,
  NavLink,
  useLocation,
  useNavigate
} from 'react-router-dom'
import {
  ArrowRight,
  Bell,
  CalendarCheck,
  ChartLineUp,
  ChatCircleDots,
  ClipboardText,
  Files,
  Heartbeat,
  House,
  IdentificationCard,
  ShieldCheck,
  SignOut,
  Stethoscope,
  UploadSimple,
  UserCircle
} from '@phosphor-icons/react'
import Brand from '../components/Brand'
import { Panel, Empty } from '../components/patient/PatientUi'
import {
  breastApi,
  BREAST_SESSION,
  eventLabels,
  natureLabels,
  readBreastSession,
  stageLabels
} from '../services/breastApi'
import type {
  BreastCase,
  BreastProfile,
  BreastSession,
  Workflow,
  WorkflowEvent
} from '../services/breastApi'
import '../styles/breast-workflow.css'

const roles: Record<string, string> = {
  patient: '患者',
  clinician: '医生',
  screener: '病理 / 影像工作人员',
  admin: '管理员'
}
const tabs = [
  { path: 'workspace', label: '健康概览', icon: House },
  { path: 'profile', label: '统一健康档案', icon: IdentificationCard },
  { path: 'screening', label: '检查与评估', icon: Stethoscope },
  { path: 'reports', label: '检查报告', icon: Files },
  { path: 'treatment', label: '诊疗管理', icon: Heartbeat },
  { path: 'followup', label: '随访与康复', icon: CalendarCheck },
  { path: 'timeline', label: '诊疗时间线', icon: ChartLineUp },
  { path: 'appointments', label: '就诊安排', icon: CalendarCheck },
  { path: 'messages', label: '医患沟通', icon: ChatCircleDots },
  { path: 'education', label: '健康科普', icon: ClipboardText },
  { path: 'notifications', label: '消息通知', icon: Bell },
  { path: 'account', label: '个人中心', icon: UserCircle }
]
const formatDate = (value: string) =>
  new Date(value).toLocaleString('zh-CN', { hour12: false })
function setSession(value: BreastSession) {
  sessionStorage.setItem(BREAST_SESSION, JSON.stringify(value))
}

export function BreastLogin({ staff = false }: { staff?: boolean }) {
  const navigate = useNavigate()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function enter(action: () => Promise<BreastSession>) {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      const session = await action()
      setSession(session)
      navigate(
        '/' + (session.role === 'patient' ? 'patient' : 'doctor') + '/workspace'
      )
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setBusy(false)
    }
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = Object.fromEntries(new FormData(event.currentTarget))
    void enter(async () => {
      const token = await breastApi<{ access_token: string }>(
        '/auth/token',
        'POST',
        values
      )
      setSession({ ...token, role: '' })
      const identity = await breastApi<{ role: string; patient_id?: string }>(
        '/workflow/me'
      )
      return { ...token, ...identity }
    })
  }
  useEffect(() => {
    document.title = (staff ? '工作人员登录' : '患者登录') + ' · MammoAxis · 乳衡智枢'
  }, [staff])
  return (
    <main className="pt-auth">
      <section className="pt-auth-story">
        <Brand />
        <div>
          <span className="pt-eyebrow">MAMMOAXIS · CONNECTED CARE</span>
          <h1>
            以专业判断，
            <br />
            连接每一程关怀。
          </h1>
          <p>
            乳腺肿瘤检查评估、诊疗记录与随访康复，
            <br />
            共享同一份可追溯的健康档案。
          </p>
          <img
            src={
              staff ? '/assets/login-doctor.jpg' : '/assets/login-patient.jpg'
            }
            alt="虚构医疗角色插画"
          />
        </div>
        <p>统一档案 · 医生复核 · 持续随访</p>
      </section>
      <section className="pt-auth-form">
        <Link className="text-link" to="/">
          返回平台首页
        </Link>
        <div className="pt-auth-content">
          <span className="pt-eyebrow">乳腺肿瘤全程管理平台</span>
          <h2>{staff ? '工作人员登录' : '患者登录'}</h2>
          <p>使用已分配的后端账号登录，或体验明确标注的本地虚构病例。</p>
          <form className="pt-form" onSubmit={submit}>
            <label>
              账号
              <input
                name="username"
                required
                maxLength={64}
                autoComplete="username"
              />
            </label>
            <label>
              密码
              <input
                name="password"
                required
                type="password"
                maxLength={256}
                autoComplete="current-password"
              />
            </label>
            {error && (
              <p className="pt-error" role="alert">
                {error}
              </p>
            )}
            <button className="button" disabled={busy}>
              {busy ? '正在连接…' : '登录平台'}
              <ArrowRight size={18} />
            </button>
          </form>
          <div className="pt-demo-entry">
            <strong>软件闭环演示</strong>
            <small>病例为虚构样例，演示入口仅在本机启动模式开放。</small>
            {staff ? (
              <>
                <button
                  className="button button-secondary"
                  disabled={busy}
                  onClick={() =>
                    void enter(() =>
                      breastApi('/demo-session', 'POST', { role: 'clinician' })
                    )
                  }
                >
                  医生工作台演示
                </button>
                <button
                  className="button button-secondary"
                  disabled={busy}
                  onClick={() =>
                    void enter(() =>
                      breastApi('/demo-session', 'POST', { role: 'screener' })
                    )
                  }
                >
                  病理 / 影像工作台演示
                </button>
              </>
            ) : (
              <>
                <button
                  className="button button-secondary"
                  disabled={busy}
                  onClick={() =>
                    void enter(() =>
                      breastApi('/demo-session', 'POST', {
                        role: 'patient',
                        scenario: 'benign'
                      })
                    )
                  }
                >
                  良性路径患者演示
                </button>
                <button
                  className="button button-secondary"
                  disabled={busy}
                  onClick={() =>
                    void enter(() =>
                      breastApi('/demo-session', 'POST', {
                        role: 'patient',
                        scenario: 'malignant'
                      })
                    )
                  }
                >
                  恶性路径患者演示
                </button>
              </>
            )}
            <Link to={staff ? '/patient/login' : '/staff/login'}>
              {staff ? '患者入口' : '工作人员入口'}
            </Link>
          </div>
        </div>
      </section>
    </main>
  )
}

export default function BreastWorkflow() {
  const location = useLocation()
  const navigate = useNavigate()
  const session = readBreastSession()
  const patientRole = session?.role === 'patient'
  const clinician = session?.role === 'clinician' || session?.role === 'admin'
  const base = patientRole ? '/patient/' : '/doctor/'
  const routePart = location.pathname.split('/')[2] || 'workspace'
  const tab = tabs.some((item) => item.path === routePart)
    ? routePart
    : routePart === 'patients'
      ? 'profile'
      : 'workspace'
  const [cases, setCases] = useState<BreastCase[]>([])
  const [selected, setSelected] = useState(session?.patient_id || '')
  const [data, setData] = useState<Workflow | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const lock = useRef(false)
  const reloadVersion = useRef(0)
  const [query, setQuery] = useState('')
  const [kindFilter, setKindFilter] = useState('all')
  const [upload, setUpload] = useState<{
    filename: string
    mime: string
    content: string
  } | null>(null)
  const [favorite, setFavorite] = useState(() => {
    try {
      return JSON.parse(
        localStorage.getItem('breastcare.article-favorites') || '[]'
      ) as string[]
    } catch {
      return []
    }
  })
  async function reload(id = selected) {
    const version = ++reloadVersion.current
    const list = await breastApi<BreastCase[]>('/workflow/patients')
    if (version !== reloadVersion.current) return
    setCases(list)
    const current = id || list[0]?.id
    if (current) {
      setSelected(current)
      const detail = await breastApi<Workflow>('/workflow/patients/' + current)
      if (version === reloadVersion.current) setData(detail)
    } else setData(null)
  }
  useEffect(() => {
    if (!session) return
    let active = true
    setLoading(true)
    reload()
      .catch((failure) => {
        if (active) setError(failure.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [selected])
  useEffect(() => {
    setNotice('')
    setError('')
    document.title =
      (tabs.find((item) => item.path === tab)?.label || '工作台') +
      ' · MammoAxis · 乳衡智枢'
    window.scrollTo(0, 0)
  }, [tab])
  async function act(
    action: () => Promise<unknown>,
    message = '记录已保存，统一档案与时间线已更新'
  ) {
    if (lock.current) return
    lock.current = true
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await action()
      await reload()
      setNotice(message)
      return true
    } catch (failure) {
      setError((failure as Error).message)
      if (!readBreastSession())
        navigate(patientRole ? '/patient/login' : '/staff/login')
    } finally {
      lock.current = false
      setBusy(false)
    }
  }
  async function eventSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const values = Object.fromEntries(new FormData(form))
    const payload: Record<string, unknown> = { ...values }
    if (payload.pain !== undefined) payload.pain = Number(payload.pain)
    if (payload.date)
      payload.date = new Date(String(payload.date)).toISOString()
    else delete payload.date
    if (!payload.related_id) delete payload.related_id
    if (values.kind === 'document' && upload) Object.assign(payload, upload)
    if (
      await act(() =>
        breastApi('/workflow/patients/' + selected + '/events', 'POST', payload)
      )
    ) {
      form.reset()
      setUpload(null)
    }
  }
  async function uploadFile(file?: File) {
    if (!file) return
    setError('')
    setUpload(null)
    if (
      !['image/jpeg', 'image/png', 'application/pdf'].includes(file.type) ||
      !file.size ||
      file.size > 512 * 1024
    ) {
      setError('请选择不超过 512 KB 的 PNG、JPEG 或 PDF 演示资料')
      return
    }
    const reader = new FileReader()
    reader.onerror = () => setError('文件读取失败，请重试')
    reader.onload = () =>
      setUpload({
        filename: file.name,
        mime: file.type,
        content: String(reader.result).split(',')[1]
      })
    reader.readAsDataURL(file)
  }
  function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = Object.fromEntries(new FormData(event.currentTarget))
    const numbers = [
      'er_percent',
      'pr_percent',
      'ki67_percent',
      'recurrence_risk_score'
    ]
    const payload = Object.fromEntries(
      Object.entries(values).map(([key, value]) => [
        key,
        numbers.includes(key)
          ? value === ''
            ? null
            : Number(value)
          : value === ''
            ? null
            : value
      ])
    )
    payload.clinical_summary = String(values.clinical_summary || '')
    void act(
      () =>
        breastApi('/patients/' + selected + '/breast-profile', 'PUT', payload),
      '医生复核档案已保存，患者端可读取最新状态'
    )
  }
  if (!session)
    return (
      <Navigate
        to={
          location.pathname.startsWith('/patient')
            ? '/patient/login'
            : '/staff/login'
        }
        replace
      />
    )
  const profile = data?.profile
  const events = data?.events || []
  const plans = events.filter((item) => item.kind === 'followup_plan')
  const feedback = events.filter((item) => item.kind === 'feedback')
  const canceled = new Set(
    events
      .filter((item) => item.kind === 'appointment_cancel')
      .map((item) => item.detail.related_id)
  )
  const reviewed = new Set(
    events
      .filter((item) => item.kind === 'task_complete')
      .map((item) => item.detail.related_id)
  )
  const filteredEvents = events
    .filter(
      (item) =>
        (kindFilter === 'all' || item.kind === kindFilter) &&
        (item.title + item.detail.notes + formatDate(item.created_at)).includes(
          query.trim()
        )
    )
    .slice()
    .reverse()
  function eventForm(kind: string, title: string, children?: React.ReactNode) {
    return (
      <form className="pt-form" onSubmit={eventSubmit}>
        <input type="hidden" name="kind" value={kind} />
        <label>
          记录名称
          <input name="title" required maxLength={120} defaultValue={title} />
        </label>
        {children}
        <label>
          补充说明
          <textarea
            name="notes"
            maxLength={2000}
            required
            placeholder="请填写本次实际记录，演示请注明虚构资料"
          />
        </label>
        <button
          className="button"
          disabled={busy || (kind === 'document' && !upload)}
        >
          {busy ? '正在保存…' : '保存记录'}
        </button>
      </form>
    )
  }
  function eventCard(item: WorkflowEvent) {
    return (
      <article className="bw-event" key={item.id}>
        <div className="pt-between">
          <h3>{item.title}</h3>
          <span className="pt-tag">
            {eventLabels[item.kind]} · {roles[item.role]}
          </span>
        </div>
        <time>{formatDate(item.created_at)}</time>
        <p>{item.detail.notes}</p>
        {item.detail.date && <p>安排时间 {formatDate(item.detail.date)}</p>}
        {item.detail.pain !== null && item.detail.pain !== undefined && (
          <p>患者自述疼痛 {item.detail.pain}/10</p>
        )}
        {item.detail.download_id && (
          <button
            className="pt-text-button"
            onClick={() => void download(item)}
          >
            <Files size={16} />
            查看附件 {item.detail.filename || '报告'}（{item.detail.size_bytes} 字节）
          </button>
        )}
      </article>
    )
  }
  async function download(item: WorkflowEvent) {
    try {
      const response = await fetch(
        `/v1/workflow/patients/${selected}/files/${item.detail.download_id}`,
        { headers: { Authorization: 'Bearer ' + session!.access_token } }
      )
      if (!response.ok) throw new Error('附件读取失败或当前身份无权访问')
      const url = URL.createObjectURL(await response.blob())
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = item.detail.filename || 'report'
      anchor.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (failure) {
      setError((failure as Error).message)
    }
  }
  return (
    <div className="pt-app bw-app">
      <aside className="pt-sidebar">
        <Brand />
        <div className="pt-space-label">{roles[session.role]}工作台</div>
        <nav aria-label="工作台导航">
          {tabs.map((item) => (
            <NavLink to={base + item.path} key={item.path}>
              <item.icon size={20} />
              {item.label}
            </NavLink>
          ))}
        </nav>
        <Link className="bw-home-link" to="/">
          返回平台首页
        </Link>
      </aside>
      <div className="pt-main">
        <header className="pt-topbar">
          <div>
            <span className="pt-eyebrow">MAMMOAXIS / CONNECTED WORKFLOW</span>
            <strong>{tabs.find((item) => item.path === tab)?.label}</strong>
          </div>
          <div className="pt-topbar-user">
            <span className="pt-tag">{roles[session.role]}</span>
            <button
              className="icon-button"
              aria-label="退出登录"
              onClick={() => {
                sessionStorage.removeItem(BREAST_SESSION)
                navigate(patientRole ? '/patient/login' : '/staff/login')
              }}
            >
              <SignOut size={21} />
            </button>
          </div>
        </header>
        <main className="pt-content" id="main-content">
          <div className="pt-service-note">
            <ShieldCheck size={18} />
            软件闭环演示 · 仿真病例与人工录入，AI 指标由对应模型独立验证
          </div>
          {error && (
            <p role="alert" className="pt-error">
              {error}
            </p>
          )}
          {notice && (
            <p role="status" className="pt-success pt-feedback">
              {notice}
            </p>
          )}
          <div className="bw-case-bar">
            <label>
              当前统一患者档案
              <select
                aria-label="当前统一患者档案"
                value={selected}
                disabled={patientRole || busy}
                onChange={(e) => {
                  reloadVersion.current++
                  setData(null)
                  setUpload(null)
                  setSelected(e.target.value)
                }}
              >
                {cases.map((item) => (
                  <option value={item.id} key={item.id}>
                    {item.age} 岁 · {natureLabels[item.profile.lesion_nature]} ·{' '}
                    {item.id.slice(0, 8)}
                  </option>
                ))}
              </select>
            </label>
            <button
              className="button button-secondary"
              disabled={busy}
              onClick={() => void act(() => reload(), '档案已刷新')}
            >
              刷新共享档案
            </button>
          </div>
          {loading && !data ? (
            <Panel>
              <p role="status">正在连接统一患者档案…</p>
            </Panel>
          ) : !data ? (
            <Panel>
              <Empty
                title="暂无可访问病例"
                detail="请检查后端是否已导入乳腺演示病例，并使用对应账号登录。"
              />
            </Panel>
          ) : (
            <div className="pt-stack">
              {tab === 'workspace' && (
                <>
                  <div className="pt-welcome">
                    <div>
                      <span className="pt-eyebrow">CONTINUITY OF CARE</span>
                      <h1>
                        {patientRole
                          ? '您好，关注今天的健康'
                          : '以同一份档案，连接诊疗与随访'}
                      </h1>
                      <p>
                        从检查评估到良恶性分流，再到后续管理，每一步都可追溯。
                      </p>
                    </div>
                    <span className="pt-tag pt-tag-teal">
                      {natureLabels[profile!.lesion_nature]}
                    </span>
                  </div>
                  <section className="pt-hero">
                    <div>
                      <span className="pt-eyebrow">BREAST TUMOR CARE</span>
                      <h2>
                        {profile!.lesion_nature === 'malignant'
                          ? '诊疗有序，关怀持续。'
                          : '关注变化，让健康管理更从容。'}
                      </h2>
                      <p>
                        当前阶段 · {stageLabels[profile!.management_stage]}
                        。患者反馈与医生复评独立留存，共享统一时间线。
                      </p>
                      <Link
                        className="button"
                        to={base + (patientRole ? 'followup' : 'profile')}
                      >
                        {patientRole ? '查看随访安排' : '查看医学档案'}
                        <ArrowRight size={18} />
                      </Link>
                    </div>
                    <img
                      src="/assets/login-patient.jpg"
                      alt="健康管理角色插画"
                    />
                  </section>
                  <div className="pt-stats">
                    <Panel>
                      <span>当前管理阶段</span>
                      <h3>{stageLabels[profile!.management_stage]}</h3>
                      <Link to={base + 'profile'}>查看临床字段</Link>
                    </Panel>
                    <Panel>
                      <span>已保存流程记录</span>
                      <strong>{events.length}</strong>
                      <Link to={base + 'timeline'}>查看时间线</Link>
                    </Panel>
                    <Panel>
                      <span>随访计划</span>
                      <strong>{plans.length}</strong>
                      <Link to={base + 'followup'}>查看安排</Link>
                    </Panel>
                    <Panel>
                      <span>待复评反馈</span>
                      <strong>
                        {
                          feedback.filter((item) => !reviewed.has(item.id))
                            .length
                        }
                      </strong>
                      <Link to={base + 'followup'}>查看反馈</Link>
                    </Panel>
                  </div>
                  <Panel title="最近记录">
                    {events.length ? (
                      events.slice(-3).reverse().map(eventCard)
                    ) : (
                      <Empty
                        title="从第一次记录开始"
                        detail="症状、报告、诊疗和随访记录保存后会显示在这里。"
                      />
                    )}
                  </Panel>
                </>
              )}
              {tab === 'profile' && (
                <>
                  <Panel title="统一患者档案">
                    <span className="pt-tag">仿真病例 · 医患共享持久化</span>
                    <dl className="pt-details">
                      <div>
                        <dt>档案编号</dt>
                        <dd>{selected}</dd>
                      </div>
                      <div>
                        <dt>年龄 / 性别</dt>
                        <dd>
                          {data.patient.age} 岁 /{' '}
                          {data.patient.sex === 'female'
                            ? '女'
                            : data.patient.sex === 'male'
                              ? '男'
                              : '未说明'}
                        </dd>
                      </div>
                      <div>
                        <dt>病变性质</dt>
                        <dd>{natureLabels[profile!.lesion_nature]}</dd>
                      </div>
                      <div>
                        <dt>管理阶段</dt>
                        <dd>{stageLabels[profile!.management_stage]}</dd>
                      </div>
                      <div>
                        <dt>风险因素</dt>
                        <dd>
                          {Object.entries(data.patient.risk_factors)
                            .filter(([, value]) => value)
                            .map(
                              ([key]) =>
                                ({
                                  family_history_breast_cancer: '乳腺癌家族史',
                                  prior_benign_biopsy: '既往良性活检',
                                  hormone_therapy: '激素治疗史',
                                  palpable_mobile_lump: '自述可触及活动肿块'
                                })[key] || '已登记风险因素'
                            )
                            .join('、') || '未登记阳性风险因素'}
                        </dd>
                      </div>
                    </dl>
                  </Panel>
                  <ClinicalForm
                    profile={profile!}
                    editable={clinician}
                    busy={busy}
                    onSubmit={saveProfile}
                  />
                </>
              )}
              {tab === 'screening' && (
                <>
                  <Panel title="第一阶段 · 检查与诊断评估">
                    <p>
                      登记患者自述症状，关联检查资料，由医生复核后确认病变性质。当前入口演示软件工作流。
                    </p>
                    {eventForm(
                      'symptom',
                      '乳腺症状与既往史记录',
                      <label>
                        疼痛程度（患者自述 0–10）
                        <input
                          type="number"
                          name="pain"
                          min={0}
                          max={10}
                          defaultValue={0}
                        />
                      </label>
                    )}
                  </Panel>
                  <Panel title="AI 与数据支持边界">
                    <div className="bw-capabilities">
                      <div>
                        <h3>HE 癌灶识别</h3>
                        <p>
                          Camelyon16 / 17、BCNB
                          外部测试方向。当前页面未调用该模型。
                        </p>
                      </div>
                      <div>
                        <h3>影像与病理分流</h3>
                        <p>
                          CBIS-DDSM / CMMD
                          与病理特征。良恶性分流由医生复核字段驱动。
                        </p>
                      </div>
                      <div>
                        <h3>报告提取与分型</h3>
                        <p>
                          REG2025、ACROBAT / IHC4BC
                          接入位置，已提供人工登记与只读展示。
                        </p>
                      </div>
                    </div>
                  </Panel>
                </>
              )}
              {tab === 'reports' && (
                <>
                  <Panel title="检查资料与病理报告">
                    <p>
                      上传本人有权使用的仿真或公开资料。文件与当前患者档案绑定。
                    </p>
                    {eventForm(
                      'document',
                      '乳腺检查资料',
                      <label className="bw-file-picker">
                        <UploadSimple size={21} />
                        选择 PNG / JPEG / PDF，最大 512 KB
                        <input
                          aria-label="选择检查资料"
                          type="file"
                          accept="image/png,image/jpeg,application/pdf"
                          required
                          onChange={(e) => void uploadFile(e.target.files?.[0])}
                        />
                        {upload && <small>已选 {upload.filename}</small>}
                      </label>
                    )}
                  </Panel>
                  <Panel title="已归档资料">
                    {events
                      .filter((item) => item.kind === 'document')
                      .reverse()
                      .map(eventCard)}
                    {!events.some((item) => item.kind === 'document') && (
                      <Empty
                        title="暂无检查资料"
                        detail="上传后将同时显示在共享诊疗时间线上。"
                      />
                    )}
                  </Panel>
                  <Panel title="报告打印">
                    <p>当前页可打印并保存为 PDF。</p>
                    <button
                      className="button button-secondary"
                      onClick={() => window.print()}
                    >
                      打印报告列表
                    </button>
                  </Panel>
                </>
              )}
              {tab === 'treatment' && (
                <>
                  <Panel title="第二阶段 · 按病变性质管理">
                    <span className="pt-tag">
                      {natureLabels[profile!.lesion_nature]}
                    </span>
                    <h3>
                      {profile!.lesion_nature === 'benign'
                        ? '良性观察与治疗记录'
                        : profile!.lesion_nature === 'malignant'
                          ? '恶性肿瘤诊疗记录'
                          : '等待医生明确病变性质'}
                    </h3>
                    <p>{profile!.clinical_summary || '暂无医生复核摘要。'}</p>
                    <ClinicalSummary profile={profile!} />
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
              )}
              {tab === 'followup' && (
                <>
                  <Panel title="第三阶段 · 随访与康复">
                    <p>
                      医生制定计划 → 患者反馈症状和复查情况 → 医生复评 →
                      更新共享时间线与下次安排。
                    </p>
                    {plans.map((item) => (
                      <div key={item.id}>
                        {eventCard(item)}
                        <span className="pt-tag">
                          {events.some(
                            (event) =>
                              event.kind === 'feedback' &&
                              event.detail.related_id === item.id
                          )
                            ? '已提交反馈'
                            : '待反馈'}
                        </span>
                      </div>
                    ))}
                    {!plans.length && (
                      <Empty
                        title="暂无新随访安排"
                        detail="医生可在此下达计划，患者端刷新后即可查看。"
                      />
                    )}
                  </Panel>
                  {clinician && (
                    <Panel title="下达下一次随访安排">
                      {eventForm(
                        'followup_plan',
                        '乳腺随访与复查安排',
                        <label>
                          随访 / 复查时间
                          <input name="date" type="datetime-local" required />
                        </label>
                      )}
                    </Panel>
                  )}
                  <Panel title="患者症状反馈与复查记录">
                    {eventForm(
                      'feedback',
                      '患者随访反馈',
                      <>
                        <label>
                          关联随访计划
                          <select name="related_id">
                            <option value="">主动反馈</option>
                            {plans.map((item) => (
                              <option value={item.id} key={item.id}>
                                {item.title} ·{' '}
                                {item.detail.date &&
                                  formatDate(item.detail.date)}
                              </option>
                            ))}
                          </select>
                        </label>
                        <label>
                          疼痛程度（0–10）
                          <input
                            name="pain"
                            type="number"
                            min={0}
                            max={10}
                            required
                            defaultValue={0}
                          />
                        </label>
                      </>
                    )}
                  </Panel>
                  <Panel title="历史反馈与医生复评">
                    {feedback
                      .slice()
                      .reverse()
                      .map((item) => (
                        <div key={item.id}>
                          {eventCard(item)}
                          <span className="pt-tag">
                            {reviewed.has(item.id)
                              ? '医生已复评'
                              : '待医生复评'}
                          </span>
                          {clinician && !reviewed.has(item.id) && (
                            <form
                              className="pt-form bw-inline-review"
                              onSubmit={eventSubmit}
                            >
                              <input
                                type="hidden"
                                name="kind"
                                value="task_complete"
                              />
                              <input
                                type="hidden"
                                name="title"
                                value="医生随访复评"
                              />
                              <input
                                type="hidden"
                                name="related_id"
                                value={item.id}
                              />
                              <label>
                                复评意见
                                <textarea
                                  name="notes"
                                  required
                                  maxLength={2000}
                                />
                              </label>
                              <button
                                className="button button-secondary"
                                disabled={busy}
                              >
                                保存医生复评
                              </button>
                            </form>
                          )}
                        </div>
                      ))}
                    {events
                      .filter((item) => item.kind === 'task_complete')
                      .map(eventCard)}
                  </Panel>
                </>
              )}
              {tab === 'timeline' && (
                <>
                  <Panel title="诊疗时间线 · 医患共享">
                    <p>
                      以下记录来自 Python
                      后端持久化档案。患者自述、医生记录与仿真数据来源分别标示。
                    </p>
                    <div className="pt-filters">
                      <label>
                        记录类型
                        <select
                          value={kindFilter}
                          onChange={(e) => setKindFilter(e.target.value)}
                        >
                          <option value="all">全部类型</option>
                          {Object.entries(eventLabels).map(([key, label]) => (
                            <option value={key} key={key}>
                              {label}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label>
                        搜索时间线
                        <input
                          value={query}
                          onChange={(e) => setQuery(e.target.value)}
                          placeholder="名称、时间或说明"
                        />
                      </label>
                    </div>
                    {filteredEvents.map(eventCard)}
                    {!filteredEvents.length && (
                      <Empty
                        title="暂无匹配记录"
                        detail="保存症状、报告、计划或反馈后，会按时间显示在这里。"
                      />
                    )}
                  </Panel>
                  <Panel title="后端已有就诊与随访记录">
                    {data.timeline.encounters.map((item) => (
                      <article className="bw-event" key={item.id}>
                        <h3>检查登记 · {item.location_code || '未注明部位'}</h3>
                        <p>
                          {formatDate(item.captured_at)} · {item.images.length}{' '}
                          份影像 ·{' '}
                          {item.status === 'registered' ? '已登记' : '已评估'}
                        </p>
                      </article>
                    ))}
                    {data.timeline.followups.map((item) => (
                      <article className="bw-event" key={item.id}>
                        <h3>既有随访计划</h3>
                        <p>
                          {formatDate(item.scheduled_at)} ·{' '}
                          {item.status === 'completed' ? '已完成' : '待完成'}
                        </p>
                      </article>
                    ))}
                  </Panel>
                </>
              )}
              {tab === 'appointments' && (
                <>
                  <Panel title="就诊与复查安排">
                    <p>本页记录就诊意向与安排，尚未连接医院挂号或支付服务。</p>
                    {eventForm(
                      'appointment',
                      '乳腺专科就诊意向',
                      <label>
                        意向时间
                        <input type="datetime-local" name="date" required />
                      </label>
                    )}
                  </Panel>
                  <Panel title="我的就诊记录">
                    {events
                      .filter((item) => item.kind === 'appointment')
                      .slice()
                      .reverse()
                      .map((item) => (
                        <div key={item.id}>
                          {eventCard(item)}
                          {canceled.has(item.id) ? (
                            <span className="pt-tag">已取消</span>
                          ) : (
                            <button
                              className="pt-text-button"
                              disabled={busy}
                              onClick={() =>
                                void act(() =>
                                  breastApi(
                                    '/workflow/patients/' +
                                      selected +
                                      '/events',
                                    'POST',
                                    {
                                      kind: 'appointment_cancel',
                                      title: '取消就诊意向',
                                      notes: '用户取消本次就诊意向',
                                      related_id: item.id
                                    }
                                  )
                                )
                              }
                            >
                              取消本次意向
                            </button>
                          )}
                        </div>
                      ))}
                  </Panel>
                </>
              )}
              {tab === 'messages' && (
                <>
                  <Panel title="医患沟通">
                    <p>
                      留言进入当前统一患者档案，医生与患者可在各自账号下读取和回复。
                    </p>
                    {eventForm(
                      'message',
                      patientRole ? '患者留言' : '医生回复'
                    )}
                  </Panel>
                  <Panel title="历史沟通记录">
                    {events
                      .filter((item) => item.kind === 'message')
                      .map(eventCard)}
                    {!events.some((item) => item.kind === 'message') && (
                      <Empty
                        title="暂无留言"
                        detail="保存后会显示发送者角色和时间，不会自动生成医生回复。"
                      />
                    )}
                  </Panel>
                </>
              )}
              {tab === 'education' && (
                <Panel title="乳腺健康知识与资料">
                  <div className="pt-stack">
                    {[
                      '认识检查与医生诊断',
                      '了解病理与 ER / PR / HER2 / Ki-67',
                      '良性观察与复查沟通',
                      '治疗期间的信息记录',
                      '随访与康复的准备'
                    ].map((title, index) => (
                      <article className="bw-event" key={title}>
                        <h3>{title}</h3>
                        <p>
                          {
                            [
                              '检查资料、辅助提示与医生核实结论在档案中分别展示。请在复诊时向医生说明症状持续时间和变化。',
                              '本平台展示后端登记的受体、增殖指数和分子分型。字段的临床意义及治疗安排需由主管医生结合完整资料解读。',
                              '按已保存的医生计划准备资料，记录新的症状及上次检查信息。',
                              '在诊疗记录中查看授权医生维护的计划。患者可记录自己的身体感受，向团队反馈问题。',
                              '提前整理报告与问题，按随访计划记录症状、疼痛与活动变化。个人复查安排以主管团队为准。'
                            ][index]
                          }
                        </p>
                        <button
                          className="pt-text-button"
                          onClick={() => {
                            const next = favorite.includes(title)
                              ? favorite.filter((item) => item !== title)
                              : [...favorite, title]
                            setFavorite(next)
                            localStorage.setItem(
                              'breastcare.article-favorites',
                              JSON.stringify(next)
                            )
                          }}
                        >
                          {favorite.includes(title)
                            ? '已收藏 · 取消收藏'
                            : '收藏资料'}
                        </button>
                      </article>
                    ))}
                  </div>
                  <p className="pt-caption">
                    以上为平台使用和医患沟通说明，不包含个体诊疗建议。
                  </p>
                </Panel>
              )}
              {tab === 'notifications' && (
                <Panel title="消息与复诊提醒">
                  {plans.map(eventCard)}
                  {events
                    .filter((item) =>
                      ['task_complete', 'review', 'message'].includes(item.kind)
                    )
                    .slice()
                    .reverse()
                    .map(eventCard)}
                  {!plans.length &&
                    !events.some((item) =>
                      ['task_complete', 'review', 'message'].includes(item.kind)
                    ) && (
                      <Empty
                        title="暂无通知"
                        detail="医生计划、复评及医患留言会显示在这里。"
                      />
                    )}
                </Panel>
              )}
              {tab === 'account' && (
                <>
                  <Panel title="个人中心">
                    <dl className="pt-details">
                      <div>
                        <dt>当前身份</dt>
                        <dd>{roles[session.role]}</dd>
                      </div>
                      <div>
                        <dt>当前档案</dt>
                        <dd>{selected}</dd>
                      </div>
                      <div>
                        <dt>数据来源</dt>
                        <dd>本地虚构病例 / 软件工作流演示</dd>
                      </div>
                      <div>
                        <dt>我的收藏</dt>
                        <dd>{favorite.length} 篇资料，保存在当前浏览器</dd>
                      </div>
                    </dl>
                    <div className="pt-actions">
                      <Link
                        className="button button-secondary"
                        to={base + 'profile'}
                      >
                        健康档案
                      </Link>
                      <Link
                        className="button button-secondary"
                        to={base + 'timeline'}
                      >
                        诊疗时间线
                      </Link>
                      <button
                        className="button button-secondary"
                        onClick={() => {
                          sessionStorage.removeItem(BREAST_SESSION)
                          navigate(
                            patientRole ? '/patient/login' : '/staff/login'
                          )
                        }}
                      >
                        退出当前账号
                      </button>
                    </div>
                  </Panel>
                  <Panel title="隐私与权限">
                    <p>
                      患者只能访问自身档案，临床字段和医生计划仅由授权医生维护。会话过期后需要重新登录。请使用虚构资料演示。
                    </p>
                  </Panel>
                </>
              )}
            </div>
          )}
        </main>
        <footer className="pt-footer">
          MammoAxis · 乳衡智枢 · 乳腺肿瘤全程管理平台
          <span>检查评估 / 诊疗管理 / 随访康复</span>
        </footer>
      </div>
    </div>
  )
}

function ClinicalSummary({ profile }: { profile: BreastProfile }) {
  return (
    <dl className="bw-clinical-grid">
      {[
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
function ClinicalForm({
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
        <form className="pt-form" key={profile.patient_id} onSubmit={onSubmit}>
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
