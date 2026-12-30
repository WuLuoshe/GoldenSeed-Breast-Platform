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
function rippleAt(event: ReactPointerEvent<HTMLElement>) {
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
  dot.addEventListener('animationend', () => dot.remove(), { once: true })
}

function setSession(value: BreastSession) {
  sessionStorage.setItem(BREAST_SESSION, JSON.stringify(value))
}

export default function BreastLogin() {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const [audience, setAudience] = useState<Audience | null>(() => {
    if (pathname.startsWith('/patient')) return 'patient'
    if (pathname.startsWith('/staff')) return 'staff'
    return null
  })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [ipOpen, setIpOpen] = useState(false)
  const [tipIndex, setTipIndex] = useState(0)
  const [tipSequence, setTipSequence] = useState(0)
  const tipClicks = useRef(0)
  const tipTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  useEffect(() => () => { if (tipTimer.current) clearTimeout(tipTimer.current) }, [])

  async function enter(action: () => Promise<BreastSession>) {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      const session = await action()
      setSession(session)
      navigate(
        session.role === 'patient'
          ? '/patient/workspace'
          : session.role === 'screener'
            ? '/imaging/workspace'
            : '/doctor/workspace'
      )
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setBusy(false)
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = Object.fromEntries(new FormData(event.currentTarget))
    void enter(async () => {
      const token = await breastApi<{ access_token: string }>(
        '/auth/token',
        'POST',
        values
      )
      setSession({ ...token, role: '' })
      const identity = await breastApi<{ role: string; patient_id?: string }>(
        '/workflow/me'
      )
      return { ...token, ...identity }
    })
  }

  function choose(next: Audience) {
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
    document.title = title + ' · 乳衡智枢'
  }, [audience])

  return (
    <main className="login-split">
      <Link className="login-split-back" to="/">
        返回平台首页
      </Link>


      <section className="login-split-card" onPointerDown={rippleAt}>
        <header className="login-split-head">
          <Brand />
          <span className="login-split-eyebrow">SECURE ACCESS · BREASTCARE</span>
          <h1>选择身份，进入乳衡智枢</h1>
          <p>医护与影像人员进入临床工作台，患者进入个人随访空间。</p>
        </header>

        <div className="login-role-tabs" role="tablist" aria-label="选择登录身份">
          <button
            type="button"
            role="tab"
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

            <div className="login-demo">
              <div className="login-demo-heading">
                <strong>演示入口</strong>
                <small>病例均为虚构样例，仅在本机演示环境开放。</small>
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
                  <button
                    className="button button-secondary"
                    disabled={busy}
                    onClick={() =>
                      void enter(() =>
                        breastApi('/demo-session', 'POST', {
                          role: 'patient',
                          scenario: 'malignant'
                        })
                      )
                    }
                  >
                    患者工作台演示
                  </button>
                )}
              </div>
            </div>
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
