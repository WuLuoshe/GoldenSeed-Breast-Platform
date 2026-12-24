import { describe, expect, it } from 'vitest'
import { authPageTitle, createDemoSession } from '../src/services/authRoutes'
import { doctorNavGroups } from '../src/data/doctorNav'
import {
  DOCTOR_SCREENING_NEW_PATH,
  DOCTOR_SCREENING_PATH,
  doctorNavPath,
  doctorScreeningRecordPath
} from '../src/data/doctorNavMeta'

const doctor = createDemoSession('doctor', false)
const imaging = createDemoSession('imaging', false)

describe('筛查导航路径', () => {
  it('screening 导航取真实路由而非占位 query', () => {
    expect(DOCTOR_SCREENING_PATH).toBe('/doctor/screening')
    expect(DOCTOR_SCREENING_NEW_PATH).toBe('/doctor/screening/new')
    expect(doctorNavPath('screening')).toBe('/doctor/screening')
    expect(doctorScreeningRecordPath('DEMO-S101')).toBe('/doctor/screening/DEMO-S101')
  })

  it('患者中心路径保持不变', () => {
    expect(doctorNavPath('patients')).toBe('/doctor/patients')
    expect(doctorNavPath('home')).toBe('/doctor/workspace')
  })

  it('侧边栏筛查项开放、其余模块仍为规划中', () => {
    const items = doctorNavGroups.flatMap(group => group.items)
    expect(items.find(item => item.key === 'screening')?.status).toBe('open')
    expect(items.find(item => item.key === 'diagnosis')?.status).toBe('planned')
    expect(items.find(item => item.key === 'patients')?.status).toBe('open')
  })
})

describe('筛查页面标题与角色保护标题', () => {
  it('医生会话下三条路径标题正确', () => {
    expect(authPageTitle('/doctor/screening', '', doctor)).toBe('检查与诊断评估 · MammoAxis · 乳衡智枢')
    expect(authPageTitle('/doctor/screening/new', '', doctor)).toBe('新建筛查记录 · MammoAxis · 乳衡智枢')
    expect(authPageTitle('/doctor/screening/DEMO-S101', '', doctor)).toBe('筛查记录详情 · MammoAxis · 乳衡智枢')
  })

  it('new 不被记录正则吞掉', () => {
    expect(authPageTitle('/doctor/screening/new', '', doctor)).not.toBe('筛查记录详情 · MammoAxis · 乳衡智枢')
  })

  it('非医生角色为无权限标题', () => {
    expect(authPageTitle('/doctor/screening', '', imaging)).toBe('无权限访问 · MammoAxis · 乳衡智枢')
    expect(authPageTitle('/doctor/screening/DEMO-S101', '', imaging)).toBe('无权限访问 · MammoAxis · 乳衡智枢')
  })

  it('未登录标题沿用页面名（跳转由路由保护层负责）', () => {
    expect(authPageTitle('/doctor/screening', '', null)).toBe('检查与诊断评估 · MammoAxis · 乳衡智枢')
  })
})
