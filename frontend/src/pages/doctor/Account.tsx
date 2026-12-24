import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Panel } from '../../components/patient/PatientUi'
import { CopilotVisibilitySwitch } from '../../components/agent/CopilotVisibility'
import { roles } from '../../layouts/workflowConfig'
import { useWorkflow } from '../../layouts/PatientLayout'
import {
  breastApi,
  BREAST_ADMIN_SESSION,
  BREAST_SESSION,
  type BreastSession
} from '../../services/breastApi'

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>
}

export default function Account() {
  const navigate = useNavigate()
  const { session, favorite, patientBase, currentPatient, logout } = useWorkflow()
  const [installPrompt, setInstallPrompt] = useState<BeforeInstallPromptEvent | null>(null)
  const [installed, setInstalled] = useState(() =>
    typeof window !== 'undefined' &&
    window.matchMedia?.('(display-mode: standalone)').matches
  )
  const [demoBusy, setDemoBusy] = useState(false)
  const [demoError, setDemoError] = useState('')
  const [portalPassword, setPortalPassword] = useState('')
  const [portalBusy, setPortalBusy] = useState(false)
  const [portalResult, setPortalResult] = useState<{
    username: string
    password: string
  } | null>(null)
  const [portalError, setPortalError] = useState('')
  const [portalExists, setPortalExists] = useState(false)

  useEffect(() => {
    function onBeforeInstall(event: Event) {
      event.preventDefault()
      setInstallPrompt(event as BeforeInstallPromptEvent)
    }
    function onAppInstalled() {
      setInstalled(true)
      setInstallPrompt(null)
    }
    window.addEventListener('beforeinstallprompt', onBeforeInstall)
    window.addEventListener('appinstalled', onAppInstalled)
    return () => {
      window.removeEventListener('beforeinstallprompt', onBeforeInstall)
      window.removeEventListener('appinstalled', onAppInstalled)
    }
  }, [])

  async function installPwa() {
    if (!installPrompt) return
    await installPrompt.prompt()
    const choice = await installPrompt.userChoice
    if (choice.outcome === 'accepted') {
      setInstalled(true)
      setInstallPrompt(null)
    }
  }

  async function switchDemoRole(payload: {
    role: 'clinician' | 'screener' | 'patient'
    scenario?: 'benign' | 'malignant'
    patient_id?: string
  }) {
    if (demoBusy) return
    setDemoBusy(true)
    setDemoError('')
    try {
      const next = await breastApi<BreastSession>(
        '/admin/demo-impersonate',
        'POST',
        payload
      )
      sessionStorage.setItem(BREAST_ADMIN_SESSION, JSON.stringify(session))
      sessionStorage.setItem(BREAST_SESSION, JSON.stringify(next))
      sessionStorage.removeItem('breastcare.lastPatientId')
      navigate(
        next.role === 'patient'
          ? '/patient/workspace'
          : next.role === 'screener'
            ? '/imaging/workspace'
            : '/doctor/workspace'
      )
    } catch (failure) {
      setDemoError((failure as Error).message)
    } finally {
      setDemoBusy(false)
    }
  }

  async function createPortalAccount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (portalBusy || portalPassword.length < 8) return
    setPortalBusy(true)
    setPortalError('')
    setPortalResult(null)
    setPortalExists(false)
    try {
      const created = await breastApi<{ patient_id: string; username: string }>(
        `/patients/${currentPatient.id}/portal-account`,
        'POST',
        { password: portalPassword }
      )
      setPortalResult({ username: created.username, password: portalPassword })
    } catch (failure) {
      const err = failure as Error & { status?: number }
      if (err.status === 409) {
        setPortalExists(true)
        setPortalError('该仿真患者已绑定门户账号，如需重新分配可点击下方「重置并重新生成」。')
      } else {
        setPortalError(err.message)
      }
    } finally {
      setPortalBusy(false)
    }
  }

  async function resetPortalAccount() {
    if (portalBusy || portalPassword.length < 8) return
    setPortalBusy(true)
    setPortalError('')
    setPortalResult(null)
    try {
      await breastApi(`/patients/${currentPatient.id}/portal-account`, 'DELETE')
      const created = await breastApi<{ patient_id: string; username: string }>(
        `/patients/${currentPatient.id}/portal-account`,
        'POST',
        { password: portalPassword }
      )
      setPortalExists(false)
      setPortalResult({ username: created.username, password: portalPassword })
    } catch (failure) {
      setPortalError((failure as Error).message)
    } finally {
      setPortalBusy(false)
    }
  }

  return (
    <>
      <Panel title="个人中心">
        <dl className="pt-details">
          <div>
            <dt>当前身份</dt>
            <dd>{roles[session.role]}</dd>
          </div>
          <div>
            <dt>数据来源</dt>
            <dd>真实认证工作流 / 仿真病例库</dd>
          </div>
          <div>
            <dt>我的收藏</dt>
            <dd>{favorite.length} 篇资料，保存在当前浏览器</dd>
          </div>
        </dl>
        <div className="pt-actions">
          <Link className="button button-secondary" to={patientBase + 'profile'}>
            健康档案
          </Link>
          <Link className="button button-secondary" to={patientBase + 'timeline'}>
            诊疗时间线
          </Link>
          <button className="button button-secondary" onClick={logout}>
            退出当前账号
          </button>
        </div>
      </Panel>

      <Panel title="安装为手机 / 桌面快捷应用（PWA）">
        <p>
          {installed
            ? '当前已以独立桌面应用模式运行。'
            : '可将本平台添加到手机主屏幕或电脑桌面，像原生 App 一样全屏快速打开。'}
        </p>
        {!installed && installPrompt ? (
          <div className="pt-actions">
            <button type="button" className="button" onClick={() => void installPwa()}>
              添加到桌面应用
            </button>
          </div>
        ) : !installed ? (
          <small>
            iPhone / iPad（Safari）：点击底部分享图标 → 选择「添加到主屏幕」；安卓浏览器：点击右上角菜单 → 选择「添加到主屏幕」或「安装应用」。
          </small>
        ) : null}
      </Panel>

      {session.role === 'admin' && (
        <>
          <Panel title="管理员演示控制台">
            <p>
              当前以管理员身份登录，可一键切换不同角色演示视角（顶部提供「返回管理员账号」按钮，无需重新输入密码）。
            </p>
            {demoError && (
              <p role="alert" className="pt-error">
                {demoError}
              </p>
            )}
            <div className="pt-actions">
              <button
                type="button"
                className="button button-secondary"
                disabled={demoBusy}
                onClick={() => void switchDemoRole({ role: 'clinician' })}
              >
                切换医生视角
              </button>
              <button
                type="button"
                className="button button-secondary"
                disabled={demoBusy}
                onClick={() => void switchDemoRole({ role: 'screener' })}
              >
                切换影像 / WSI 视角
              </button>
              <button
                type="button"
                className="button button-secondary"
                disabled={demoBusy}
                onClick={() =>
                  void switchDemoRole({
                    role: 'patient',
                    patient_id: currentPatient.id
                  })
                }
              >
                查看当前患者视角
              </button>
              <button
                type="button"
                className="button button-secondary"
                disabled={demoBusy}
                onClick={() =>
                  void switchDemoRole({ role: 'patient', scenario: 'benign' })
                }
              >
                良性患者演示视角
              </button>
              <button
                type="button"
                className="button button-secondary"
                disabled={demoBusy}
                onClick={() =>
                  void switchDemoRole({ role: 'patient', scenario: 'malignant' })
                }
              >
                恶性患者演示视角
              </button>
            </div>
          </Panel>

          <Panel title="为当前患者生成试用门户账号">
            <p>
              可为当前选中的仿真患者（{currentPatient.id.slice(0, 8)}）生成独立的患者端登录账号（<code>pt_</code> 开头），用于发放给试用者或手机端测试。
            </p>
            <form className="pt-form" onSubmit={createPortalAccount}>
              <label>
                设置患者试用密码（至少 8 位）
                <input
                  type="text"
                  minLength={8}
                  maxLength={72}
                  required
                  value={portalPassword}
                  onChange={(e) => setPortalPassword(e.target.value)}
                  placeholder="例如 TrialPatient2026!"
                />
              </label>
              {portalError && (
                <p role="alert" className="pt-error">
                  {portalError}
                </p>
              )}
              {portalResult && (
                <div className="pt-service-note" role="status">
                  已生成患者账号：<code>{portalResult.username}</code> · 密码：<code>{portalResult.password}</code>
                </div>
              )}
              <div className="pt-actions">
                <button
                  type="submit"
                  className="button"
                  disabled={portalBusy || portalPassword.length < 8}
                >
                  {portalBusy ? '处理中…' : '生成患者门户账号'}
                </button>
                {portalExists && (
                  <button
                    type="button"
                    className="button button-secondary"
                    disabled={portalBusy || portalPassword.length < 8}
                    onClick={() => void resetPortalAccount()}
                  >
                    重置并重新生成
                  </button>
                )}
              </div>
            </form>
          </Panel>
        </>
      )}

      <Panel title="隐私与权限">
        <p>
          患者只能访问自身档案，临床字段和医生计划仅由授权医生维护。会话过期后需要重新登录。请使用仿真/脱敏资料试用。
        </p>
      </Panel>
      <Panel title="助手显示">
        <CopilotVisibilitySwitch />
      </Panel>
    </>
  )
}
