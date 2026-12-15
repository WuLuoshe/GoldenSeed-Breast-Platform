import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import { authPageTitle } from '../services/authRoutes'
import { useSession } from '../services/SessionContext'
export default function AuthPageEffects() {
  const { pathname, search } = useLocation()
  const { session } = useSession()
  useEffect(() => {
    document.title = authPageTitle(pathname, search, session)
    window.scrollTo(0, 0)
    const frame = requestAnimationFrame(() => document.querySelector<HTMLElement>('main')?.focus({ preventScroll: true }))
    return () => cancelAnimationFrame(frame)
  }, [pathname, search, session])
  return null
}

