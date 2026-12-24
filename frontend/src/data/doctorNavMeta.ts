// 医生工作台导航元数据：仅包含模块标识与名称，不含图标或 React 依赖。
// authRoutes.ts 会引用本文件生成页面标题，所以这里必须保持无副作用、无组件导入。

export const DOCTOR_WORKSPACE_PATH = '/doctor/workspace'
export const DOCTOR_PATIENTS_PATH = '/doctor/patients'
export const DOCTOR_PATIENTS_NEW_PATH = '/doctor/patients/new'
export const DOCTOR_SCREENING_PATH = '/doctor/screening'
export const DOCTOR_SCREENING_NEW_PATH = '/doctor/screening/new'
export const DOCTOR_HOME_LABEL = '工作台'
export const DOCTOR_HOME_TITLE = '医生工作台'

// 八个一级导航中，除“工作台”之外的七个，在本阶段均为“规划中”模块。
export const DOCTOR_MODULES = [
  { id: 'patients', label: '患者中心' },
  { id: 'screening', label: '检查与诊断评估' },
  { id: 'diagnosis', label: '按病变性质管理' },
  { id: 'rehabilitation', label: '随访与康复' },
  { id: 'imaging-reports', label: '影像与报告' },
  { id: 'messages', label: '消息通知' },
  { id: 'settings', label: '系统设置' }
] as const

export type DoctorModuleId = (typeof DOCTOR_MODULES)[number]['id']
export type DoctorNavKey = 'home' | DoctorModuleId

export function isDoctorModule(value: unknown): value is DoctorModuleId {
  return DOCTOR_MODULES.some(module => module.id === value)
}

export function doctorModuleLabel(id: DoctorModuleId): string {
  return DOCTOR_MODULES.find(module => module.id === id)?.label ?? DOCTOR_HOME_LABEL
}

// 未知或缺失的 module 参数一律回退到工作台首页（返回 null）。
export function doctorModuleFromSearch(search: string): DoctorModuleId | null {
  const value = new URLSearchParams(search).get('module')
  return isDoctorModule(value) ? value : null
}

export function doctorModulePath(id: DoctorModuleId | null): string {
  return id ? `${DOCTOR_WORKSPACE_PATH}?module=${id}` : DOCTOR_WORKSPACE_PATH
}

export function doctorPatientRecordPath(patientId: string): string {
  return `${DOCTOR_PATIENTS_PATH}/${patientId}`
}

export function doctorScreeningRecordPath(recordId: string): string {
  return `${DOCTOR_SCREENING_PATH}/${recordId}`
}

// 侧边栏统一取路径：患者中心在第三批已是真实路由，不再走 ?module= 占位。
export function doctorNavPath(key: DoctorNavKey): string {
  if (key === 'home') return DOCTOR_WORKSPACE_PATH
  if (key === 'patients') return DOCTOR_PATIENTS_PATH
  // 检查与诊断评估自第四批开放为真实路由，不再走 ?module= 占位。
  if (key === 'screening') return DOCTOR_SCREENING_PATH
  return doctorModulePath(key)
}

// 页面标题（不含“ · MammoAxis · 乳衡智枢”后缀，后缀由 authPageTitle 统一追加）。
export function doctorPageTitle(search: string): string {
  const id = doctorModuleFromSearch(search)
  return id ? `${doctorModuleLabel(id)}（规划中）` : DOCTOR_HOME_TITLE
}
