import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import {
  Link,
  useNavigate,
  useLocation,
  useSearchParams
} from 'react-router-dom'
import {
  ArrowLeft,
  ArrowRight,
  ShieldCheck,
  Heartbeat
} from '@phosphor-icons/react'
import Brand from '../../components/Brand'
import AnimatedCheckbox from '../../components/AnimatedCheckbox'
import { patientApi } from '../../services/patientApi'
import type { PatientAccount } from '../../services/patientApi'
import { usePatient } from '../../services/PatientContext'

export default function PatientAuth() {
  const { authenticate } = usePatient()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const [params] = useSearchParams()
  const register = pathname.endsWith('/register')
  const recovery = pathname.endsWith('/forgot-password')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [code, setCode] = useState('')
  const [agreed, setAgreed] = useState(false)
  useEffect(() => {
    document.title =
      (register ? '患者注册' : recovery ? '找回密码' : '患者登录') +
      ' · MammoAxis · 乳衡智枢'
  }, [register, recovery])
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const form = new FormData(event.currentTarget)
    if (
      (register || recovery) &&
      form.get('password') !== form.get('confirm')
    ) {
      setError('两次密码输入不一致')
      return
    }
    setBusy(true)
    setError('')
    try {
      if (!register && !recovery && form.get('phone') === 'demo.patient') {
        if (form.get('password') !== 'demo123') throw new Error('演示密码错误')
        const result = await patientApi<{ account: PatientAccount }>(
          '/auth/demo',
          'POST'
        )
        await authenticate(result.account)
        navigate('/patient/workspace', { replace: true })
        return
      }
      const result = await patientApi<{
        account?: PatientAccount
        recoveryCode?: string
      }>(
        '/auth/' + (register ? 'register' : recovery ? 'recover' : 'login'),
        'POST',
        {
          phone: form.get('phone'),
          password: form.get('password'),
          recoveryCode: form.get('recoveryCode'),
          consent: agreed
        }
      )
      if (result.account) await authenticate(result.account)
      if (result.recoveryCode) setCode(result.recoveryCode)
      else navigate('/patient/workspace', { replace: true })
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setBusy(false)
    }
  }
  async function demo(scenario: string) {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      const result = await patientApi<{ account: PatientAccount }>(
        '/auth/demo',
        'POST',
        { scenario }
      )
      await authenticate(result.account)
      navigate('/patient/workspace')
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <main className="pt-auth" id="main-content">
      <section className="pt-auth-story">
        <Brand />
        <div>
          <span className="pt-eyebrow">MAMMOAXIS · PATIENT PORTAL</span>
          <h1>
            每一步健康，
            <br />
            都有迹可循。
          </h1>
          <p>
            从一次乳腺检查，到持续的康复关怀。
            <br />
            把筛查、档案和随访，放在同一个地方。
          </p>
          <img src="/assets/login-patient.jpg" alt="患者健康管理插画" />
        </div>
        <p>
          <ShieldCheck size={20} />
          个人档案 · 辅助筛查 · 持续关怀
        </p>
      </section>
      <section className="pt-auth-form">
        <Link to="/" className="text-link">
          <ArrowLeft size={16} />
          返回平台
        </Link>
        <div className="pt-auth-content">
          <span className="pt-eyebrow">患者服务</span>
          <h2>
            {register
              ? '建立您的健康账号'
              : recovery
                ? '找回账号密码'
                : '欢迎回到乳衡智枢'}
          </h2>
          <p>
            {recovery
              ? '使用注册时保存的恢复码重置密码。当前未接入短信服务。'
              : '手机号与密码登录，本地服务保存您的个人健康管理记录。'}
          </p>
          {code ? (
            <div className="pt-recovery">
              <ShieldCheck size={32} />
              <h3>请妥善保存新的恢复码</h3>
              <p>
                恢复码仅显示一次，用于找回密码，请保存到私人位置。旧恢复码已失效。
              </p>
              <code>{code}</code>
              <button
                className="button"
                onClick={() => {
                  setCode('')
                  navigate(recovery ? '/patient/login' : '/patient/onboarding')
                }}
              >
                我已保存，继续
                <ArrowRight size={16} />
              </button>
            </div>
          ) : (
            <form className="pt-form" onSubmit={submit}>
              <label>
                {register || recovery ? '手机号' : '手机号 / 演示账号'}
                <input
                  name="phone"
                  type="text"
                  inputMode={register || recovery ? 'tel' : 'text'}
                  pattern={
                    register || recovery
                      ? '1[3-9][0-9]{9}'
                      : '1[3-9][0-9]{9}|demo\\.patient'
                  }
                  maxLength={20}
                  defaultValue={
                    !register && !recovery && params.get('demo') === 'patient'
                      ? 'demo.patient'
                      : ''
                  }
                  autoComplete="username"
                  required
                  disabled={busy}
                />
              </label>
              {recovery && (
                <label>
                  账号恢复码
                  <input
                    name="recoveryCode"
                    required
                    maxLength={100}
                    autoComplete="off"
                    disabled={busy}
                  />
                </label>
              )}
              <label>
                {recovery ? '新密码' : '密码'}
                <input
                  name="password"
                  type="password"
                  minLength={register || recovery ? 10 : 1}
                  maxLength={128}
                  defaultValue={
                    !register && !recovery && params.get('demo') === 'patient'
                      ? 'demo123'
                      : ''
                  }
                  autoComplete={
                    register || recovery ? 'new-password' : 'current-password'
                  }
                  required
                  disabled={busy}
                />
              </label>
              {(register || recovery) && (
                <>
                  <small>
                    密码需包含字母和数字，长度 10–128
                    位。手机号尚未短信核验，请使用虚构资料体验。
                  </small>
                  <label>
                    确认密码
                    <input
                      name="confirm"
                      type="password"
                      minLength={10}
                      maxLength={128}
                      autoComplete="new-password"
                      required
                      disabled={busy}
                    />
                  </label>
                </>
              )}
              {register && (
                <label className="pt-check">
                  <AnimatedCheckbox
                    checked={agreed}
                    onChange={(event) => setAgreed(event.target.checked)}
                    required
                  />
                  <span>
                    我已阅读并同意<Link to="/patient/terms">用户协议</Link>和
                    <Link to="/patient/privacy">隐私政策</Link>
                  </span>
                </label>
              )}
              {error && (
                <p className="pt-error" role="alert">
                  {error}
                </p>
              )}
              <button className="button" disabled={busy}>
                {busy
                  ? '正在处理…'
                  : register
                    ? '注册并建档'
                    : recovery
                      ? '重置密码'
                      : '登录患者端'}
                <ArrowRight size={17} />
              </button>
              <div className="pt-between">
                <Link
                  to={
                    register || recovery
                      ? '/patient/login'
                      : '/patient/register'
                  }
                >
                  {register || recovery ? '已有账号，返回登录' : '注册新账号'}
                </Link>
                {!recovery && (
                  <Link to="/patient/forgot-password">忘记密码</Link>
                )}
              </div>
            </form>
          )}
          {!register && !recovery && !code && (
            <div className="pt-demo-entry">
              <p>先体验，再了解</p>
              <button
                className="button button-secondary"
                disabled={busy}
                onClick={() => void demo('screening')}
              >
                <Heartbeat size={19} />
                普通人群演示
              </button>
              <button
                className="button button-secondary"
                disabled={busy}
                onClick={() => void demo('recovery')}
              >
                康复随访演示
              </button>
              <small>
                每个浏览器会话使用隔离的虚构账号。预约、AI
                与医生回复均为模拟联调。
              </small>
              <Link to="/staff/login">工作人员登录</Link>
            </div>
          )}
        </div>
      </section>
    </main>
  )
}

export function PatientPolicy({ privacy = false }: { privacy?: boolean }) {
  return (
    <main className="pt-policy">
      <Brand />
      <h1>{privacy ? '隐私政策与健康信息授权' : '用户协议'}</h1>
      <p>版本日期 2026-11-21 · 本地竞赛原型</p>
      <h2>服务与数据范围</h2>
      <p>
        本地账号、个人自述健康档案、上传资料、筛查流程记录、预约申请、康复日志和沟通记录保存在本机服务的数据库中。请使用虚构资料进行体验。服务尚未接入医院、短信、真实
        AI 模型或真实医生。
      </p>
      <h2>使用与授权</h2>
      <p>
        填写健康档案及上传图片前，需要明确授权。资料用于本人健康管理及本地流程演示。当前没有第三方发送和后台医生共享服务。您可在个人中心调整提醒与授权偏好。
      </p>
      <h2>医学结果与就医</h2>
      <p>
        AI
        页面展示模拟分析流程，无法作出诊断。医生审核、治疗计划和医学诊断需要授权医生及真实机构核实。健康异常请咨询医疗机构。
      </p>
      <h2>账号安全与个人权利</h2>
      <p>
        密码经加盐哈希保存，会话使用 HttpOnly
        Cookie。您可以修改密码、查看和更新自述资料。恢复码用于找回账号，请自行保管。正式提供服务前，仍需完成机构身份、保留期限、删除流程、加密备份及隐私合规审查。
      </p>
      <Link className="button" to="/patient/login">
        返回患者登录
      </Link>
    </main>
  )
}
