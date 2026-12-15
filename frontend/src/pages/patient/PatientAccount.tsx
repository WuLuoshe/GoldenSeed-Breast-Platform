import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, Bell, ShieldCheck, SignOut } from '@phosphor-icons/react'
import AnimatedCheckbox from '../../components/AnimatedCheckbox'
import { Panel, Empty } from '../../components/patient/PatientUi'
import { patientApi, dateTime } from '../../services/patientApi'
import { usePatient } from '../../services/PatientContext'

export function PatientNotifications() {
  const { data, busy, act } = usePatient()
  return (
    <div className="pt-stack">
      <div className="pt-page-heading pt-between">
        <div>
          <h1>消息通知</h1>
          <p>报告、预约和沟通进度，集中查看。</p>
        </div>
        <button
          className="button button-secondary"
          disabled={busy || !data?.notifications.some((item) => !item.read)}
          onClick={() =>
            void act(
              () => patientApi('/notifications/read', 'POST'),
              '通知已标记为已读'
            )
          }
        >
          全部标记已读
        </button>
      </div>
      <Panel>
        {data?.notifications.length ? (
          <div className="pt-notifications">
            {data.notifications.map((item) => (
              <Link key={item.id} to={item.target}>
                <span className={'pt-icon-tile ' + (item.read ? 'read' : '')}>
                  <Bell size={22} />
                </span>
                <div>
                  <h3>{item.title}</h3>
                  <p>{dateTime(item.created)}</p>
                </div>
                {!item.read && <span className="pt-unread" />}
                <ArrowRight size={17} />
              </Link>
            ))}
          </div>
        ) : (
          <Empty
            title="暂无新消息"
            detail="报告生成、预约和模拟回复通知会显示在这里。"
          />
        )}
      </Panel>
      <Panel title="随访与复诊提醒">
        {data?.preferences.reminders ? (
          <>
            {data.tasks
              .filter((item) => !item.done)
              .map((item) => (
                <Link
                  className="pt-link-card"
                  key={item.id}
                  to="/patient/followup"
                >
                  {item.title} · {dateTime(item.due)}
                  <ArrowRight size={16} />
                </Link>
              ))}
            {data.appointments
              .filter(
                (item) =>
                  item.status === 'booked' && new Date(item.slot) > new Date()
              )
              .map((item) => (
                <Link
                  className="pt-link-card"
                  key={item.id}
                  to={'/patient/appointments/' + item.id}
                >
                  就诊提醒 · {dateTime(item.slot)}
                  <ArrowRight size={16} />
                </Link>
              ))}
          </>
        ) : (
          <p>站内随访提醒已关闭，可在个人中心重新开启。</p>
        )}
        <p className="pt-caption">
          提醒显示在站内，短信及离线推送服务尚未接入。
        </p>
      </Panel>
    </div>
  )
}

export function PatientAccount() {
  const { account, data, busy, act, logout } = usePatient()
  const navigate = useNavigate()
  const [reminders, setReminders] = useState(
    data?.preferences.reminders ?? true
  )
  const [consent, setConsent] = useState(
    data?.preferences.consent ?? data?.profile?.consent ?? false
  )
  const [passwordError, setPasswordError] = useState('')
  async function password(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const values = Object.fromEntries(new FormData(form))
    if (values.password !== values.confirm) {
      setPasswordError('两次密码输入不一致')
      return
    }
    setPasswordError('')
    const saved = await act(
      () => patientApi('/auth/password', 'PUT', values),
      '密码已更新，其他会话已失效'
    )
    if (saved) form.reset()
  }
  async function exit() {
    try {
      await logout()
      navigate('/patient/login')
    } catch {
      setPasswordError('退出失败，请重试')
    }
  }
  return (
    <div className="pt-stack">
      <div className="pt-page-heading">
        <h1>个人中心</h1>
        <p>管理您的资料、隐私偏好与账号安全。</p>
      </div>
      <Panel>
        <div className="pt-account-summary">
          <span className="pt-avatar">
            {data?.profile?.name.slice(0, 1) || '您'}
          </span>
          <div>
            <h2>{data?.profile?.name || '新用户'}</h2>
            <p>
              {account?.phone
                ? account.phone.slice(0, 3) + '****' + account.phone.slice(-4)
                : '独立演示账号'}
            </p>
            <span className="pt-tag">
              {account?.demo ? '虚构数据体验' : '个人账号'}
            </span>
          </div>
        </div>
        <div className="pt-account-links">
          {[
            { path: 'profile', label: '我的健康档案' },
            { path: 'reports', label: '我的筛查报告' },
            { path: 'appointments', label: '我的预约' },
            { path: 'education', label: '我的收藏与科普' },
            { path: 'treatment', label: '诊疗记录' },
            { path: 'followup', label: '康复随访' },
            { path: 'messages', label: '医患交流' },
            { path: 'notifications', label: '消息通知' }
          ].map((item) => (
            <Link key={item.path} to={'/patient/' + item.path}>
              {item.label}
              <ArrowRight size={16} />
            </Link>
          ))}
        </div>
      </Panel>
      <div className="pt-columns">
        <Panel title="隐私授权与提醒">
          <div className="pt-form">
            <label className="pt-check">
              <AnimatedCheckbox
                checked={consent}
                onChange={(event) => setConsent(event.target.checked)}
              />
              <span>允许本地服务继续处理我主动提供的健康资料</span>
            </label>
            <label className="pt-check">
              <AnimatedCheckbox
                checked={reminders}
                onChange={(event) => setReminders(event.target.checked)}
              />
              <span>显示站内随访提醒</span>
            </label>
            <button
              className="button button-secondary"
              disabled={busy}
              onClick={() =>
                void act(
                  () =>
                    patientApi('/preferences', 'PUT', { consent, reminders }),
                  '隐私与提醒偏好已保存'
                )
              }
            >
              保存偏好
            </button>
            <p className="pt-caption">
              关闭授权会停止新增健康资料处理，既有记录保留供本人查看。当前没有向外部医生或医院共享资料。
            </p>
            <div className="pt-actions">
              <Link className="text-link" to="/patient/privacy">
                <ShieldCheck size={17} />
                隐私政策
              </Link>
              <Link className="text-link" to="/patient/terms">
                用户协议
              </Link>
            </div>
          </div>
        </Panel>
        <Panel title="账号安全">
          {account?.demo ? (
            <p>
              当前为独立演示账号。可退出后注册自己的本地账号，体验账号隔离与恢复码找回流程。
            </p>
          ) : (
            <form className="pt-form" onSubmit={password}>
              <label>
                原密码
                <input
                  name="oldPassword"
                  type="password"
                  autoComplete="current-password"
                  required
                  maxLength={128}
                />
              </label>
              <label>
                新密码
                <input
                  name="password"
                  type="password"
                  autoComplete="new-password"
                  minLength={10}
                  maxLength={128}
                  required
                />
              </label>
              <label>
                确认新密码
                <input
                  name="confirm"
                  type="password"
                  autoComplete="new-password"
                  minLength={10}
                  maxLength={128}
                  required
                />
              </label>
              <button className="button button-secondary" disabled={busy}>
                更新密码
              </button>
            </form>
          )}
          {passwordError && (
            <p className="pt-error" role="alert">
              {passwordError}
            </p>
          )}
          <button
            className="pt-text-button"
            onClick={() => void exit()}
            disabled={busy}
          >
            <SignOut size={18} />
            退出登录
          </button>
        </Panel>
      </div>
    </div>
  )
}
