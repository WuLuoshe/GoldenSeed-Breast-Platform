import { describe, expect, it } from 'vitest'
import { authPageTitle, createDemoSession, demoDestination, helpContext, helpReturnPath, loginPath, loginPreset, LOGIN_ENTRY_PATH } from '../src/services/authRoutes'

describe('第二轮登录入口及角色流程', () => {
  it('统一入口中立，两类登录保持独立', () => {
    expect(LOGIN_ENTRY_PATH).toBe('/login')
    expect(loginPath('staff')).toBe('/staff/login')
    expect(loginPath('patient')).toBe('/patient/login')
  })
  it('首次患者去确认，已确认患者和两类工作人员去自己的工作台', () => {
    expect(demoDestination(createDemoSession('patient', false))).toBe('/patient/confirm-profile')
    expect(demoDestination(createDemoSession('patient', true))).toBe('/patient/workspace')
    expect(demoDestination(createDemoSession('doctor', true))).toBe('/doctor/workspace')
    expect(demoDestination(createDemoSession('imaging', true))).toBe('/imaging/workspace')
    expect(createDemoSession('doctor', true).profileConfirmed).toBe(false)
  })
  it('演示预填只接受入口内置角色，不接受任意账号或跨入口角色', () => {
    expect(loginPreset('doctor', 'staff')).toBe('doctor')
    expect(loginPreset('imaging', 'staff')).toBe('imaging')
    expect(loginPreset('patient', 'patient')).toBe('patient')
    expect(loginPreset('doctor', 'patient')).toBeNull()
    expect(loginPreset('patient', 'staff')).toBeNull()
    expect(loginPreset('user@hospital.test', 'staff')).toBeNull()
  })
  it('帮助链接归一化未知参数，忽略任意返回网址', () => {
    expect(helpContext(new URLSearchParams('from=patient&topic=password&return=https://example.com'))).toEqual({ audience: 'patient', topic: 'password' })
    expect(helpContext(new URLSearchParams('from=invalid&topic=unknown'))).toEqual({ audience: 'staff', topic: 'access' })
  })
  it('密码帮助回原入口，资料帮助优先回患者确认，邀请帮助回邀请', () => {
    expect(helpReturnPath('staff', 'password', null)).toBe('/staff/login')
    expect(helpReturnPath('patient', 'password', null)).toBe('/patient/login')
    expect(helpReturnPath('patient', 'profile', {role:'patient',profileConfirmed:false})).toBe('/patient/confirm-profile')
    expect(helpReturnPath('patient', 'profile', {role:'doctor',profileConfirmed:false})).toBe('/patient/login')
    expect(helpReturnPath('patient', 'invitation', null)).toBe('/patient/invitation')
  })
  it('所有登录相关路由都有专属标题，包含帮助语境与角色', () => {
    for (const [path, search, title] of [
      ['/login','','选择登录入口'],
      ['/staff/login','','工作人员登录'],
      ['/patient/login','','患者登录'],
      ['/patient/invitation','','患者邀请与激活演示'],
      ['/patient/confirm-profile','','确认演示资料'],
      ['/help/access','?from=staff&topic=password','工作人员密码帮助'],
      ['/help/access','?from=patient&topic=password','患者密码帮助'],
      ['/help/access','?from=patient&topic=profile','演示资料核对帮助'],
    ]) expect(authPageTitle(path, search, null)).toBe(title + ' · MammoAxis · 乳衡智枢')
    expect(authPageTitle('/doctor/workspace','',{role:'doctor',profileConfirmed:false})).toBe('医生工作台 · MammoAxis · 乳衡智枢')
    expect(authPageTitle('/imaging/workspace','',{role:'imaging',profileConfirmed:false})).toBe('医学影像工作人员工作台 · MammoAxis · 乳衡智枢')
    expect(authPageTitle('/patient/workspace','',{role:'patient',profileConfirmed:true})).toBe('患者工作台 · MammoAxis · 乳衡智枢')
  })
  it('跨角色访问及资料确认的无权限页标题不会伪装为正常工作台', () => {
    for(const requested of ['doctor','imaging','patient']) for(const current of ['doctor','imaging','patient'] as const) {
      if(requested!==current) expect(authPageTitle('/'+requested+'/workspace','',{role:current,profileConfirmed:false})).toBe('无权限访问 · MammoAxis · 乳衡智枢')
    }
    expect(authPageTitle('/patient/confirm-profile','',{role:'doctor',profileConfirmed:false})).toBe('无权限访问 · MammoAxis · 乳衡智枢')
    expect(authPageTitle('/access-denied','',null)).toBe('无权限访问 · MammoAxis · 乳衡智枢')
  })
})

