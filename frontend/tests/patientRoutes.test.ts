import { describe, expect, it } from 'vitest'
import { authPageTitle } from '../src/services/authRoutes'
import { doctorNavPath } from '../src/data/doctorNavMeta'
import type { DoctorNavKey } from '../src/data/doctorNavMeta'

const doctor = { role: 'doctor', profileConfirmed: false } as const
const imaging = { role: 'imaging', profileConfirmed: false } as const

describe('患者中心路由标题与导航路径', () => {
  it('三条路由使用独立标题', () => {
    expect(authPageTitle('/doctor/patients', '', doctor)).toBe('患者中心 · MammoAxis · 乳衡智枢')
    expect(authPageTitle('/doctor/patients/new', '', doctor)).toBe('新增患者 · MammoAxis · 乳衡智枢')
    expect(authPageTitle('/doctor/patients/DEMO-P103', '', doctor)).toBe('患者档案 · MammoAxis · 乳衡智枢')
  })

  it('非医生会话标题为无权限访问', () => {
    expect(authPageTitle('/doctor/patients', '', imaging)).toBe('无权限访问 · MammoAxis · 乳衡智枢')
  })

  // 第四批起检查与诊断评估开放为真实路由；其余未开放模块仍走 ?module= 占位。
  it('侧边栏患者中心与癌前筛查指向真实路由，其余模块仍走 ?module=', () => {
    expect(doctorNavPath('patients' as DoctorNavKey)).toBe('/doctor/patients')
    expect(doctorNavPath('home' as DoctorNavKey)).toBe('/doctor/workspace')
    expect(doctorNavPath('screening' as DoctorNavKey)).toBe('/doctor/screening')
    expect(doctorNavPath('diagnosis' as DoctorNavKey)).toBe('/doctor/workspace?module=diagnosis')
  })
})
