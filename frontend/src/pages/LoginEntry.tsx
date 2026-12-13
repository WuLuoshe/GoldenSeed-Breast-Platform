import { Link, useNavigate } from 'react-router-dom'
import { ArrowLeft, ArrowRight, Cube, Heart, ShieldCheck, Stethoscope, Users } from '@phosphor-icons/react'
import { useSession } from '../services/SessionContext'
import { demoDestination } from '../services/authRoutes'
import { roleNames } from '../services/demoAdapter'
import type { Role } from '../services/demoAdapter'
export default function LoginEntry() {
  const { session, beginDemo } = useSession()
  const navigate = useNavigate()
  function enter(role: Role) { navigate(demoDestination(beginDemo(role))) }
  return <main id="main-content" className="container entry-page" tabIndex={-1}>
    <Link className="text-link back-link" to="/"><ArrowLeft size={17}/>返回平台首页</Link>
    <div className="entry-heading"><span className="status-badge">一个平台 · 不同角色的入口</span><h1>选择适合您的登录入口</h1><p>工作人员与患者拥有独立入口，共享乳腺智护的专业与关怀。</p></div>
    <div className="entry-options">
      <Link to="/staff/login" className="entry-option"><span className="entry-icon"><Users size={31} weight="duotone"/></span><div><h2>工作人员入口</h2><p>适用于医生与医学影像工作人员。<br/>使用演示账号，按账号识别角色。</p><span className="text-link">前往工作人员登录 <ArrowRight size={18}/></span></div></Link>
      <Link to="/patient/login" className="entry-option"><span className="entry-icon"><Heart size={31} weight="duotone"/></span><div><h2>患者入口</h2><p>适用于患者及受邀体验者。<br/>首次体验只需核对已录入的演示资料。</p><span className="text-link">前往患者登录 <ArrowRight size={18}/></span></div></Link>
    </div>
    <section className="entry-demo"><h2>先了解系统？选择一个演示角色</h2><p>无需真实账号，直接进入相应的占位工作区或资料确认流程。</p><div className="role-buttons">
      <button type="button" onClick={() => enter('doctor')}><Stethoscope size={23} weight="duotone"/><span>医生演示</span><ArrowRight size={17}/></button>
      <button type="button" onClick={() => enter('imaging')}><Cube size={23} weight="duotone"/><span>影像工作人员演示</span><ArrowRight size={17}/></button>
      <button type="button" onClick={() => enter('patient')}><Heart size={23} weight="duotone"/><span>患者演示</span><ArrowRight size={17}/></button>
    </div></section>
    {session && <p className="entry-current">当前演示身份：{roleNames[session.role]}。<Link className="text-link" to={demoDestination(session)}>继续当前演示 <ArrowRight size={16}/></Link></p>}
    <div className="notice entry-notice"><ShieldCheck size={20}/><p>当前为科研交互演示，未连接真实认证。请勿输入真实账号、密码或患者资料；角色选择不代表真实权限校验。</p></div>
  </main>
}

