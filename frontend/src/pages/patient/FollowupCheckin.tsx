import { PlanChart } from '../../components/RecordStats'
import { planStats } from '../../services/workspaceStats'
import PatientArt from '../../components/patient/PatientArt'
import { patientCareStage } from '../../services/patientPresentation'
import { useEffect, useState, useRef } from 'react'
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
  followupStatus,
  planRequest,
  type PlanRequest,
  patientFeedbackFromEvents
} from '../../services/followupModel'

export default function FollowupCheckin() {
  const { session, patients, navPatientId } = useRoleWorkflow()
  const patientId =
    session.patient_id || navPatientId || patients[0]?.id || ''
  return <PatientCheckin key={patientId} patientId={patientId} />
}

function PatientCheckin({ patientId }: { patientId: string }) {
  const { data, loading, error, reload } = usePatientRecord(patientId)
  const [planFilter,setPlanFilter]=useState('')
  const draftKey = 'breastcare.followup.draft.' + patientId
  const [draft, setDraft] = useState(() => {
    try {
      const value = patientId && JSON.parse(sessionStorage.getItem(draftKey) || 'null')
      if (typeof value?.taskId === 'string' && typeof value.symptoms === 'string')
        return { taskId: String(value.taskId), symptoms: String(value.symptoms).slice(0, 2000) }
    } catch { /* 存储不可用或草稿损坏 */ }
    return { taskId: '', symptoms: '' }
  })
  useEffect(() => {
    if (!patientId) return
    try {
      if (draft.taskId || draft.symptoms) sessionStorage.setItem(draftKey, JSON.stringify(draft))
      else sessionStorage.removeItem(draftKey)
    } catch { /* 保留内存中的输入 */ }
  }, [draft, draftKey, patientId])
  const { taskId: selectedTask, symptoms } = draft
  const [notice, setNotice] = useState('')
  const [failure, setFailure] = useState('')
  const [syncPending, setSyncPending] = useState(false)
  const pending = useRef<PlanRequest | null>(null)
  const saving = useRef(false)
  useEffect(() => {
    if (data && window.location.hash === '#progress') document.getElementById('progress')?.scrollIntoView()
  }, [data])
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!symptoms.trim()) return
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault()
      event.returnValue = true
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [symptoms])

  if (!patientId)
    return (
      <Panel>
        <Empty title="未找到患者档案" detail="请重新登录患者账号。" />
      </Panel>
    )

  if ((loading && !data) || (data && data.patient.id !== patientId))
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

  if (!data)
    return (
      <Panel>
        <Empty
          title="无法读取随访档案"
          detail={error || '请稍后重试或联系医生。'}
        />
        <button className="button" onClick={()=>void reload()}>重试</button>
      </Panel>
    )

  const stage = diseaseStageOf(data.profile)
  if (stage === 'CLOSED')
    return <Panel title={diseaseStageLabels.CLOSED}>本轮无需随访打卡。</Panel>
  const { plans: tasks, open, next, past } = followupStatus(data.events)
  const {states}=planStats(data.events)
  const activePlan = [...states.values()].some(s=>s===planFilter) ? planFilter : ''
  const feedback = patientFeedbackFromEvents(data.events)
  const checkedTasks = new Set(
    data.events.filter((item) => item.kind === 'feedback').map((item) => item.detail.related_id)
  )
  const taskUnavailable = !!selectedTask && !open.some(task => task.id === selectedTask)

  async function save(taskId: string, notes: string, submittingDraft = false) {
    if (saving.current || loading) return false
    saving.current = true
    setNotice('')
    setFailure('')
    setBusy(true)
    try {
      const task = tasks.find((item) => item.id === taskId)
      pending.current = planRequest(pending.current, patientId, { taskId, notes })
      await breastApi('/workflow/patients/' + patientId + '/events', 'POST', {
        kind: 'feedback',
        request_id: pending.current.id,
        title: task ? task.title : '患者随访反馈',
        notes,
        ...(task ? { related_id: task.id } : {})
      })
      pending.current = null
      if (submittingDraft) {
        try {
          if (sessionStorage.getItem(draftKey) === JSON.stringify(draft)) sessionStorage.removeItem(draftKey)
        } catch { /* 存储不可用 */ }
        setDraft({ taskId: '', symptoms: '' })
      }
      if (await reload()) setNotice('反馈已保存到统一档案')
      else setSyncPending(true)
      return true
    } catch (error) {
      setFailure('保存失败，' + (error as Error).message)
      return false
    } finally {
      saving.current = false
      setBusy(false)
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!symptoms.trim()) {
      setFailure('请填写近期有无不适')
      return
    }
    if (taskUnavailable) return
    await save(selectedTask, symptoms.trim().slice(0, 2000), true)
  }

  return (
    <>
      <div className="pt-welcome care-checkin">
        <PatientArt topic="followup" />
        <div>
          <h1>{next ? '下次随访' : open.length ? '待反馈计划' : '暂无新安排'}</h1>
          <p>{next?.scheduledAt ? new Date(next.scheduledAt).toLocaleString('zh-CN') :
            open.length ? '暂无新的随访日期，请核对下方计划。' : '医生发布计划后，可在这里刷新查看。'}</p>
          {!!past.length && <p>{past.length} 项已到期未反馈</p>}
          <small>当前诊疗阶段 · {patientCareStage(data.profile)}</small>
        </div>
        <button className="button button-secondary" disabled={busy || loading} onClick={() => void reload()}>{loading ? '正在刷新…' : '刷新安排'}</button>
      </div>
      {busy && <p role="status">正在保存反馈…</p>}
      {error && <p role="alert">刷新失败，当前为上次读取的安排。{error}</p>}
      {failure && <p role="alert" className="pt-error">{failure}</p>}
      {notice && <p role="status" className="pt-success pt-feedback">{notice}</p>}

      <div className="rs-box"><PlanChart events={data.events} active={activePlan} choose={setPlanFilter} personal/></div>
      <Panel title="医生下发的随访计划">
        {!tasks.length && <p>没有计划时，也可以在下方主动反馈。</p>}
        <div className="patient-checkin-list">
          {[...open, ...tasks.filter(t => checkedTasks.has(t.id))].filter(t=>!activePlan || states.get(t.id)===activePlan).map((task) => {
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
                  disabled={done || busy || loading}
                  onClick={() => {
                    if (symptoms.trim() && !window.confirm('打卡不会提交下方已填写的症状。仍要单独打卡吗？')) return
                    void save(task.id, '患者已完成随访打卡')
                  }}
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
            <select name="task" value={selectedTask} disabled={busy || loading}
              onChange={event => setDraft({ ...draft, taskId: event.target.value })}>
              {taskUnavailable && <option value={selectedTask} disabled>原任务已完成或取消</option>}
              <option value="">主动反馈</option>
              {tasks.filter(task => !checkedTasks.has(task.id)).map((task) => (
                <option value={task.id} key={task.id}>
                  {task.title} {task.scheduledAt && new Date(task.scheduledAt).toLocaleDateString("zh-CN")}
                </option>
              ))}
            </select>
          </label>
          {taskUnavailable && <p role="alert">请先核对下方打卡记录。如需继续提交，请重新选择任务或主动反馈。</p>}
          <label>
            近期有无不适
            <textarea
              rows={4}
              required
              maxLength={2000}
              value={symptoms}
              disabled={busy || loading}
              onChange={(event) => setDraft({ ...draft, symptoms: event.target.value })}
              placeholder="请记录近期身体感受、复查情况，以及希望向医生咨询的问题"
            />
          </label>
          <div className="patient-feedback-hint">
            <SealCheck size={18} weight="fill" />
            <span>反馈保存后，医生可在统一档案中查看。</span>
          </div>
          <button className="button patient-feedback-submit" disabled={busy || loading || taskUnavailable}>
            <PaperPlaneTilt size={19} />
            {busy ? '正在保存…' : '提交反馈'}
          </button>
        </form>
      </Panel>

      <div id="progress" />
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
