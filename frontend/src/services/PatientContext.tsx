import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState
} from 'react'
import { Outlet } from 'react-router-dom'
import { patientApi, PatientApiError } from './patientApi'
import type {
  PatientAccount,
  PatientCatalog,
  PatientDashboard
} from './patientApi'
import { useSession } from './SessionContext'

type PatientValue = {
  account: PatientAccount | null
  data: PatientDashboard | null
  catalog: PatientCatalog | null
  loading: boolean
  loadError: string
  busy: boolean
  notice: string
  error: string
  refresh: () => Promise<void>
  reload: () => void
  authenticate: (account: PatientAccount) => Promise<void>
  logout: () => Promise<void>
  act: <T>(action: () => Promise<T>, message?: string) => Promise<T | undefined>
}
const Context = createContext<PatientValue | null>(null)
export function PatientProvider() {
  const { session, setSession } = useSession()
  const [account, setAccount] = useState<PatientAccount | null>(null)
  const [data, setData] = useState<PatientDashboard | null>(null)
  const [catalog, setCatalog] = useState<PatientCatalog | null>(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  const actionLock = useRef(false)
  const demoRequest = useRef<Promise<{ account: PatientAccount }> | null>(null)
  const refresh = useCallback(async () => {
    const [dashboard, resources] = await Promise.all([
      patientApi<PatientDashboard>('/dashboard'),
      patientApi<PatientCatalog>('/catalog')
    ])
    setData(dashboard)
    setCatalog(resources)
  }, [])
  useEffect(() => {
    let active = true
    setLoading(true)
    setLoadError('')
    async function load() {
      try {
        let current: PatientAccount | null = null
        try {
          current = (await patientApi<{ account: PatientAccount }>('/auth/me'))
            .account
        } catch (failure) {
          if (!(failure instanceof PatientApiError) || failure.status !== 401)
            throw failure
          if (session?.role === 'patient') {
            demoRequest.current ??= patientApi<{ account: PatientAccount }>(
              '/auth/demo',
              'POST'
            ).catch((error) => {
              demoRequest.current = null
              throw error
            })
            current = (await demoRequest.current).account
          }
        }
        if (!active) return
        setAccount(current)
        if (current) await refresh()
      } catch (failure) {
        if (active) setLoadError((failure as Error).message)
      } finally {
        if (active) setLoading(false)
      }
    }
    void load()
    return () => {
      active = false
    }
  }, [retry, refresh, session?.role])
  async function authenticate(value: PatientAccount) {
    setData(null)
    setCatalog(null)
    setAccount(value)
    await refresh()
  }
  async function logout() {
    await patientApi('/auth/logout', 'POST')
    demoRequest.current = null
    setAccount(null)
    setData(null)
    setCatalog(null)
    setSession(null)
  }
  async function act<T>(action: () => Promise<T>, message = '已保存') {
    if (actionLock.current) return undefined
    actionLock.current = true
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const result = await action()
      await refresh()
      setNotice(message)
      return result
    } catch (failure) {
      setError((failure as Error).message)
      if (failure instanceof PatientApiError && failure.status === 401) {
        setAccount(null)
        setData(null)
        setSession(null)
      }
      return undefined
    } finally {
      actionLock.current = false
      setBusy(false)
    }
  }
  return (
    <Context
      value={{
        account,
        data,
        catalog,
        loading,
        loadError,
        busy,
        notice,
        error,
        refresh,
        reload: () => setRetry((value) => value + 1),
        authenticate,
        logout,
        act
      }}
    >
      <Outlet />
    </Context>
  )
}
export function usePatient() {
  const value = useContext(Context)
  if (!value) throw new Error('PatientProvider missing')
  return value
}
