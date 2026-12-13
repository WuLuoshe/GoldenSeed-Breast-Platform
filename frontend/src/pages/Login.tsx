import AnimatedCheckbox from '../components/AnimatedCheckbox'
import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ArrowLeft, ArrowRight, Eye, EyeSlash, User, LockKey, Stethoscope, Cube, Heart, SpinnerGap, Info } from '@phosphor-icons/react'
import Brand from '../components/Brand'
import AuthRoleIllustration from '../components/AuthRoleIllustration'
import { useSession } from '../services/SessionContext'
import { DEMO_ACCOUNTS, DEMO_PASSWORD, demoAdapter, REMEMBER_KEY, rememberedAccount, roleNames } from '../services/demoAdapter'
import type { LoginAudience, Role } from '../services/demoAdapter'
import { demoDestination, loginPreset } from '../services/authRoutes'

export default function Login({ audience }: { audience: LoginAudience }) {
  const patient = audience === 'patient'
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const preset = loginPreset(params.get('demo'), audience)
  const { beginDemo } = useSession()
  const roles: Role[] = patient ? ['patient'] : ['doctor', 'imaging']
  const [account, setAccount] = useState(() => {
    if (preset) return DEMO_ACCOUNTS[preset]
    try {
      const saved = localStorage.getItem(REMEMBER_KEY + '.' + audience) || ''
      return roles.some(role => DEMO_ACCOUNTS[role] === saved) ? rememberedAccount(saved, true) : ''
    } catch { return '' }
  })
  const [password, setPassword] = useState(preset ? DEMO_PASSWORD : '')
  const [remember, setRemember] = useState(!preset && !!account)
  const [visible, setVisible] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const loginAttempt = useRef<AbortController | null>(null)
  useEffect(() => () => loginAttempt.current?.abort(), [])

  function enter(role: Role) { navigate(demoDestination(beginDemo(role)), { replace: true }) }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    setBusy(true); setError('')
    const controller = new AbortController()
    loginAttempt.current = controller
    try {
      const result = await demoAdapter.login(account, password, audience, controller.signal)
      if (controller.signal.aborted) return
      setPassword('')
      if (!result) { setError('登录失败，请检查演示账号与密码后重试。'); return }
      try {
        const value = rememberedAccount(account.trim(), remember)
        value ? localStorage.setItem(REMEMBER_KEY + '.' + audience, value) : localStorage.removeItem(REMEMBER_KEY + '.' + audience)
      } catch { /* optional remembering does not block this demonstration */ }
      navigate(demoDestination(beginDemo(result.role)), { replace: true })
    } catch { if (!controller.signal.aborted) setError('登录失败，请稍后重试。') }
    finally { if (!controller.signal.aborted) setBusy(false) }
  }

  return <><a className="skip-link" href="#main-content">跳到登录表单</a>
    <div className="auth-layout">
      <section className="auth-brand-panel">
        <div className="auth-brand-top"><Brand/><Link to="/" className="text-link"><ArrowLeft size={16}/>返回首页</Link></div>
        <div className="auth-brand-copy"><span className="english-label">MEDICINE MEETS INTELLIGENCE</span><h2>让专业与关怀，<br/>贯穿每一程。</h2><p>从早期筛查到康复随访，<br/>连接医学、智能与持续的健康管理。</p></div>
          {/* 角色化左侧视觉：工作人员入口看到医生，患者入口看到就诊者（FE-05）。 */}
          <AuthRoleIllustration audience={audience} />
        <div className="auth-brand-bottom"><span>乳腺癌全周期智能辅助系统</span><Link to="/credits">素材来源与授权</Link></div>
      </section>
      <main className="auth-form-panel" id="main-content" tabIndex={-1}>
        <div className="login-content">
          <Link className="text-link login-entry-back" to="/login"><ArrowLeft size={16}/>选择其他登录入口</Link>
          <div className="login-switch" aria-label="选择登录入口">
            <Link to="/staff/login" aria-current={!patient ? 'page' : undefined} className={!patient ? 'selected' : ''}>工作人员</Link>
            <Link to="/patient/login" aria-current={patient ? 'page' : undefined} className={patient ? 'selected' : ''}>患者</Link>
          </div>
          <div className="login-heading"><span className="status-badge"><span className="status-dot"/>科研原型 · 模拟登录</span>
            <h1>{patient ? '患者登录' : '工作人员登录'}</h1>
            <p>{patient ? '首次受邀者可先查看邀请与激活演示。' : '医生与医学影像工作人员共用此入口。'}</p>
          </div>
          <div className="login-notice"><Info size={19}/><span>当前未连接真实认证。请仅使用下方公开演示账号，勿输入真实账号或密码。</span></div>
          {preset && <p className="preset-note" role="status">已填入{roleNames[preset]}演示账号，尚未登录。密码仅用于本次演示。</p>}
          <form onSubmit={submit} aria-busy={busy}>
            <label htmlFor="account">演示账号</label>
            <div className="input-wrap"><User size={20}/><input id="account" name="account" required disabled={busy} autoComplete="off" maxLength={80} value={account} onChange={e => { setAccount(e.target.value); setError('') }} placeholder={patient ? 'demo.patient' : '请输入演示账号'} aria-describedby="demo-credentials" aria-invalid={!!error}/></div>
            <label htmlFor="password">演示密码</label>
            <div className="input-wrap"><LockKey size={20}/><input id="password" name="password" required disabled={busy} autoComplete="off" type={visible ? 'text' : 'password'} maxLength={80} value={password} onChange={e => { setPassword(e.target.value); setError('') }} placeholder="请输入演示密码" aria-invalid={!!error} aria-describedby={error ? 'login-error' : undefined}/><button className="password-toggle icon-button" disabled={busy} type="button" aria-label={visible ? '隐藏密码' : '显示密码'} aria-pressed={visible} onClick={() => setVisible(!visible)}>{visible ? <EyeSlash size={20}/> : <Eye size={20}/>}</button></div>
            <div className="form-options"><label className="checkbox-label"><AnimatedCheckbox disabled={busy} checked={remember} onChange={e => setRemember(e.target.checked)}/><span className="checkbox-label__text">记住演示账号</span></label><Link to={'/help/access?from=' + audience + '&topic=password'}>忘记密码</Link></div>
            {error && <p className="form-error" role="alert" id="login-error">{error}</p>}
            <button className="button login-submit" disabled={busy} type="submit">{busy ? <><SpinnerGap className="spin" size={18}/>正在模拟登录…</> : <>登录演示系统 <ArrowRight size={18}/></>}</button>
          </form>
          <details className="demo-credentials" id="demo-credentials"><summary>查看演示账号与密码</summary><div>
            {roles.map(role => <button disabled={busy} key={role} type="button" onClick={() => { setAccount(DEMO_ACCOUNTS[role]); setPassword(DEMO_PASSWORD); setError('') }}><span>{roleNames[role]}</span><code>{DEMO_ACCOUNTS[role]}</code><small>填入</small></button>)}
            <p>统一演示密码：<code>{DEMO_PASSWORD}</code>。只可记住演示账号，不保存密码。</p>
          </div></details>
          <div className="login-divider"><span>或直接体验</span></div>
          <div className="role-buttons">{roles.map(role => {
            const Icon = role === 'doctor' ? Stethoscope : role === 'imaging' ? Cube : Heart
            return <button disabled={busy} key={role} type="button" onClick={() => enter(role)}><Icon size={22} weight="duotone"/><span>{role === 'imaging' ? '影像工作人员' : roleNames[role]}演示</span><ArrowRight size={16}/></button>
          })}</div>
          <p className="demo-boundary">角色体验不代表真实身份认证或权限校验。</p>
          {patient && <p className="login-help"><Link to="/patient/invitation">首次受邀？查看邀请与激活演示</Link></p>}
          <p className="login-help">遇到访问问题？<Link to={'/help/access?from=' + audience}>查看登录帮助</Link></p>
        </div>
        <p className="auth-disclaimer">科研演示用途 · 不用于临床决策</p>
      </main>
    </div>
  </>
}

