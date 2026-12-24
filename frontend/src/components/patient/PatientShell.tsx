import { useEffect } from 'react'
import { Link, NavLink, Navigate, Outlet, useLocation } from 'react-router-dom'
import {
  House,
  Scan,
  Files,
  IdentificationCard,
  CalendarCheck,
  Heartbeat,
  ChatCircleDots,
  BookOpenText,
  Bell,
  UserCircle,
  SignOut,
  ArrowUpRight,
  ShieldCheck,
  FirstAid
} from '@phosphor-icons/react'
import Brand from '../Brand'
import { usePatient } from '../../services/PatientContext'

const navigation = [
  { path: 'workspace', label: '健康首页', icon: House },
  { path: 'screening', label: 'AI 智能筛查', icon: Scan },
  { path: 'reports', label: '筛查报告', icon: Files },
  { path: 'profile', label: '健康档案', icon: IdentificationCard },
  { path: 'appointments', label: '就医预约', icon: CalendarCheck },
  { path: 'treatment', label: '治疗管理', icon: FirstAid },
  { path: 'followup', label: '康复随访', icon: Heartbeat },
  { path: 'messages', label: '医患交流', icon: ChatCircleDots },
  { path: 'education', label: '健康科普', icon: BookOpenText },
  { path: 'notifications', label: '消息通知', icon: Bell },
  { path: 'account', label: '个人中心', icon: UserCircle }
]
export default function PatientShell() {
  const {
    account,
    data,
    loading,
    loadError,
    reload,
    busy,
    notice,
    error,
    logout
  } = usePatient()
  const location = useLocation()
  const active = navigation.find((item) =>
    location.pathname.startsWith('/patient/' + item.path)
  )
  const title = location.pathname.endsWith('/onboarding')
    ? '首次健康建档'
    : active?.label || '患者服务'
  useEffect(() => {
    document.title = title + ' · MammoAxis · 乳衡智枢'
    window.scrollTo(0, 0)
  }, [title, location.pathname])
  if (loading)
    return (
      <main className="pt-loading" role="status">
        正在连接您的健康空间…
      </main>
    )
  if (loadError)
    return (
      <main className="pt-loading">
        <h1>暂时无法连接患者服务</h1>
        <p role="alert">{loadError}</p>
        <button className="button" onClick={reload}>
          重新连接
        </button>
      </main>
    )
  if (!account) return <Navigate to="/patient/login" replace />
  if (
    !data?.profile &&
    !['/patient/onboarding', '/patient/profile', '/patient/account'].includes(
      location.pathname
    )
  )
    return <Navigate to="/patient/onboarding" replace />
  const unread = data?.notifications.filter((item) => !item.read).length || 0
  return (
    <div className="pt-app">
      <a className="skip-link" href="#patient-content">
        跳到主要内容
      </a>
      <aside className="pt-sidebar">
        <Brand />
        <div className="pt-space-label">患者健康空间</div>
        <nav aria-label="患者导航">
          {navigation.map((item) => (
            <NavLink
              key={item.path}
              to={'/patient/' + item.path}
              className={({ isActive }) => (isActive ? 'is-active' : '')}
            >
              <item.icon size={20} />
              <span>{item.label}</span>
              {item.path === 'notifications' && unread > 0 && <b>{unread}</b>}
            </NavLink>
          ))}
        </nav>
        <div className="pt-sidebar-bottom">
          <ShieldCheck size={21} />
          <p>
            您的健康记录
            <br />
            <small>独立账号 · 本地保存</small>
          </p>
          <Link to="/" aria-label="返回平台首页">
            <ArrowUpRight size={19} />
          </Link>
        </div>
      </aside>
      <div className="pt-main">
        <header className="pt-topbar">
          <div>
            <span className="pt-eyebrow">MAMMOAXIS / PATIENT</span>
            <strong>{title}</strong>
          </div>
          <div className="pt-topbar-user">
            <Link
              className="pt-bell"
              to="/patient/notifications"
              aria-label={`消息通知，${unread}条未读`}
            >
              <Bell size={22} />
              {unread > 0 && <i />}
            </Link>
            <span className="pt-avatar">
              {data?.profile?.name.slice(0, 1) || '您'}
            </span>
            <span>
              {data?.profile?.name || '新用户'}
              <small>{account.demo ? '演示账号' : '个人账号'}</small>
            </span>
            <button
              className="icon-button"
              aria-label="退出患者登录"
              onClick={() =>
                void logout().catch(() => window.alert('退出失败，请重试'))
              }
            >
              <SignOut size={21} />
            </button>
          </div>
        </header>
        <main className="pt-content" id="patient-content" tabIndex={-1}>
          <div className="pt-service-note">
            <ShieldCheck size={17} />
            <span>
              本地联调环境 · AI 分析与医院号源为模拟服务，医生消息尚未联网。
            </span>
          </div>
          {notice && (
            <p className="pt-success pt-feedback" role="status">
              {notice}
            </p>
          )}
          {error && (
            <p className="pt-error pt-feedback" role="alert">
              {error}
            </p>
          )}
          {busy && (
            <p className="pt-caption" role="status">
              正在保存，请稍候…
            </p>
          )}
          <Outlet />
        </main>
        <footer className="pt-footer">
          <span>乳衡智枢 · 全周期健康管理</span>
          <span>辅助筛查需结合专业检查</span>
        </footer>
      </div>
      <nav className="pt-mobile-nav" aria-label="移动端快捷导航">
        {navigation
          .filter((item) =>
            ['workspace', 'screening', 'reports', 'account'].includes(item.path)
          )
          .map((item) => (
            <NavLink key={item.path} to={'/patient/' + item.path}>
              <item.icon size={21} />
              {item.label}
            </NavLink>
          ))}
      </nav>
    </div>
  )
}
