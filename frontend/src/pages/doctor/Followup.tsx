import { Navigate } from 'react-router-dom'
import { Empty, Panel } from '../../components/patient/PatientUi'
import { formatDate } from '../../layouts/workflowConfig'
import { useWorkflow } from '../../layouts/PatientLayout'

export default function Followup() {
  const {
    plans,
    eventCard,
    events,
    clinician,
    eventForm,
    feedback,
    reviewed,
    busy,
    eventSubmit,
    patientRole,
    currentPatient,
    patientBase
  } = useWorkflow()
  if (patientRole) return <Navigate to="/patient/followup" replace />
  if (currentPatient.diseaseStage === 'CLOSED')
    return <Navigate to={patientBase + 'profile'} replace />
  if (currentPatient.lesionType === 'PENDING')
    return <Navigate to={patientBase + 'stage3'} replace />
  if (!patientRole && currentPatient.diseaseStage === 'STAGE_3')
    return <Navigate to={patientBase + 'stage3'} replace />
  const cancelledPlans = new Set(
    events.filter((item) => item.kind === 'followup_cancelled').map((item) => item.id)
  )
  return (
    <>
      <Panel title="第三阶段 · 随访与康复">
        <p>
          医生制定计划 → 患者反馈症状和复查情况 → 医生复评 → 更新共享时间线与下次安排。
        </p>
        {plans.map((item) => (
          <div key={item.id}>
            {eventCard(item)}
            <span className="pt-tag">
              {events.some(
                (event) =>
                  event.kind === 'feedback' &&
                  event.detail.related_id === item.id
              )
                ? '已提交反馈'
                : '待反馈'}
            </span>
          </div>
        ))}
        {!plans.length && (
          <Empty
            title="暂无新随访安排"
            detail="医生可在此下达计划，患者端刷新后即可查看。"
          />
        )}
      </Panel>
      {clinician && (
        <Panel title="下达下一次随访安排">
          {eventForm(
            'followup_plan',
            '乳腺随访与复查安排',
            <label>
              随访 / 复查时间
              <input name="date" type="datetime-local" required />
            </label>
          )}
        </Panel>
      )}
      {!clinician && <Panel title="患者症状反馈与复查记录">
        {eventForm(
          'feedback',
          '患者随访反馈',
          <>
            <label>
              关联随访计划
              <select name="related_id">
                <option value="">主动反馈</option>
                {plans.filter(plan => !feedback.some(entry => entry.detail.related_id === plan.id)).map((item) => (
                  <option value={item.id} key={item.id}>
                    {item.title} · {item.detail.date && formatDate(item.detail.date)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              疼痛程度（0–10）
              <input
                name="pain"
                type="number"
                min={0}
                max={10}
                required
                defaultValue={0}
              />
            </label>
          </>
        )}
      </Panel>}
      <Panel title="历史反馈与医生复评">
        {feedback
          .slice()
          .reverse()
          .map((item) => (
            <div key={item.id}>
              {eventCard(item)}
              {(() => {
                const isReviewed = reviewed.has(item.id)
                const planCancelled = Boolean(
                  item.detail.related_id && cancelledPlans.has(item.detail.related_id)
                )
                return (
                  <>
                    <span className="pt-tag">
                      {isReviewed
                        ? '医生已复评'
                        : planCancelled
                          ? '原计划已取消'
                          : '待医生复评'}
                    </span>
                    {clinician && !isReviewed && !planCancelled && (
                      <form className="pt-form bw-inline-review" onSubmit={eventSubmit}>
                        <input type="hidden" name="kind" value="task_complete" />
                        <input type="hidden" name="title" value="医生随访复评" />
                        <input type="hidden" name="related_id" value={item.id} />
                        <label>
                          复评意见
                          <textarea name="notes" required maxLength={2000} />
                        </label>
                        <button className="button button-secondary" disabled={busy}>
                          保存医生复评
                        </button>
                      </form>
                    )}
                  </>
                )
              })()}
            </div>
          ))}
        {events.filter((item) => item.kind === 'task_complete').map(eventCard)}
      </Panel>
    </>
  )
}
