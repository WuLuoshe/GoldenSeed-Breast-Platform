import { useLayoutEffect, useRef, useState } from 'react'
import type {
  Dispatch,
  FormEvent,
  ReactNode,
  SetStateAction
} from 'react'
import {
  Link,
  NavLink,
  useLocation,
  useNavigate,
  useParams,
  Outlet,
  useOutletContext
} from 'react-router-dom'
import { planRequest, type PlanRequest } from '../services/followupModel'
import { Empty, Panel } from '../components/patient/PatientUi'
import PatientContextBar from '../components/PatientContextBar'
import WorkflowStepper from '../components/WorkflowStepper'
import EventCard from '../components/workflow/EventCard'
import {
  breastApi,
  diseaseStageOf,
  lesionTypeOf,
  readBreastSession
} from '../services/breastApi'
import type {
  BreastCase,
  BreastProfile,
  BreastSession,
  Workflow,
  WorkflowEvent
} from '../services/breastApi'
import { usePatientRecord } from '../hooks/usePatientRecord'
import {
  followupPlansFromEvents,
  patientFeedbackFromEvents,
  recurrenceRiskOf
} from '../services/followupModel'
import { canOpenTab, formatDate, patientBasePath } from './workflowConfig'
import type { CurrentPatient } from './workflowConfig'
import { useRoleWorkflow } from './WorkflowLayout'

type UploadState = {
  filename: string
  mime: string
  content: string
}

export class ReportReader {
  private reader?: FileReader
  private sequence = 0
  private patientId = ''

  cancel() {
    this.sequence++
    this.reader?.abort()
    this.reader = undefined
  }

  bind(patientId: string) {
    this.cancel()
    this.patientId = patientId
  }

  read(patientId: string, file: File, finish: (data: UploadState | null) => void) {
    this.cancel()
    if (patientId !== this.patientId) return
    const sequence = this.sequence
    const reader = this.reader = new FileReader()
    const complete = (data: UploadState | null) => {
      if (sequence !== this.sequence || patientId !== this.patientId || reader !== this.reader) return
      this.reader = undefined
      finish(data)
    }
    reader.onerror = () => complete(null)
    reader.onload = () => complete({
      filename: file.name,
      mime: file.type,
      content: String(reader.result).split(',')[1]
    })
    reader.readAsDataURL(file)
  }
}

export type PatientOutletContext = {
  session: BreastSession
  patientRole: boolean
  clinician: boolean
  base: string
  patients: BreastCase[]
  refreshPatients: () => Promise<boolean>
  patientId: string
  patientBase: string
  currentPatient: CurrentPatient
  refreshPatient: () => Promise<boolean>
  updateProfile: (payload: Record<string, unknown>) => Promise<BreastProfile>
  data: Workflow
  profile: BreastProfile
  events: WorkflowEvent[]
  plans: WorkflowEvent[]
  feedback: WorkflowEvent[]
  canceled: Set<string | undefined>
  reviewed: Set<string | undefined>
  filteredEvents: WorkflowEvent[]
  query: string
  setQuery: Dispatch<SetStateAction<string>>
  kindFilter: string
  setKindFilter: Dispatch<SetStateAction<string>>
  reading: boolean
  upload: UploadState | null
  favorite: string[]
  setFavorite: Dispatch<SetStateAction<string[]>>
  busy: boolean
  act: (
    action: () => Promise<unknown>,
    message?: string
  ) => Promise<'synced' | 'saved' | undefined>
  eventSubmit: (event: FormEvent<HTMLFormElement>) => Promise<void>
  uploadFile: (file?: File) => Promise<void>
  saveProfile: (event: FormEvent<HTMLFormElement>) => void
  eventForm: (kind: string, title: string, children?: ReactNode) => ReactNode
  eventCard: (item: WorkflowEvent) => ReactNode
  logout: () => void
}

export function useWorkflow() {
  return useOutletContext<PatientOutletContext>()
}

export async function submitWorkflowEvent(
  pending: { current: Map<string, PlanRequest> | null },
  patientId: string,
  payload: Record<string, unknown>,
  post: (body: Record<string, unknown>) => Promise<unknown>
) {
  // Keep form identity across record refreshes. Each inline review has its own feedback ID.
  const formKey = JSON.stringify([patientId, payload.kind, payload.related_id])
  const requests = pending.current ??= new Map<string, PlanRequest>()
  const request = planRequest(requests.get(formKey) ?? null, patientId, payload)
  requests.set(formKey, request)
  await post({ ...payload, request_id: request.id })
  // Acknowledged writes are complete even if refreshing the record later fails.
  if (requests.get(formKey) === request) requests.delete(formKey)
}

export default function PatientLayout() {
  const role = useRoleWorkflow()
  const { patientId = '' } = useParams<{ patientId: string }>()
  const location = useLocation()
  const navigate = useNavigate()
  const { data: loadedData, loading, error, reload, applyProfile } =
    usePatientRecord(patientId)
  const data =
    loadedData && loadedData.patient.id === patientId ? loadedData : null
  const [actionError, setActionError] = useState('')
  const [notice, setNotice] = useState('')
  const [syncPending, setSyncPending] = useState(false)
  const [busy, setBusy] = useState(false)
  const lock = useRef(false)
  const pendingEvent = useRef<Map<string, PlanRequest> | null>(null)
  const recordVersion = useRef(0)
  const view = useRef(0)
  const [query, setQuery] = useState('')
  const [kindFilter, setKindFilter] = useState('all')
  const [upload, setUpload] = useState<UploadState | null>(null)
  const [reader] = useState(() => new ReportReader())
  const [reading, setReading] = useState(false)
  useLayoutEffect(() => {
    // Tabs share one patient record, including unacknowledged writes and sync state.
    pendingEvent.current = null
    setSyncPending(false)
    return () => { recordVersion.current++ }
  }, [patientId])
  useLayoutEffect(() => {
    view.current++
    setNotice('')
    setActionError('')
    reader.bind(patientId)
    setReading(false)
    setUpload(null)
    return () => {
      view.current++
      reader.cancel()
    }
  }, [reader, patientId, location.pathname])

  const [favorite, setFavorite] = useState(() => {
    try {
      return JSON.parse(
        localStorage.getItem('breastcare.article-favorites') || '[]'
      ) as string[]
    } catch {
      return []
    }
  })

  async function updateProfile(payload: Record<string, unknown>) {
    const saved = await breastApi<BreastProfile>(
      '/patients/' + patientId + '/breast-profile', 'PUT', payload
    )
    applyProfile(saved)
    return saved
  }

  async function syncRecord(version = recordVersion.current) {
    if (version !== recordVersion.current) return false
    const results = await Promise.allSettled([reload(), role.refreshPatients()])
    const synced = results.every(result => result.status === 'fulfilled' && result.value)
    if (version !== recordVersion.current) return false
    setSyncPending(!synced)
    return synced
  }

  async function retrySync() {
    if (lock.current) return
    const current = view.current
    lock.current = true
    setBusy(true)
    try {
      if (await syncRecord() && current === view.current) setNotice('患者档案和列表已同步')
    } finally {
      lock.current = false
      setBusy(false)
    }
  }

  async function act(
    action: () => Promise<unknown>,
    message = '记录已保存，统一档案与时间线已更新'
  ) {
    if (lock.current) return
    const current = view.current
    const version = recordVersion.current
    lock.current = true
    setBusy(true)
    setActionError('')
    setNotice('')
    try {
      await action()
      const synced = await syncRecord(version)
      if (current !== view.current) return
      if (!synced) return 'saved' as const
      setNotice(
        role.session.localDemo ||
          role.session.access_token.startsWith('demo-fallback-')
          ? '已在本地保存，未写入服务器'
          : message
      )
      return 'synced' as const
    } catch (failure) {
      if (current !== view.current) return
      setActionError('保存失败，' + (failure as Error).message)
      if (!readBreastSession())
        navigate(
          role.patientRole ? '/patient/login' : '/staff/login'
        )
    } finally {
      lock.current = false
      setBusy(false)
    }
  }

  async function eventSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (lock.current) return
    const form = event.currentTarget
    const values = Object.fromEntries(new FormData(form))
    const payload: Record<string, unknown> = { ...values }
    if (payload.pain !== undefined) payload.pain = Number(payload.pain)
    if (payload.date) {
      const date = new Date(String(payload.date))
      if (!Number.isFinite(date.getTime()) || date.getUTCFullYear() < 1 || date.getUTCFullYear() > 9999) {
        setActionError('请填写有效的日期和时间')
        return
      }
      payload.date = date.toISOString()
    } else delete payload.date
    if (!payload.related_id) delete payload.related_id
    if (values.kind === 'document') {
      if (reading || !upload) return
      Object.assign(payload, upload)
    }
    if (
      await act(() => submitWorkflowEvent(pendingEvent, patientId, payload, body =>
        breastApi('/workflow/patients/' + patientId + '/events', 'POST', body)
      ))
    ) {
      form.reset()
      setUpload(null)
    }
  }

  async function uploadFile(file?: File) {
    reader.cancel()
    setReading(false)
    setActionError('')
    setUpload(null)
    if (!file) return
    if (
      !['image/jpeg', 'image/png', 'application/pdf'].includes(file.type) ||
      !file.size ||
      file.size > 512 * 1024
    ) {
      setActionError('请选择不超过 512 KB 的 PNG、JPEG 或 PDF 演示资料')
      return
    }
    setReading(true)
    reader.read(patientId, file, data => {
      setReading(false)
      if (!data) setActionError('文件读取失败，请重试')
      setUpload(data)
    })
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
      () => updateProfile(payload),
      '医生复核档案已保存，患者端可读取最新状态'
    )
  }

  const caseItem = role.patients.find((item) => item.id === patientId)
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
        (item.title + item.detail.notes + formatDate(item.created_at)).includes(
          query.trim()
        )
    )
    .slice()
    .reverse()

  function eventForm(kind: string, title: string, children?: ReactNode) {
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
          disabled={busy || (kind === 'document' && (reading || !upload))}
        >
          {busy ? '正在保存…' : '保存记录'}
        </button>
      </form>
    )
  }

  function eventCard(item: WorkflowEvent) {
    return (
      <EventCard
        key={item.id}
        compact={/\/(timeline|treatment|stage2)\/?$/.test(location.pathname) && role.patientRole}
        notification={location.pathname.endsWith('/notifications')}
        event={item}
        patientId={patientId}
        onError={setActionError}
      />
    )
  }

  const followupView = role.clinician && /\/(followup|stage3)\/?$/.test(location.pathname)
  const patientBase = patientBasePath(role.base, patientId)
  const currentError = actionError || error
  const currentStage = profile
    ? diseaseStageOf(profile)
    : caseItem
      ? diseaseStageOf(caseItem.profile)
      : 'STAGE_1'
  const outletContext: PatientOutletContext | null = data
    ? {
        session: role.session,
        patientRole: role.patientRole,
        clinician: role.clinician,
        base: role.base,
        patients: role.patients,
        refreshPatients: role.refreshPatients,
        patientId,
        patientBase,
        currentPatient: {
          ...data.patient,
          diseaseStage: diseaseStageOf(data.profile),
          lesionType: lesionTypeOf(data.profile),
          followupPlans: followupPlansFromEvents(events),
          patientFeedback: patientFeedbackFromEvents(events),
          recurrenceRisk: recurrenceRiskOf(data.profile)
        },
        refreshPatient: reload,
        updateProfile,
        data,
        profile: data.profile,
        events,
        plans,
        feedback,
        canceled,
        reviewed,
        filteredEvents,
        query,
        setQuery,
        kindFilter,
        setKindFilter,
        reading,
        upload,
        favorite,
        setFavorite,
        busy,
        act,
        eventSubmit,
        uploadFile,
        saveProfile,
        eventForm,
        eventCard,
        logout: role.logout
      }
    : null

  return (
    <>
      <PatientContextBar
        currentPatient={data?.patient || caseItem || null}
        profile={profile || caseItem?.profile || null}
        patients={role.patients}
        disabled={role.patientRole || busy}
        patientRole={role.patientRole}
      />
      {role.clinician && <nav className="doctor-patient-tabs" aria-label="当前患者功能">
        <Link to="/doctor/patients">‹ 患者管理</Link>
        {[
          ['profile', '临床档案'], ['screening', '诊断评估'], ['reports', '检查资料'],
          ['timeline', '诊疗时间线'], ['treatment', '治疗记录'], ['followup', '随访计划'],
          ['appointments', '就诊记录'], ['messages', '患者留言'], ['education', '患者宣教资料']
        ].map(([path, label]) => <NavLink key={path} to={patientBase + path}>{label}</NavLink>)}
      </nav>}
      {followupView ? <details className="review-tools">
        <summary>当前诊疗阶段与检查工具</summary>
        <WorkflowStepper currentStage={currentStage} />
        {canOpenTab(role.session.role, 'ocr') && <div className="pt-actions">
          <Link to={patientBase + 'viewer'}>打开病理阅片</Link>
          <Link to={patientBase + 'ocr'}>报告文字提取</Link>
        </div>}
      </details> : <WorkflowStepper currentStage={currentStage} />}
      {!followupView && canOpenTab(role.session.role, 'ocr') && (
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
      )}
      {currentError && (
        <p role="alert" className="pt-error">
          {currentError}
        </p>
      )}
      {syncPending && (
        <div role="alert" className="pt-error">
          保存成功，但档案或患者列表同步失败。请重新刷新，无需重复提交。
          <button className="button button-secondary" disabled={busy} onClick={retrySync}>
            重新刷新
          </button>
        </div>
      )}
      {notice && (
        <p role="status" className="pt-success pt-feedback">
          {notice}
        </p>
      )}
      {loading && !data ? (
        <Panel>
          <p role="status">正在连接统一患者档案…</p>
        </Panel>
      ) : !data || !outletContext ? (
        <Panel>
          <Empty
            title="无法访问该患者档案"
            detail={
              currentError ||
              '该患者不存在、已归档或当前身份无权访问。请从患者列表重新选择。'
            }
          />
          <button
            className="button button-secondary"
            onClick={() =>
              navigate(
                canOpenTab(role.session.role, 'patients')
                  ? role.base + 'patients'
                  : role.base + 'workspace'
              )
            }
          >
            {role.patientRole
              ? '返回健康概览'
              : canOpenTab(role.session.role, 'patients')
                ? '返回患者列表'
                : '返回工作台'}
          </button>
        </Panel>
      ) : (
        <div className="pt-stack">
          <Outlet context={outletContext} />
        </div>
      )}
    </>
  )
}
