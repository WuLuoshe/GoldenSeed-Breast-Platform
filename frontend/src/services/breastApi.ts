/// <reference types="vite/client" />
import { resolveMockResponse } from './mockDemoData'

export const demoFallbackEnabled = import.meta.env.VITE_DEMO_FALLBACK === 'true'
export const biradsRatings = ['0', '1', '2', '3', '4A', '4B', '4C', '5', '6'] as const

export type BreastProfile = {
  patient_id: string
  lesion_nature: 'pending' | 'benign' | 'malignant' | 'excluded'
  management_stage: string
  birads: (typeof biradsRatings)[number] | null
  updated_at?: string | null
  er_status: string | null
  er_percent: number | null
  pr_status: string | null
  pr_percent: number | null
  her2_status: string | null
  ki67_percent: number | null
  molecular_subtype: string | null
  pcr_response: string
  recurrence_risk_score: number | null
  recurrence_risk_level: string | null
  clinical_summary: string
  conflict_warnings?: { code: string; title: string; detail: string }[]
  patient_guidance?: { headline: string; summary: string; checklist: string[] }
}
export type DiseaseStage = 'STAGE_1' | 'STAGE_2' | 'STAGE_3' | 'CLOSED'
export type LesionType = 'PENDING' | 'BENIGN' | 'MALIGNANT' | 'EXCLUDED'

export type BreastCase = {
  id: string
  age: number
  sex: string
  name?: string | null
  attending_doctor?: string | null
  diseaseStage?: DiseaseStage
  lesionType?: LesionType
  profile: BreastProfile
}
export type WorkflowEvent = {
  id: string
  patient_id: string
  role: string
  kind: string
  title: string
  created_at: string
  detail: {
    notes: string
    date?: string
    pain?: number
    related_id?: string
    filename?: string
    mime?: string
    size_bytes?: number
    download_id?: string
  }
}
export type Workflow = {
  patient: {
    id: string
    age: number
    sex: string
    name?: string | null
    attending_doctor?: string | null
    risk_factors: Record<string, boolean>
  }
  profile: BreastProfile
  events: WorkflowEvent[]
  timeline: {
    encounters: {
      id: string
      captured_at: string
      location_code: string
      status: string
      images: { id: string }[]
    }[]
    followups: {
      id: string
      scheduled_at: string
      status: string
      followup_type: string
    }[]
  }
}
export const natureLabels: Record<string, string> = {
  pending: '诊断待定',
  benign: '确诊良性肿瘤',
  malignant: '确诊恶性肿瘤',
  excluded: '排除肿瘤'
}
export const lesionTypeLabels: Record<LesionType, string> = {
  PENDING: '待定',
  BENIGN: '良性',
  MALIGNANT: '恶性',
  EXCLUDED: '排除肿瘤'
}
export const diseaseStageLabels: Record<DiseaseStage, string> = {
  STAGE_1: '第一阶段：检查与诊断',
  STAGE_2: '第二阶段：治疗与评估',
  STAGE_3: '第三阶段：随访与康复',
  CLOSED: '本轮排查结束'
}
export function lesionTypeOf(profile: BreastProfile): LesionType {
  return profile.lesion_nature.toUpperCase() as LesionType
}
export function diseaseStageOf(profile: BreastProfile): DiseaseStage {
  if (profile.management_stage === 'closed' || profile.lesion_nature === 'excluded')
    return 'CLOSED'
  if (
    profile.management_stage === 'stage2_benign' ||
    profile.management_stage === 'stage2_malignant'
  )
    return 'STAGE_2'
  if (profile.management_stage === 'stage3_followup') return 'STAGE_3'
  return 'STAGE_1'
}
export function lesionNatureOf(lesionType: LesionType) {
  return lesionType.toLowerCase() as BreastProfile['lesion_nature']
}
export function managementStageOf(lesionType: LesionType) {
  if (lesionType === 'BENIGN') return 'stage2_benign'
  if (lesionType === 'MALIGNANT') return 'stage2_malignant'
  if (lesionType === 'EXCLUDED') return 'closed'
  return 'stage1_assessment'
}
export const stageLabels: Record<string, string> = {
  stage1_assessment: '检查与诊断评估',
  stage2_benign: '良性观察管理',
  stage2_malignant: '恶性诊疗管理',
  stage3_followup: '随访与康复',
  closed: '本轮排查结束'
}
export const eventLabels: Record<string, string> = {
  symptom: '症状建档',
  document: '检查资料',
  treatment: '治疗记录',
  wsi_mark: '切片标注',
  followup_plan: '随访安排',
  followup_cancelled: '随访计划取消',
  feedback: '患者反馈',
  review: '医生复评',
  message: '沟通记录',
  appointment: '就诊安排',
  appointment_cancel: '取消就诊',
  task_complete: '随访闭环确认'
}
export const BREAST_SESSION = 'breastcare.workflow.session'
export const BREAST_ADMIN_SESSION = 'breastcare.workflow.adminSession'
export type BreastSession = {
  access_token: string
  role: string
  patient_id?: string
  demo?: boolean
  localDemo?: boolean
}
export function readArticleFavorites(): string[] {
  try {
    const parsed = JSON.parse(localStorage.getItem('breastcare.article-favorites') || '[]')
    return Array.isArray(parsed) ? parsed.filter((x): x is string => typeof x === 'string') : []
  } catch {
    return []
  }
}

export function readBreastSession(): BreastSession | null {
  try {
    const value = JSON.parse(sessionStorage.getItem(BREAST_SESSION) || 'null')
    return value && typeof value.access_token === 'string' ? value : null
  } catch {
    return null
  }
}
export function readAdminReturnSession(): BreastSession | null {
  try {
    const value = JSON.parse(sessionStorage.getItem(BREAST_ADMIN_SESSION) || 'null')
    return value && value.role === 'admin' && typeof value.access_token === 'string' ? value : null
  } catch {
    return null
  }
}
const wsiCodes: Record<string, string> = {
  WSI_READER_UNAVAILABLE: 'OpenSlide 暂不可用',
  WSI_READ_ERROR: '切片格式不支持或文件无法读取',
  GENBIO_UNSUPPORTED_SLIDE: 'AI 暂不支持此切片格式',
  GENBIO_NOT_FOUND: 'AI 任务或热力图不存在',
  GENBIO_UNAVAILABLE: 'AI 服务暂不可用',
  WSI_NOT_FOUND: '切片不存在',
  WSI_TILE_NOT_FOUND: '切片图块不存在',
  INVALID_MARK: '标注参数超出切片范围',
  MARK_CONFLICT: '标注标识冲突',
  NOT_FOUND: '记录或标注不存在'
}

export async function checkWsiResponse(response: Response) {
  if (response.ok) return
  const body = await response.json().catch((error: unknown) => {
    if ((error as Error)?.name === 'AbortError') throw error
    return null
  })
  const code = body?.detail?.code
  const labels: Record<number, string> = {
    401: '登录已过期，请重新登录',
    403: '当前身份无权限访问此资源',
    404: '切片不存在',
    422: '参数或切片格式不支持',
    503: '切片服务暂不可用'
  }
  const status = response.status
  const reason = status !== 401 && status !== 403 && Object.hasOwn(wsiCodes, code)
    ? wsiCodes[code] : labels[status] || '请求失败'
  throw Object.assign(new Error(reason + '（HTTP ' + status + '）'), { status, code })
}

export function wsiErrorMessage(error: unknown) {
  if ((error as Error)?.name === 'AbortError') return ''
  if (error instanceof TypeError) return '网络连接失败，请检查网络和后端服务'
  if (error instanceof SyntaxError) return '服务返回的数据格式无效'
  return error instanceof Error ? error.message : '切片服务请求失败'
}

export async function breastApi<T>(
  path: string,
  method = 'GET',
  body?: unknown,
  signal?: AbortSignal,
  tokenOverride?: string
): Promise<T> {
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), 20000)
  const abort = () => controller.abort()
  if (signal?.aborted) abort()
  else signal?.addEventListener('abort', abort, { once: true })
  const session = tokenOverride === undefined ? readBreastSession() : null
  const token = tokenOverride ?? session?.access_token
  const mockSession = session?.localDemo || token?.startsWith('demo-fallback-')
  try {
    controller.signal.throwIfAborted()
    if (mockSession && path !== '/demo-session' && path !== '/auth/token') {
      const mock = demoFallbackEnabled ? resolveMockResponse(path, method, body) : undefined
      if (mock === undefined) throw new Error('本地演示不支持此操作，请连接后端后重新登录')
      return mock as T
    }
    const response = await fetch('/v1' + path, {
      method,
      signal: controller.signal,
      headers: {
        ...(token ? { Authorization: 'Bearer ' + token } : {}),
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {})
      },
      body: body === undefined ? undefined : JSON.stringify(body)
    })
    if (response.status === 401 && tokenOverride === undefined && !mockSession &&
        path !== '/auth/token' && path !== '/demo-session' &&
        typeof window !== 'undefined' && !/\/login\/?$/.test(window.location.pathname) &&
        token && token === readBreastSession()?.access_token) {
      sessionStorage.removeItem(BREAST_SESSION)
      sessionStorage.removeItem('breastcare.lastPatientId')
      window.dispatchEvent(new CustomEvent('breastcare:unauthorized'))
    }
    if (path.startsWith('/wsi/')) await checkWsiResponse(response)
    const result = response.ok ? await response.json() : await response.json().catch(() => null)
    if (!response.ok) {
      const labels: Record<number, string> = {
        401: '登录已过期，请重新登录',
        403: '当前身份无权执行此操作',
        404: '记录不存在或无权访问',
        409: '当前记录状态不支持此操作',
        413: '文件或请求过大',
        422: '请检查表单字段和文件格式',
        429: '操作过于频繁，请稍后重试'
      }
      throw Object.assign(
        new Error(labels[response.status] || result?.detail?.message || '服务暂时不可用'),
        { status: response.status, code: result?.detail?.code }
      )
    }
    return result as T
  } catch (error) {
    signal?.throwIfAborted()
    if (demoFallbackEnabled && path === '/demo-session' && (!token || mockSession)) {
      const mock = resolveMockResponse(path, method, body)
      if (mock !== undefined) {
        console.warn(
          '[演示兜底] 后端接口不可用，已切换为本地演示数据：',
          method,
          path,
          error
        )
        return mock as T
      }
    }
    if (
      error instanceof TypeError ||
      (error instanceof DOMException && error.name === 'AbortError')
    )
      throw new Error('连接后端服务失败，请检查网络或确认后台服务已启动')
    throw error
  } finally {
    signal?.removeEventListener('abort', abort)
    clearTimeout(timeout)
  }
}
