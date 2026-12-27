import StaffIllustration from '../components/workflow/StaffIllustration'
import '../styles/staff-workspaces.css'
import { CopilotVisibilitySwitch } from '../components/agent/CopilotVisibility'
import CareCopilot from '../components/agent/CareCopilot'
import { useDoctorRecords } from '../hooks/useDoctorRecords'
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Link,
  Navigate,
  NavLink,
  Outlet,
  useLocation,
  useNavigate,
  useOutletContext
} from 'react-router-dom'
import { Gear, ShieldCheck, SignOut, UserCircle } from '@phosphor-icons/react'
import Brand from '../components/Brand'
import ContinuousWorkspace from '../components/ContinuousWorkspace'
import {
  breastApi,
  BREAST_ADMIN_SESSION,
  BREAST_SESSION,
  diseaseStageOf,
  lesionTypeOf,
  readAdminReturnSession,
  readBreastSession
} from '../services/breastApi'
import type { BreastCase, BreastSession } from '../services/breastApi'
import {
  canOpenTab,
  roleBase,
  parseWorkflowPath,
  patientBasePath,
  roles,
  tabLabel,
  patientTabLabel,
  doctorSection,
  doctorTabLabel
} from './workflowConfig'
import type { WorkflowTab } from './workflowConfig'
import '../styles/breast-workflow.css'
import '../styles/workbench.css'

export type RoleOutletContext = {
  session: BreastSession
  patientRole: boolean
  clinician: boolean
  base: string
  doctorRecords: ReturnType<typeof useDoctorRecords>
  patients: BreastCase[]
  refreshPatients: () => Promise<boolean>
  navPatientId: string
  logout: () => void
}

export function useRoleWorkflow() {
  return useOutletContext<RoleOutletContext>()
}

export function clearPatientState() {
  sessionStorage.removeItem('breastcare.lastPatientId')
  for (let i = sessionStorage.length - 1; i >= 0; i--) {
    const key = sessionStorage.key(i)
    if (key?.startsWith('breastcare.followup.draft.')) sessionStorage.removeItem(key)
  }
}

export default function WorkflowLayout({
  base,
  navigation,
  continuous = false
}: {
  base: string
  navigation: WorkflowTab[]
  continuous?: boolean
}) {
  const location = useLocation()
  const navigate = useNavigate()
  const session = readBreastSession()
  useEffect(() => {
    function unauthorized() {
      if (readBreastSession()) return
      clearPatientState()
      navigate(base === '/patient/' ? '/patient/login' : '/staff/login', { replace: true })
    }
    window.addEventListener('breastcare:unauthorized', unauthorized)
    return () => window.removeEventListener('breastcare:unauthorized', unauthorized)
  }, [base, navigate])
  const patientRole = session?.role === 'patient'
  const clinician = session?.role === 'clinician' || session?.role === 'admin'
  const route = parseWorkflowPath(location.pathname)
  const [expanded, setExpanded] = useState(false)
  useEffect(() => setExpanded(false), [location.pathname])
  const nav = useRef<HTMLElement>(null)
  const [thumb, setThumb] = useState({ top: 10, height: 22, visible: false })
  const entry = roleBase(session?.role || '')
  const allowed = session && entry === base && canOpenTab(session.role, route.tab) &&
    (!patientRole || !route.patientId || session.patient_id === route.patientId)
  const localDemo = session?.localDemo || session?.access_token.startsWith('demo-fallback-')
  const [patients, setPatients] = useState<BreastCase[]>([])
  const doctorRecords = useDoctorRecords(patients, Boolean(allowed && clinician && !route.patientId))
  const [patientsError, setPatientsError] = useState('')
  const [lastPatientId, setLastPatientId] = useState(
    () =>
      sessionStorage.getItem('breastcare.lastPatientId') ||
      session?.patient_id ||
      ''
  )

  const refreshPatients = useCallback(async () => {
    try {
      const list = await breastApi<BreastCase[]>('/workflow/patients')
      setPatients(
        list.map((item) => ({
          ...item,
          diseaseStage: diseaseStageOf(item.profile),
          lesionType: lesionTypeOf(item.profile)
        }))
      )
      setPatientsError('')
      return true
    } catch (failure) {
      setPatientsError((failure as Error).message)
      return false
    }
  }, [])

  useEffect(() => {
    if (allowed && session?.access_token) void refreshPatients()
  }, [allowed, session?.access_token, refreshPatients])

  useEffect(() => {
    if (!allowed || !route.patientId) return
    setLastPatientId(route.patientId)
    sessionStorage.setItem('breastcare.lastPatientId', route.patientId)
  }, [allowed, route.patientId])

  useEffect(() => {
    if (route.patientId || !patients[0] || patients.some(item => item.id === lastPatientId)) return
    setLastPatientId(patients[0].id)
    sessionStorage.setItem('breastcare.lastPatientId', patients[0].id)
  }, [lastPatientId, patients, route.patientId])

  useEffect(() => {
    document.title = (patientRole ? patientTabLabel(route.tab) : clinician ? doctorTabLabel(route.tab) : tabLabel(route.tab)) + ' · MammoAxis · 乳衡智枢'
  }, [route.tab, patientRole, clinician])

  const navPatientId = patientRole
    ? session.patient_id || ''
    : route.patientId || patients.find(item => item.id === lastPatientId)?.id || patients[0]?.id || ''

  function logout() {
    sessionStorage.removeItem(BREAST_SESSION)
    sessionStorage.removeItem(BREAST_ADMIN_SESSION)
    clearPatientState()
    navigate(patientRole ? '/patient/login' : '/staff/login')
  }

  const adminReturnSession = session?.role !== 'admin' ? readAdminReturnSession() : null

  function restoreAdminSession() {
    if (!adminReturnSession) return
    sessionStorage.setItem(BREAST_SESSION, JSON.stringify(adminReturnSession))
    sessionStorage.removeItem(BREAST_ADMIN_SESSION)
    clearPatientState()
    navigate('/doctor/workspace')
  }

  const activeCase = patients.find((item) => item.id === navPatientId)

  function tabPath(tab: string) {
    if (clinician) return base + tab
    if (tab === 'workspace' || tab === 'patients') return base + tab
    if (tab === 'followup' && session?.role === 'patient')
      return '/patient/followup'
    if (navPatientId) {
      if (!patientRole && tab === 'treatment' && activeCase?.diseaseStage === 'STAGE_2')
        return patientBasePath(base, navPatientId) + 'stage2'
      if (tab === 'followup' && activeCase?.diseaseStage === 'STAGE_3')
        return patientBasePath(base, navPatientId) + 'stage3'
      return patientBasePath(base, navPatientId) + tab
    }
    return base + (navigation.some((item) => item.path === 'patients')
      ? 'patients'
      : 'workspace')
  }

  const visibleNavigation = navigation.filter(item => canOpenTab(session?.role || '', item.path) &&
    (clinician || activeCase?.diseaseStage !== 'CLOSED' || (item.path !== 'treatment' && item.path !== 'followup')))
  const directories = visibleNavigation.map(item => ({ path:item.path, href:tabPath(item.path) }))
  const currentDirectory = directories.find(item => item.href.replace(/\/$/, '') === location.pathname.replace(/\/$/, ''))?.path ||
    (location.pathname.replace(/\/$/, '') === base.replace(/\/$/, '') ? 'workspace' : '')
  const imaging = session?.role === 'screener'
  const settings = !clinician && location.pathname.replace(/\/$/, '') === base + 'account'
  const swipeEnabled = Boolean(!settings && continuous && allowed && currentDirectory &&
    (patientRole || clinician || (imaging && activeCase)))

  useEffect(() => {
    if (imaging && !swipeEnabled) window.scrollTo(0, 0)
  }, [imaging, swipeEnabled, route.tab])



  useEffect(() => {
    const active = nav.current?.querySelector<HTMLElement>('a.active')
    if (active && nav.current && window.matchMedia('(max-width:700px)').matches)
      nav.current.scrollTo({left:active.offsetLeft-nav.current.offsetWidth/2+active.offsetWidth/2,behavior:'smooth'})
  },[location.pathname])

  // 侧栏小竖条：位置与当前一级目录对齐，点击/滑动/直链都会触发
  const measureThumb = useCallback(() => {
    const host = nav.current
    const active = host?.querySelector<HTMLElement>('a.active')
    if (!host || !active) {
      setThumb(previous => ({ ...previous, visible: false }))
      return
    }
    const height = Math.min(28, Math.max(18, Math.round(active.offsetHeight / 2)))
    setThumb({ top: active.offsetTop + (active.offsetHeight - height) / 2, height, visible: true })
  }, [])

  useEffect(() => { measureThumb() }, [measureThumb, location.pathname, navigation.length])

  useEffect(() => {
    const host = nav.current
    if (!host) return
    const onScroll = () => measureThumb()
    window.addEventListener('resize', onScroll)
    host.addEventListener('scroll', onScroll, { passive: true })
    const observer = new ResizeObserver(onScroll)
    observer.observe(host)
    return () => {
      window.removeEventListener('resize', onScroll)
      host.removeEventListener('scroll', onScroll)
      observer.disconnect()
    }
  }, [measureThumb])

  if (!session)
    return (
      <Navigate
        to={
          location.pathname.startsWith('/patient')
            ? '/patient/login'
            : '/staff/login'
        }
        replace
      />
    )

  if (!allowed) return (
    <main className="pt-content">
      <p className="pt-error" role="alert">当前身份无权限访问此页面。</p>
      <Link to={entry ? entry + 'workspace' : '/login'}>{entry ? '返回我的工作台' : '重新登录'}</Link>
    </main>
  )

  const outletContext: RoleOutletContext = {
    session,
    patientRole,
    clinician,
    base,
    patients,
    doctorRecords,
    refreshPatients,
    navPatientId,
    logout
  }

  return (
    <div
      data-workspace={patientRole ? undefined : clinician ? 'doctor' : 'imaging'}
      className={`pt-app bw-app ${
        patientRole ? 'pt-app--patient' : 'pt-app--clinical'
      }`}
    >
      <aside className="pt-sidebar">
        <Brand />
        <div className="pt-workspace-identity">
          <span className="pt-avatar" aria-hidden="true">
            <UserCircle size={23} />
          </span>
          <div>
            <strong>{roles[session.role]}工作台</strong>
            <small>{patientRole ? '个人健康中心' : '乳腺专病协同中心'}</small>
          </div>
        </div>
        <nav ref={nav} aria-label="工作台导航" data-expanded={expanded}>
          <span className="pt-nav-track" aria-hidden="true"/>
          <span className="pt-nav-thumb" aria-hidden="true" data-visible={thumb.visible}
            style={{ top: thumb.top, height: thumb.height }}/>
          {patientRole && <button type="button" className="care-more" aria-expanded={expanded} onClick={()=>setExpanded(!expanded)}>{expanded ? '收起' : '全部'}</button>}
          {visibleNavigation.map((item) => (
            <NavLink
              to={tabPath(item.path)}
              className={clinician ? (doctorSection(route.tab) === item.path ? 'active' : '') : undefined}
              key={item.path}
              aria-label={item.label}
              title={item.label}
              data-quick={['workspace','reports','followup','notifications'].includes(item.path)}
              data-short={({workspace:'首页', reports:'报告', followup:'随访', notifications:'消息'} as Record<string,string>)[item.path]}
            >
              <item.icon size={20} />
              <span className="pt-nav-label">{item.label}</span>
            </NavLink>
          ))}
        </nav>
        <Link className="bw-home-link" to="/">
          <span>返回平台首页</span>
        </Link>
      </aside>
      <div className="pt-main">
        <header className="pt-topbar">
          <div>
            <span className="demo-label"><ShieldCheck size={16} /> 演示环境 · 病例为虚构样例，AI 仅供辅助</span>
            <strong>{patientRole ? patientTabLabel(route.tab) : clinician ? doctorTabLabel(route.tab) : tabLabel(route.tab)}</strong>
          </div>
          {!patientRole && !clinician && route.tab !== 'workspace' && (
            <StaffIllustration slides symbol={navigation.find(item => item.path === route.tab)?.icon ?? ShieldCheck} />
          )}
          <div className="pt-topbar-user">
            <span className="pt-avatar pt-topbar-avatar" aria-hidden="true">
              <UserCircle size={21} />
            </span>
            <span className="pt-user-meta">
              <strong>{roles[session.role]}</strong>
              <small>{localDemo ? '本地模拟演示' : patientRole ? '患者端已连接' : '工作台已安全登录'}</small>
            </span>
            {!clinician && <Link className="icon-button" to={base + 'account'} aria-label="助手设置" title="助手设置">
              <Gear size={21} />
            </Link>}
            <button
              className="icon-button"
              aria-label="退出登录"
              onClick={logout}
            >
              <SignOut size={21} />
            </button>
          </div>
        </header>
        <main className="pt-content" id="main-content">

          {localDemo && (
            <div className="pt-service-note pt-local-demo" role="status">
              本地模拟演示数据，未连接后端。更改仅保存在本页内存中，刷新后丢失，未保存到服务器。
            </div>
          )}
          {adminReturnSession && (
            <div className="pt-service-note pt-between" role="status">
              <span>当前处于管理员切换的「{roles[session.role]}」演示视角</span>
              <button
                type="button"
                className="button button-secondary button-small"
                onClick={restoreAdminSession}
              >
                返回管理员账号
              </button>
            </div>
          )}
          {patientsError && (
            <p role="alert" className="pt-error">
              {patientsError}
            </p>
          )}
          {settings ? (
            <section className="pt-panel">
              <h1>助手设置</h1>
              <p>当前身份 · {roles[session.role]}</p>
              <CopilotVisibilitySwitch />
              <div style={{ marginTop: 16 }}>
                <Link className="button button-secondary" to={base + 'workspace'}>返回工作台</Link>
              </div>
            </section>
          ) : swipeEnabled ? <ContinuousWorkspace key={imaging ? navPatientId : session.role} paused={expanded} context={outletContext} items={visibleNavigation.map(item=>({...item,href:tabPath(item.path)}))}/> :
            <Outlet context={outletContext} />}
        </main>
        <footer className="pt-footer">
          MammoAxis · 乳衡智枢 V1.2 · 乳腺肿瘤全程管理平台
          <span>仿真病例与人工录入 · AI 指标由对应模型独立验证</span>
        </footer>
      </div>
      {allowed && session && (
        <CareCopilot workspaceTab={route.tab} role={session.role} patientRole={patientRole}
          patientId={patientRole ? session.patient_id || '' : route.patientId || ''} localDemo={Boolean(localDemo)} />
      )}
    </div>
  )
}
