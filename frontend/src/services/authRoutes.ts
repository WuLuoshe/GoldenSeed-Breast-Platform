import { isRole, roleNames, workspacePath } from './demoAdapter'
import type { DemoSession, LoginAudience, Role } from './demoAdapter'
import {
  DOCTOR_PATIENTS_NEW_PATH,
  DOCTOR_PATIENTS_PATH,
  DOCTOR_SCREENING_NEW_PATH,
  DOCTOR_SCREENING_PATH,
  doctorPageTitle
} from '../data/doctorNavMeta'

export const LOGIN_ENTRY_PATH = '/login'
export type HelpTopic = 'access' | 'password' | 'profile' | 'invitation'
export function loginPath(audience: LoginAudience): string { return audience === 'patient' ? '/patient/login' : '/staff/login' }
export function createDemoSession(role: Role, patientConfirmed: boolean): DemoSession {
  return { role, profileConfirmed: role === 'patient' && patientConfirmed }
}
export function demoDestination(session: DemoSession): string {
  return session.role === 'patient' && !session.profileConfirmed ? '/patient/confirm-profile' : workspacePath(session.role)
}
export function loginPreset(value: string | null, audience: LoginAudience): Role | null {
  return isRole(value) && (value === 'patient') === (audience === 'patient') ? value : null
}
export function helpContext(params: URLSearchParams): { audience: LoginAudience; topic: HelpTopic } {
  const value = params.get('topic')
  return {
    audience: params.get('from') === 'patient' ? 'patient' : 'staff',
    topic: value === 'password' || value === 'profile' || value === 'invitation' ? value : 'access'
  }
}
export function helpReturnPath(audience: LoginAudience, topic: HelpTopic, session: DemoSession | null): string {
  if (topic === 'profile' && session?.role === 'patient') return demoDestination(session)
  if (topic === 'invitation') return '/patient/invitation'
  return loginPath(audience)
}
export function authPageTitle(path: string, search: string, session: DemoSession | null): string {
  let title = '登录与角色演示'
  if (path === LOGIN_ENTRY_PATH) title = '选择登录入口'
  else if (path === '/staff/login') title = '工作人员登录'
  else if (path === '/patient/login') title = '患者登录'
  else if (path === '/patient/invitation') title = '患者邀请与激活演示'
  else if (path === '/patient/confirm-profile') title = session && session.role !== 'patient' ? '无权限访问' : '确认演示资料'
  else if (path === '/access-denied') title = '无权限访问'
  else if (path === '/help/access') {
    const { audience, topic } = helpContext(new URLSearchParams(search))
    title = topic === 'password' ? (audience === 'patient' ? '患者密码帮助' : '工作人员密码帮助')
      : topic === 'profile' ? '演示资料核对帮助'
      : topic === 'invitation' ? '患者邀请与激活帮助'
      : audience === 'patient' ? '患者登录帮助' : '工作人员登录帮助'
  } else {
    // 筛查三条路由：先判 new，再判记录正则，避免 new 被当作 recordId（第三批同款做法）。
    const screeningRecordMatch = path !== DOCTOR_SCREENING_NEW_PATH && /^\/doctor\/screening\/[^/]+$/.test(path)
    if (path === DOCTOR_SCREENING_PATH || path === DOCTOR_SCREENING_NEW_PATH || screeningRecordMatch) {
      if (session && session.role !== 'doctor') title = '无权限访问'
      else title = path === DOCTOR_SCREENING_PATH ? '检查与诊断评估' : path === DOCTOR_SCREENING_NEW_PATH ? '新建筛查记录' : '筛查记录详情'
    } else {
    const patientRecordMatch = /^\/doctor\/patients\/[^/]+$/.test(path)
    if (path === DOCTOR_PATIENTS_PATH || path === DOCTOR_PATIENTS_NEW_PATH || patientRecordMatch) {
      if (session && session.role !== 'doctor') title = '无权限访问'
      else title = path === DOCTOR_PATIENTS_PATH ? '患者中心' : path === DOCTOR_PATIENTS_NEW_PATH ? '新增患者' : '患者档案'
    } else {
    const match = path.match(/^\/(doctor|imaging|patient)\/workspace$/)
    if (match && isRole(match[1])) {
      if (session && session.role !== match[1]) title = '无权限访问'
      else if (match[1] === 'doctor') title = doctorPageTitle(search)
      else title = roleNames[match[1]] + '工作台'
    } else title = '页面未找到'
    }
    }
  }
  return title + ' · MammoAxis · 乳衡智枢'
}

