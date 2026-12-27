import { useEffect, useRef, useState } from 'react'
import type { FormEvent, PointerEvent as ReactPointerEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import {
  ArrowRight,
  FirstAid,
  ShieldCheck,
  User
} from '@phosphor-icons/react'
import Brand from '../components/Brand'
import GreetingEffect from '../components/home/GreetingEffect'
import { breastApi, BREAST_SESSION } from '../services/breastApi'
import type { BreastSession } from '../services/breastApi'
import '../styles/login-split.css'
import '../styles/press-ripple.css'

type Audience = 'staff' | 'patient'
const loginTips = [
  '先在上方选择登录身份。',
  '医护和影像人员使用工作人员入口。',
  '患者请选择「患者端」。',
  '选好身份后，输入账号和密码登录。',
  '想先看看？可使用下方的演示入口。'
]

// 点击波纹：从指针位置扩散，disabled 按钮不触发
export function rippleAt(event: ReactPointerEvent<HTMLElement>) {
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
  const host = (event.target as HTMLElement).closest<HTMLElement>('button, a.button')
  if (!host || host.hasAttribute('disabled') || host.getAttribute('aria-disabled') === 'true') return
  if (!host.classList.contains('button') && !host.closest('.login-role-tabs')) return
  const rect = host.getBoundingClientRect()
  const size = Math.max(rect.width, rect.height) * 2
  const dot = document.createElement('span')
  dot.className = 'ripple-dot'
  dot.style.width = dot.style.height = size + 'px'
  dot.style.left = event.clientX - rect.left - size / 2 + 'px'
  dot.style.top = event.clientY - rect.top - size / 2 + 'px'
  host.appendChild(dot)
  setTimeout(() => dot.remove(), 700)
  dot.addEventListener('animationend', () => dot.remove(), { once: true })
}

export function setSession(value: BreastSession) {
  sessionStorage.removeItem('breastcare.lastPatientId')
  sessionStorage.setItem(BREAST_SESSION, JSON.stringify(value))
}

export async function authenticate(values: Record<string, FormDataEntryValue>) {
  const token = await breastApi<{ access_token: string }>('/auth/token', 'POST', values)
  const identity = await breastApi<{ role: string; patient_id?: string }>(
    '/workflow/me', 'GET', undefined, undefined, token.access_token
  )
  return { ...token, ...identity }
}

export default function BreastLogin() {
  const [localDemo, setLocalDemo] = useState(false)

  useEffect(() => {
    let active = true
    fetch('/v1/workflow/capabilities')
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (active && data && typeof data.local_demo === 'boolean') {
          setLocalDemo(data.local_demo)
        }
      })
      .catch(() => {
        /* Default to real-auth mode when capabilities endpoint is unreachable */
      })
    return () => {
      active = false
    }
  }, [])

  return <LoginForm localDemo={localDemo} />
}

export function LoginForm({ localDemo }: { localDemo: boolean }) {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const [audience, setAudience] = useState<Audience | null>(() => {
    if (pathname.startsWith('/patient')) return 'patient'
    if (pathname.startsWith('/staff')) return 'staff'
    return null
  })
  const [error, setError] = useState('')
  const [scenario, setScenario] = useState('malignant')
  const [busy, setBusy] = useState(false)
  const busyRef = useRef(false)
  const attemptRef = useRef(0)
  useEffect(() => () => { attemptRef.current++ }, [])
  const [ipOpen, setIpOpen] = useState(false)
  const [tipIndex, setTipIndex] = useState(0)
  const [tipSequence, setTipSequence] = useState(0)
  const tipClicks = useRef(0)
  const tipTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  useEffect(() => () => { if (tipTimer.current) clearTimeout(tipTimer.current) }, [])

  async function enter(action: () => Promise<BreastSession>) {
    if (busyRef.current) return
    busyRef.current = true
    const id = ++attemptRef.current
    setBusy(true)
    setError('')
    try {
      const session = await action()
      if (attemptRef.current !== id) return
      setSession(session)
      navigate(
        session.role === 'patient'
          ? '/patient/workspace'
          : session.role === 'screener'
            ? '/imaging/workspace'
            : '/doctor/workspace'
      )
    } catch (failure) {
      if (attemptRef.current === id) setError((failure as Error).message)
    } finally {
      if (attemptRef.current === id) {
        busyRef.current = false
        setBusy(false)
      }
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = Object.fromEntries(new FormData(event.currentTarget))
    void enter(() => authenticate(values))
  }

  function choose(next: Audience) {
    if (busyRef.current) return
    attemptRef.current++
    setAudience(next)
    setError('')
    if (pathname === '/login') return
    const target = next === 'patient' ? '/patient/login' : '/staff/login'
    if (pathname !== target) navigate(target, { replace: true })
  }

  useEffect(() => {
    const title =
      audience === 'patient'
        ? '患者登录'
        : audience === 'staff'
          ? '工作人员登录'
          : '选择登录入口'
    document.title = title + ' · MammoAxis · 乳衡智枢 V1.2'
  }, [audience])

  return (
    <main className="login-split">
      <Link className="login-split-back" to="/">
        返回平台首页
      </Link>


      <section className="login-split-card" onPointerDown={rippleAt}>
        <header className="login-split-head">
          <Brand />
          <span className="login-split-eyebrow">SECURE ACCESS · MAMMOAXIS</span>
          <h1>选择身份，进入乳衡智枢</h1>
          <p>医护与影像人员进入临床工作台，患者进入个人随访空间。</p>
        </header>

        <div className="login-role-tabs" role="tablist" aria-label="选择登录身份">
          <button
            type="button"
            role="tab"
            disabled={busy}
            aria-selected={audience === 'staff'}
            className={audience === 'staff' ? 'is-active' : ''}
            onClick={() => choose('staff')}
          >
            <FirstAid size={23} weight="duotone" />
            <span>
              <strong>医护 / 影像人员</strong>
              <small>诊疗工作台 · 阅片与报告</small>
            </span>
          </button>
          <button
            type="button"
            role="tab"
            disabled={busy}
            aria-selected={audience === 'patient'}
            className={audience === 'patient' ? 'is-active' : ''}
            onClick={() => choose('patient')}
          >
            <User size={23} weight="duotone" />
            <span>
              <strong>患者端</strong>
              <small>我的档案 · 随访打卡</small>
            </span>
          </button>
        </div>

        <div className="login-entry">
      <button
        type="button"
        className={
          'login-ip' +
          (ipOpen ? ' is-open' : '')
        }
        aria-label="查看选择身份的小提醒"
        aria-expanded={ipOpen}
        onClick={() => {
          setTipIndex(tipClicks.current % loginTips.length)
          tipClicks.current += 1
          setTipSequence(value => value + 1)
          setIpOpen(true)
          if (tipTimer.current) clearTimeout(tipTimer.current)
          tipTimer.current = setTimeout(() => setIpOpen(false), 5000)
        }}
      >
        {tipSequence > 0 && <GreetingEffect key={tipSequence} variant={tipIndex % 2 ? 4 : 1} />}
        <span className="login-ip-bubble" aria-live="polite">
          {loginTips[tipIndex]}
        </span>
        <img
          className="login-ip-img"
          src="/login-page-ip.png"
          alt=""
          aria-hidden="true"
          decoding="async"
        />
      </button>

        {audience ? (
          <div className="login-role-panel" role="tabpanel">
            <div className="login-role-heading">
              <h2>{audience === 'staff' ? '医护人员登录' : '患者登录'}</h2>
              <p>
                {audience === 'staff'
                  ? '登录后进入诊疗工作台，处理待诊、AI 阅片、病理报告与随访复评。'
                  : '登录后查看个人档案、完成随访打卡，并把症状反馈直接发送给主治医生。'}
              </p>
            </div>

            <form className="pt-form login-form" onSubmit={submit}>
              <label>
                账号
                <input
                  name="username"
                  required
                  maxLength={64}
                  autoComplete="username"
                  placeholder={audience === 'staff' ? '例如 admin / clinician / screener' : '例如 pt_xxxxxxxx'}
                />
              </label>
              <label>
                密码
                <input
                  name="password"
                  required
                  type="password"
                  maxLength={256}
                  autoComplete="current-password"
                  placeholder="请输入登录密码"
                />
              </label>
              {error && (
                <p className="login-form-error" role="alert">
                  {error}
                </p>
              )}
              <button className="button login-form-submit" disabled={busy}>
                {busy ? '正在连接…' : '登录并进入工作台'}
                <ArrowRight size={18} />
              </button>
            </form>

            {localDemo ? (
              <div className="login-demo">
                <div className="login-demo-heading">
                  <strong>本地免密演示入口</strong>
                  <small>仅限本机调试环境开放。</small>
                </div>
                <div className="login-demo-grid">
                  {audience === 'staff' ? (
                    <>
                      <button
                        className="button button-secondary"
                        disabled={busy}
                        onClick={() =>
                          void enter(() =>
                            breastApi('/demo-session', 'POST', {
                              role: 'clinician'
                            })
                          )
                        }
                      >
                        医生工作台演示
                      </button>
                      <button
                        className="button button-secondary"
                        disabled={busy}
                        onClick={() =>
                          void enter(() =>
                            breastApi('/demo-session', 'POST', {
                              role: 'screener'
                            })
                          )
                        }
                      >
                        病理 / 影像工作台演示
                      </button>
                    </>
                  ) : (
                    <>
                      <label className="demo-scenario">演示病例
                        <select disabled={busy} value={scenario} onChange={event => setScenario(event.target.value)}>
                          <option value="benign">良性病例</option>
                          <option value="malignant">恶性病例</option>
                        </select>
                      </label>
                      <button
                        className="button button-secondary"
                        disabled={busy}
                        onClick={() =>
                          void enter(() =>
                            breastApi('/demo-session', 'POST', {
                              role: 'patient',
                              scenario
                            })
                          )
                        }
                      >
                        患者工作台演示
                      </button>
                    </>
                  )}
                </div>
              </div>
            ) : (
              <div className="login-demo">
                <div className="login-demo-heading">
                  <strong>{audience === 'staff' ? '管理员演示说明' : '试用账号说明'}</strong>
                  <small>
                    {audience === 'staff'
                      ? '当前为真实鉴权试用模式。负责演示的管理员请使用 admin 账号密码登录，进入工作台后可在「个人中心」一键切换医生、影像或患者演示视角，或为试用者生成患者门户账号。'
                      : '当前为真实鉴权试用模式，请使用演示管理员分配的患者账号（pt_ 开头）与密码登录。'}
                  </small>
                </div>
              </div>
            )}
          </div>
        ) : (
          <div className="login-role-empty">
            <ShieldCheck size={28} weight="duotone" />
            <p>请选择上方身份，登录表单将在此处展开。</p>
          </div>
        )}
        </div>
      </section>

      <p className="login-split-foot">
        科研演示环境 · 病例均为虚构 · 不用于临床决策
      </p>
    </main>
  )
}
