import { useRef } from 'react'
import { Empty, Panel } from '../../components/patient/PatientUi'
import { breastApi } from '../../services/breastApi'
import { useWorkflow } from '../../layouts/PatientLayout'

export default function Appointments() {
  const { eventForm, events, patientRole, eventCard, canceled, busy, act, patientId, clinician } =
    useWorkflow()
  const cancelRequests = useRef<Record<string, string>>({})
  function cancelRequestId(id: string) {
    return (cancelRequests.current[id] ??= crypto.randomUUID())
  }
  return (
    <>
      <Panel title="就诊与复查安排">
        <p>本页记录就诊意向与安排，尚未连接医院挂号或支付服务。</p>
        {eventForm(
          'appointment',
          clinician ? '医生登记就诊安排' : '乳腺专科就诊意向',
          <label>
            意向时间
            <input type="datetime-local" name="date" required />
          </label>
        )}
      </Panel>
      <Panel title={clinician ? "当前患者就诊记录" : "我的就诊记录"}>
        {patientRole && !events.some(item => item.kind === 'appointment') && (
          <Empty title="暂无就诊记录" detail="提交就诊意向后，您可以在这里查看记录。" />
        )}
        {events
          .filter((item) => item.kind === 'appointment')
          .slice()
          .reverse()
          .map((item) => (
            <div key={item.id}>
              {eventCard(item)}
              {canceled.has(item.id) ? (
                <span className="pt-tag">已取消</span>
              ) : (
                <button
                  className="pt-text-button"
                  disabled={busy}
                  onClick={() =>
                    void act(() =>
                      breastApi(
                        '/workflow/patients/' + patientId + '/events',
                        'POST',
                        {
                          kind: 'appointment_cancel',
                          title: '取消就诊意向',
                          notes: '用户取消本次就诊意向',
                          related_id: item.id,
                          request_id: cancelRequestId(item.id)
                        }
                      )
                    )
                  }
                >
                  取消本次意向
                </button>
              )}
            </div>
          ))}
      </Panel>
    </>
  )
}
