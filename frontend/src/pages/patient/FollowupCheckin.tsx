import { patientCareStage } from '../../services/patientPresentation'
import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import {
  CheckCircle,
  Circle,
  PaperPlaneTilt,
  SealCheck
} from '@phosphor-icons/react'
import { Empty, Panel } from '../../components/patient/PatientUi'
import { usePatientRecord } from '../../hooks/usePatientRecord'
import { useRoleWorkflow } from '../../layouts/WorkflowLayout'
import {
  breastApi,
  diseaseStageLabels,
  diseaseStageOf
} from '../../services/breastApi'
import {
  followupPlansFromEvents,
  patientFeedbackFromEvents
} from '../../services/followupModel'

export default function FollowupCheckin() {
  const { session, patients, navPatientId } = useRoleWorkflow()
  const patientId =
    session.patient_id || navPatientId || patients[0]?.id || ''
  const { data, loading, error, reload } = usePatientRecord(patientId)
  const [symptoms, setSymptoms] = useState('')
  const [notice, setNotice] = useState('')
  const [failure, setFailure] = useState('')
  const [syncPending, setSyncPending] = useState(false)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    setSymptoms('')
    setNotice('')
    setFailure('')
    setSyncPending(false)
  }, [patientId])

  if (!patientId)
    return (
      <Panel>
        <Empty title="未找到患者档案" detail="请重新登录患者账号。" />
      </Panel>
    )

  if (loading && !data)
    return (
      <Panel>
        <p role="status">正在读取随访档案…</p>
      </Panel>
    )

  if (syncPending)
    return (
      <Panel title="反馈已保存，但档案同步失败">
        <p role="alert">{error} 请重新刷新，无需重复提交。</p>
        <button className="button" disabled={loading} onClick={async () => {
          if (await reload()) setSyncPending(false)
        }}>重新刷新</button>
      </Panel>
    )

  if (error || !data)
    return (
      <Panel>
        <Empty
          title="无法读取随访档案"
          detail={error || '请稍后重试或联系医生。'}
        />
      </Panel>
    )

  const stage = diseaseStageOf(data.profile)
  if (stage === 'CLOSED')
    return <Panel title={diseaseStageLabels.CLOSED}>本轮无需随访打卡。</Panel>
  const tasks = followupPlansFromEvents(data.events)
  const feedback = patientFeedbackFromEvents(data.events)
  const checkedTasks = new Set(
    data.events.filter((item) => item.kind === 'feedback').map((item) => item.detail.related_id)
  )

  async function save(taskId: string, notes: string) {
    setNotice('')
    setFailure('')
    setBusy(true)
    try {
      const task = tasks.find((item) => item.id === taskId)
      await breastApi('/workflow/patients/' + patientId + '/events', 'POST', {
        kind: 'feedback',
        title: task ? task.title : '患者随访反馈',
        notes,
        ...(task ? { related_id: task.id } : {})
      })
      if (await reload()) setNotice('反馈已保存到统一档案')
      else setSyncPending(true)
      return true
    } catch (error) {
      setFailure('保存失败，' + (error as Error).message)
      return false
    } finally {
      setBusy(false)
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!symptoms.trim()) {
      setFailure('请填写近期有无不适')
      return
    }
    const taskId = String(new FormData(event.currentTarget).get('task') || '')
    if (await save(taskId, symptoms.trim())) setSymptoms('')
  }

  return (
    <>
      <div className="pt-welcome">
        <div>
          <span className="pt-eyebrow">STAGE 3 · PATIENT CHECK-IN</span>
          <h1>随访打卡与康复反馈</h1>
          <p>按医生下发的计划完成今日任务，并把近期情况同步给医生。</p>
        </div>
        <span className="pt-tag pt-tag-teal">{patientCareStage(data.profile)}</span>
      </div>
      {failure && <p role="alert" className="pt-error">{failure}</p>}
      {notice && <p role="status" className="pt-success pt-feedback">{notice}</p>}

      <Panel title="医生下发的随访计划">
        {!tasks.length && <p>暂无随访计划。</p>}
        <div className="patient-checkin-list">
          {tasks.map((task) => {
            const done = checkedTasks.has(task.id)
            return (
              <article
                className={`patient-checkin-card${done ? ' is-done' : ''}`}
                key={task.id}
                data-task-id={task.id}
              >
                <span className="patient-checkin-mark" aria-hidden="true">
                  {done ? (
                    <CheckCircle size={26} weight="fill" />
                  ) : (
                    <Circle size={26} />
                  )}
                </span>
                <div className="patient-checkin-copy">
                  <strong className="patient-checkin-title">{task.title}</strong>
                  <span className="patient-checkin-meta">
                    {task.scheduledAt && new Date(task.scheduledAt).toLocaleString('zh-CN')}
                  </span>
                  <span className="patient-checkin-meta">{task.notes}</span>
                </div>
                <button
                  type="button"
                  className="patient-checkin-action"
                  disabled={done || busy}
                  onClick={() => void save(task.id, '患者已完成随访打卡')}
                >
                  {done ? '已完成' : '完成打卡'}
                </button>
              </article>
            )
          })}
        </div>
      </Panel>

      <Panel title="症状反馈">
        <form className="patient-feedback-form" onSubmit={submit}>
          <label>
            打卡任务
            <select name="task" defaultValue="">
              <option value="">主动反馈</option>
              {tasks.filter(task => !checkedTasks.has(task.id)).map((task) => (
                <option value={task.id} key={task.id}>
                  {task.title} {task.scheduledAt && new Date(task.scheduledAt).toLocaleDateString("zh-CN")}
                </option>
              ))}
            </select>
          </label>
          <label>
            近期有无不适
            <textarea
              rows={7}
              required
              maxLength={2000}
              value={symptoms}
              onChange={(event) => setSymptoms(event.target.value)}
              placeholder="请记录近期身体感受、复查情况，以及希望向医生咨询的问题"
            />
          </label>
          <div className="patient-feedback-hint">
            <SealCheck size={18} weight="fill" />
            <span>反馈保存后，医生可在统一档案中查看。</span>
          </div>
          <button className="button patient-feedback-submit" disabled={busy}>
            <PaperPlaneTilt size={19} />
            提交反馈
          </button>
        </form>
      </Panel>

      <Panel title="我的打卡记录">
        {feedback.length ? (
          <div className="pt-stack">
            {feedback.map((item) => (
              <article className="bw-event" key={item.id}>
                <div className="pt-between">
                  <h3>{item.task}</h3>
                  <span className="pt-tag">
                    {new Date(item.createdAt).toLocaleString('zh-CN')}
                  </span>
                </div>
                <p>{item.symptoms}</p>
                <p>
                  {item.review
                    ? `医生复评：${item.review}`
                    : '已提交，等待医生复评。'}
                </p>
              </article>
            ))}
          </div>
        ) : (
          <p>还没有打卡记录。</p>
        )}
      </Panel>
    </>
  )
}
