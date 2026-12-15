import { describe, expect, it } from 'vitest'
import { authenticateDemo, canAccess, demoAdapter, parseSession, rememberedAccount, workspacePath } from '../src/services/demoAdapter'

describe('模拟身份与未来真实认证的边界', () => {
  it('离开登录入口时取消等待，旧尝试不得再提供身份结果', async () => {
    const controller = new AbortController()
    const pending = demoAdapter.login('demo.doctor', 'demo123', 'staff', controller.signal)
    controller.abort()
    await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
  })
  it('演示账号从工作人员入口识别医生与影像人员', () => {
    expect(authenticateDemo('demo.doctor', 'demo123', 'staff')?.role).toBe('doctor')
    expect(authenticateDemo('demo.imaging', 'demo123', 'staff')?.role).toBe('imaging')
  })
  it('患者账号不能从工作人员入口进入', () => {
    expect(authenticateDemo('demo.patient', 'demo123', 'staff')).toBeNull()
    expect(authenticateDemo('demo.doctor', 'demo123', 'patient')).toBeNull()
  })
  it('空账号、未知账号、错误密码都失败且不返回账号存在信息', () => {
    for (const [account, password] of [['', ''], ['unknown', 'demo123'], ['demo.doctor', 'wrong']]) {
      expect(authenticateDemo(account, password, 'staff')).toBeNull()
    }
  })
  it('患者首次登录需要资料确认', () => {
    expect(authenticateDemo('demo.patient', 'demo123', 'patient')).toEqual({ role: 'patient', profileConfirmed: false })
  })
  it('各演示角色只能访问自身工作台', () => {
    expect(canAccess('patient', 'doctor')).toBe(false)
    expect(canAccess('imaging', 'doctor')).toBe(false)
    expect(canAccess('doctor', 'doctor')).toBe(true)
    expect(canAccess(null, 'patient')).toBe(false)
  })
  it('本地恢复只接受合法演示角色和布尔确认状态，忽略其他字段', () => {
    expect(parseSession('invalid')).toBeNull()
    expect(parseSession('{"role":"admin"}')).toBeNull()
    expect(parseSession('{"role":"patient","profileConfirmed":"false"}')).toBeNull()
    expect(parseSession('{"role":"doctor","profileConfirmed":false,"password":"secret"}')).toEqual({ role: 'doctor', profileConfirmed: false })
  })
  it('记住账号只允许内置演示账号，不保存任何真实输入', () => {
    expect(rememberedAccount('demo.doctor', true)).toBe('demo.doctor')
    expect(rememberedAccount('someone@hospital.cn', true)).toBe('')
    expect(rememberedAccount('demo.patient', false)).toBe('')
  })
  it('角色指向明确独立的占位入口', () => {
    expect(workspacePath('doctor')).toBe('/doctor/workspace')
    expect(workspacePath('imaging')).toBe('/imaging/workspace')
    expect(workspacePath('patient')).toBe('/patient/workspace')
  })
})

