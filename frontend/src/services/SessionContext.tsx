import { createContext, useContext, useState } from 'react'
import type { ReactNode } from 'react'
import { parseSession, PROFILE_KEY, SESSION_KEY } from './demoAdapter'
import { createDemoSession } from './authRoutes'
import type { DemoSession, Role } from './demoAdapter'
type SessionValue = {
  session: DemoSession | null
  setSession: (session: DemoSession | null) => void
  beginDemo: (role: Role) => DemoSession
  confirmPatientProfile: () => void
  restartPatientConfirmation: () => void
}
const Context = createContext<SessionValue | null>(null)
export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, update] = useState<DemoSession | null>(() => {
    try { return parseSession(sessionStorage.getItem(SESSION_KEY)) } catch { return null }
  })
  const [patientConfirmed, setPatientConfirmed] = useState(() => {
    try { return sessionStorage.getItem(PROFILE_KEY) === 'confirmed' || (session?.role === 'patient' && session.profileConfirmed) } catch { return false }
  })
  const setSession = (value: DemoSession | null) => {
    update(value)
    try { value ? sessionStorage.setItem(SESSION_KEY, JSON.stringify(value)) : sessionStorage.removeItem(SESSION_KEY) } catch { /* memory-only operation remains available */ }
  }
  const beginDemo = (role: Role) => {
    const value = createDemoSession(role, patientConfirmed)
    setSession(value)
    return value
  }
  const confirmPatientProfile = () => {
    if (session?.role !== 'patient') return
    setPatientConfirmed(true)
    setSession({ role: 'patient', profileConfirmed: true })
    try { sessionStorage.setItem(PROFILE_KEY, 'confirmed') } catch { /* confirmation remains in memory */ }
  }
  const restartPatientConfirmation = () => {
    setPatientConfirmed(false)
    setSession({ role: 'patient', profileConfirmed: false })
    try { sessionStorage.removeItem(PROFILE_KEY) } catch { /* confirmation remains in memory */ }
  }
  return <Context value={{ session, setSession, beginDemo, confirmPatientProfile, restartPatientConfirmation }}>{children}</Context>
}
export function useSession() {
  const value = useContext(Context)
  if (!value) throw new Error('SessionProvider missing')
  return value
}

