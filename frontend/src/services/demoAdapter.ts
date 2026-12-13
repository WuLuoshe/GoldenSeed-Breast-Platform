export type Role = 'doctor' | 'imaging' | 'patient'
export type LoginAudience = 'staff' | 'patient'
export type DemoSession = { role: Role; profileConfirmed: boolean }
export const SESSION_KEY = 'breastcare.demo.session'
export const REMEMBER_KEY = 'breastcare.demo.account'
export const PROFILE_KEY = 'breastcare.demo.patient-profile'
export const DEMO_PASSWORD = 'demo123'
export const DEMO_ACCOUNTS: Record<Role, string> = { doctor: 'demo.doctor', imaging: 'demo.imaging', patient: 'demo.patient' }
export const roleNames: Record<Role, string> = { doctor: '医生', imaging: '医学影像工作人员', patient: '患者' }
export const isRole = (value: unknown): value is Role => value === 'doctor' || value === 'imaging' || value === 'patient'
export function authenticateDemo(account: string, password: string, audience: LoginAudience): DemoSession | null {
  const role = (Object.keys(DEMO_ACCOUNTS) as Role[]).find(key => DEMO_ACCOUNTS[key] === account.trim())
  if (!role || password !== DEMO_PASSWORD || (audience === 'patient') !== (role === 'patient')) return null
  return { role, profileConfirmed: false }
}
export function canAccess(current: Role | null, requested: Role): boolean { return current === requested }
export function workspacePath(role: Role): string { return '/' + role + '/workspace' }
export function parseSession(raw: string | null): DemoSession | null {
  try {
    const value: unknown = JSON.parse(raw || 'null')
    if (!value || typeof value !== 'object') return null
    const session = value as Record<string, unknown>
    return isRole(session.role) && typeof session.profileConfirmed === 'boolean'
      ? { role: session.role, profileConfirmed: session.profileConfirmed } : null
  } catch { return null }
}
export function rememberedAccount(account: string, enabled: boolean): string {
  return enabled && Object.values(DEMO_ACCOUNTS).includes(account) ? account : ''
}
// Frontend-only adapter. No network, real identity, medical data, password storage or formal API contract.
export const demoAdapter = {
  login: async (account: string, password: string, audience: LoginAudience, signal?: AbortSignal) => {
    await new Promise<void>((resolve, reject) => {
      if (signal?.aborted) { reject(new DOMException('Cancelled demo login', 'AbortError')); return }
      const cancel = () => { clearTimeout(timer); reject(new DOMException('Cancelled demo login', 'AbortError')) }
      const timer = setTimeout(() => { signal?.removeEventListener('abort', cancel); resolve() }, 480)
      signal?.addEventListener('abort', cancel, { once: true })
    })
    return authenticateDemo(account, password, audience)
  }
}

