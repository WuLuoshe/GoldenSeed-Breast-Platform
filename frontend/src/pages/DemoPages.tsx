import AnimatedCheckbox from '../components/AnimatedCheckbox'
import { useState } from 'react'
import { Link, Navigate, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { ArrowLeft, ArrowRight, SignOut, ShieldCheck, FolderOpen, UserCheck, Info, LockKey, CheckCircle } from '@phosphor-icons/react'
import Brand from '../components/Brand'
import { patientProfile } from '../data/demoProfile'
import { canAccess, isRole, roleNames } from '../services/demoAdapter'
import { demoDestination, helpContext, helpReturnPath, loginPath } from '../services/authRoutes'
import { useSession } from '../services/SessionContext'
import { NotFound } from './Details'
import DoctorWorkspace from './doctor/DoctorWorkspace'

export function Workspace() {
  const { role } = useParams()
  const { session, setSession, restartPatientConfirmation } = useSession()
  const navigate = useNavigate()
  const [leaving, setLeaving] = useState(false)
  if (leaving) return <Navigate to="/login" replace/>
  if (!isRole(role)) return <NotFound/>
  if (!session) return <Navigate to={loginPath(role === 'patient' ? 'patient' : 'staff')} replace/>
  if (!canAccess(session.role, role)) return <AccessDenied/>
  if (role === 'patient' && !session.profileConfirmed) return <Navigate to="/patient/confirm-profile" replace/>
  if (role === 'doctor') return <DoctorWorkspace onExit={() => { setLeaving(true); setSession(null) }}/>
  const future = role === 'imaging' ? ['独立影像工作区', '影像与报告协同', '与医生工作区共享基础组件'] : ['移动端优先的患者体验', '康复记录与随访入口', '具体页面布局待团队讨论']
  return <main className="workspace-page" id="main-content" tabIndex={-1}>
    <a className="skip-link" href="#workspace-content">跳到工作台内容</a>
    <div className="workspace-top container"><Brand/><div className="workspace-user"><span className="status-badge">{roleNames[role]} · 演示身份</span><button className="text-button" onClick={() => { setLeaving(true); setSession(null) }}><SignOut size={17}/>退出演示</button></div></div>
    <div className="container workspace-body" id="workspace-content">
      <div className="workspace-heading"><span className="status-badge">演示入口已连接</span><h1>{roleNames[role]}工作台</h1><p>您好，欢迎来到乳腺智护。本阶段已连接角色入口，业务工作区将在后续阶段逐步开放。</p></div>
      <div className="workspace-empty"><span className="state-icon"><FolderOpen size={42} weight="duotone"/></span><h2>这里，留给下一阶段的专业协同</h2><p>当前尚无业务数据。此页面是工作台占位，<br className="desktop-break"/>未接入真实账号、医学模型或患者记录。</p><div className="button-group"><Link className="button" to="/">返回平台首页 <ArrowRight size={17}/></Link><Link className="button button-secondary" to="/platform">了解平台规划</Link></div></div>
      {role === 'patient' && <div className="patient-confirmed"><CheckCircle size={20}/><p>本标签页中的演示资料已确认，再次登录无需重复核对。</p><button className="text-button" onClick={() => { restartPatientConfirmation(); navigate('/patient/confirm-profile') }}>重新体验资料确认</button></div>}
      <section className="next-stage"><h2>下一阶段预留</h2><ul>{future.map(item => <li key={item}><CheckCircle size={18}/>{item}</li>)}</ul></section>
      <div className="notice"><Info size={20}/><p>当前角色由前端模拟状态提供，仅用于交互展示。真实身份认证与权限必须由未来后端负责。</p></div>
    </div>
  </main>
}

export function ConfirmProfile() {
  const { session, confirmPatientProfile } = useSession()
  const [confirmed, setConfirmed] = useState(false)
  if (!session) return <Navigate to="/patient/login" replace/>
  if (session.role !== 'patient') return <AccessDenied/>
  if (session.profileConfirmed) return <Navigate to="/patient/workspace" replace/>
  return <main className="container onboarding-page" id="main-content" tabIndex={-1}>
    <Link to="/patient/login" className="text-link back-link"><ArrowLeft size={17}/>返回患者登录</Link>
    <div className="onboarding-card"><span className="state-icon"><UserCheck size={37}/></span><span className="status-badge">首次演示体验</span><h1>确认资料，连接您的关怀</h1><p>这里只核对已录入的演示资料，无需重复填写。<br/>请勿提交真实患者信息。</p>
      <dl className="profile-details"><div><dt>姓名</dt><dd>{patientProfile.displayName}</dd></div><div><dt>档案编号</dt><dd>{patientProfile.recordId}</dd></div><div><dt>管理团队</dt><dd>{patientProfile.careTeam}</dd></div></dl>
      <p className="caption">{patientProfile.note}</p>
      <label className="checkbox-label profile-check"><AnimatedCheckbox checked={confirmed} onChange={e => setConfirmed(e.target.checked)}/><span className="checkbox-label__text">我已了解上述为演示资料，继续体验</span></label>
      <button className="button login-submit" disabled={!confirmed} onClick={confirmPatientProfile}>确认并进入工作台 <ArrowRight size={18}/></button>
      <Link className="text-link" to="/help/access?from=patient&topic=profile">资料有误？查看处理方式</Link>
    </div>
  </main>
}

export function AccessDenied() {
  const { session } = useSession()
  return <main className="state-page container" id="main-content" tabIndex={-1}>
    <span className="state-icon"><ShieldCheck size={43} weight="duotone"/></span><span className="status-badge">角色访问提示</span><h1>当前演示身份无权访问此工作区</h1><p>当前身份：{session ? roleNames[session.role] : '尚未登录'}。请返回与该身份对应的入口。</p>
    <div className="button-group"><Link className="button" to={session ? demoDestination(session) : '/login'}>返回{session ? roleNames[session.role] + '工作台' : '登录入口'} <ArrowRight size={17}/></Link><Link className="button button-secondary" to="/">返回首页</Link></div>
    <p className="caption">此提示仅模拟角色体验，真实访问控制由未来后端负责。</p>
  </main>
}

export function AccessHelp() {
  const [search] = useSearchParams()
  const { session } = useSession()
  const { audience, topic } = helpContext(search)
  const patient = audience === 'patient'
  const returnPath = helpReturnPath(audience, topic, session)
  const title = topic === 'password' ? '忘记密码？先恢复演示体验' : topic === 'profile' ? '资料有误，先核对已有信息' : topic === 'invitation' ? '关于邀请与激活' : '登录遇到问题？从这里继续'
  const explanation = topic === 'password' ? '真实密码找回服务尚未接入，因此这里不会发送重置邮件或短信，也不会修改任何真实密码。您可以使用公开演示账号继续。'
    : topic === 'profile' ? '真实平台将由管理团队核对医生已录入的资料，患者无需重复建档。本原型只展示虚构资料，不收集更正信息。'
    : topic === 'invitation' ? '真实手机号邀请、短信发送和账号激活服务尚未接入。可以查看虚构邀请示例，模拟激活后核对已有演示资料。'
    : '真实账号创建和访问协助方案尚待团队确认。当前可使用演示账号，或选择角色直接了解工作区入口。'
  const returnLabel = returnPath === '/patient/confirm-profile' ? '返回资料确认' : returnPath === '/patient/workspace' ? '返回患者工作台' : returnPath === '/patient/invitation' ? '返回邀请演示' : patient ? '返回患者登录' : '返回工作人员登录'
  return <main className="detail-page container" id="main-content" tabIndex={-1}>
    <Link to={returnPath} className="text-link back-link"><ArrowLeft size={17}/>{returnLabel}</Link>
    <div className="help-layout"><span className="state-icon"><LockKey size={35}/></span><h1>{title}</h1><p>{explanation}</p>
      {topic !== 'profile' && <section className="help-demo-section"><h2>继续公开演示</h2><p>选择角色后将返回对应登录页，并填入公开的演示账号与密码；不会自动登录。</p><div className="help-action-list">
        {(patient ? ['patient'] as const : ['doctor', 'imaging'] as const).map(role => <Link className="button button-secondary" key={role} to={loginPath(audience) + '?demo=' + role}>使用{roleNames[role]}演示账号 <ArrowRight size={17}/></Link>)}
      </div></section>}
      <div className="notice"><Info size={22}/><div><strong>管理员联系方式尚未提供</strong><p>暂时无法发起真实协助请求。这里没有发送功能；已有的演示返回和账号入口可以正常使用。</p></div></div>
      <div className="button-group"><Link className="button" to={returnPath}>{returnLabel} <ArrowRight size={18}/></Link><Link className="text-link" to="/login">重新选择登录入口 <ArrowRight size={16}/></Link></div>
    </div>
  </main>
}

export function InvitationDemo() {
  const [opened, setOpened] = useState(false)
  const { session, beginDemo } = useSession()
  const navigate = useNavigate()
  return <main className="container onboarding-page" id="main-content" tabIndex={-1}>
    <Link to="/patient/login" className="text-link back-link"><ArrowLeft size={17}/>返回患者登录</Link>
    <div className="onboarding-card"><span className="state-icon"><UserCheck size={37}/></span><span className="status-badge">手机号邀请与激活 · 交互原型</span><h1>从一次邀请，连接持续关怀</h1><p>未来由医生建档后发出邀请，患者核对已有资料。这里不输入手机号、不发送短信，也不创建真实账号。</p>
      {!opened ? <button className="button login-submit profile-check" onClick={() => setOpened(true)}>查看演示邀请 <ArrowRight size={17}/></button> : <div className="invitation-preview" role="region" aria-label="虚构邀请示例">
        <dl className="profile-details"><div><dt>关联档案</dt><dd>DEMO-P001</dd></div><div><dt>演示账号</dt><dd>demo.patient</dd></div><div><dt>虚构邀请编号</dt><dd>DEMO-INVITE-001</dd></div></dl>
        <p className="caption">资料来自内置虚构案例，邀请编号没有真实激活效力。已确认过的演示资料无需再次核对。</p>
        {session && session.role !== 'patient' && <p className="preset-note">继续后将切换为患者演示身份。</p>}
        <button className="button login-submit profile-check" onClick={() => navigate(demoDestination(beginDemo('patient')), { replace: true })}>模拟激活并继续 <ArrowRight size={17}/></button>
      </div>}
      <Link className="text-link" to="/help/access?from=patient&topic=invitation">邀请或激活遇到问题？</Link>
    </div>
  </main>
}

