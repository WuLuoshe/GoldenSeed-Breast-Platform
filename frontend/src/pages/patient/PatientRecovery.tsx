import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  Heartbeat,
  CheckCircle,
  Clock,
  ShieldCheck
} from '@phosphor-icons/react'
import {
  Panel,
  Empty,
  UploadField,
  AttachmentList
} from '../../components/patient/PatientUi'
import { patientApi, dateTime } from '../../services/patientApi'
import type { Attachment } from '../../services/patientApi'
import { usePatient } from '../../services/PatientContext'

export function PatientTreatment() {
  const { data } = usePatient()
  const clinical = data?.clinical
  return (
    <div className="pt-stack">
      <div className="pt-page-heading">
        <h1>诊疗与治疗管理</h1>
        <p>医生核实的诊断和治疗安排，与您的个人记录清楚分开。</p>
      </div>
      <Panel title="医学诊断与治疗方案">
        {clinical ? (
          <>
            <span className="pt-tag">{clinical.label} · 虚构演示</span>
            <h3>{clinical.diagnosis}</h3>
            <p>来源 {clinical.doctor}</p>
            <div className="pt-treatment-plan">
              <ShieldCheck size={25} />
              <div>
                <h3>医生来源的只读方案</h3>
                <p>{clinical.plan}</p>
              </div>
            </div>
            <label className="pt-progress-label">
              演示治疗进度
              <progress max={100} value={clinical.progress} />
              <span>{clinical.progress}% · 仅虚构流程进度</span>
            </label>
          </>
        ) : (
          <Empty
            title="暂无医生核实的诊疗记录"
            detail={
              data?.profile?.selfDiagnosed
                ? '您的自述确诊信息已保存在档案中。真实诊断和治疗计划需由授权医生核实接入。'
                : '如已有诊疗资料，可上传到健康档案，方便后续专业核实。'
            }
            to="/patient/profile"
            label="查看健康档案"
          />
        )}
      </Panel>
      <Panel title="诊疗时间轴">
        {clinical ? (
          <ol className="pt-timeline">
            {clinical.events.map((event, index) => (
              <li key={index}>
                <span />
                <div>
                  <time>{event.date}</time>
                  <h3>{event.title}</h3>
                  <p>来源为虚构演示档案</p>
                </div>
              </li>
            ))}
          </ol>
        ) : (
          <Empty
            title="尚无历史诊疗事件"
            detail="手术、放疗、化疗等记录将由授权医疗系统提供，患者端只读查看。"
          />
        )}
      </Panel>
      <Panel title="个人康复记录">
        <p>
          您可以持续记录身体感受。康复日志为患者自述，不会修改医生治疗方案。
        </p>
        <Link className="button button-secondary" to="/patient/followup">
          记录康复情况
          <ArrowRight size={17} />
        </Link>
      </Panel>
    </div>
  )
}

export function PatientFollowup() {
  const { data, busy, act } = usePatient()
  const [files, setFiles] = useState<Attachment[]>([])
  const [uploading, setUploading] = useState(false)
  const [task, setTask] = useState('')
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const values = Object.fromEntries(new FormData(form))
    const saved = await act(
      () =>
        patientApi('/logs', 'POST', {
          ...values,
          pain: Number(values.pain),
          files: files.map((file) => file.id),
          task
        }),
      '康复日志已保存'
    )
    if (saved) {
      setFiles([])
      setTask('')
      form.reset()
    }
  }
  return (
    <div className="pt-stack">
      <div className="pt-page-heading">
        <h1>康复随访，让关怀持续</h1>
        <p>记录疼痛、进食与上肢活动变化，为下一次复诊做好准备。</p>
      </div>
      <div className="pt-columns">
        <div className="pt-stack">
          <Panel title="随访计划与复诊提醒">
            {data?.tasks.length ? (
              data.tasks.map((item) => (
                <div className="pt-task" key={item.id}>
                  {item.done ? <CheckCircle size={24} /> : <Clock size={24} />}
                  <div>
                    <h3>{item.title}</h3>
                    <p>
                      {dateTime(item.due)} · {item.doctor}
                    </p>
                    <small>
                      {item.done
                        ? '问卷已提交'
                        : new Date(item.due) < new Date()
                          ? '已到随访时间，请留意'
                          : '待完成'}
                    </small>
                  </div>
                  <button
                    className="button button-secondary button-small"
                    disabled={item.done}
                    onClick={() => {
                      setTask(item.id)
                      document
                        .getElementById('recovery-log')
                        ?.scrollIntoView({ behavior: 'smooth' })
                    }}
                  >
                    {item.done ? '已完成' : '填写问卷'}
                  </button>
                </div>
              ))
            ) : (
              <Empty
                title="暂无医生下达的随访计划"
                detail="接入医生服务后将在这里显示。您仍可主动记录个人康复情况。"
              />
            )}
          </Panel>
          <Panel title="记录今天的康复情况">
            <form className="pt-form" id="recovery-log" onSubmit={submit}>
              <label>
                关联随访任务
                <select
                  value={task}
                  onChange={(event) => setTask(event.target.value)}
                >
                  <option value="">主动记录，不关联任务</option>
                  {data?.tasks
                    .filter((item) => !item.done)
                    .map((item) => (
                      <option value={item.id} key={item.id}>
                        {item.title}
                      </option>
                    ))}
                </select>
              </label>
              <div className="pt-form-grid">
                <label>
                  疼痛程度（0 无痛，10 最痛）
                  <input
                    name="pain"
                    type="number"
                    min={0}
                    max={10}
                    required
                    defaultValue={0}
                  />
                </label>
                <label>
                  进食情况
                  <select name="eating" required>
                    <option>正常</option>
                    <option>需要软食</option>
                    <option>进食困难</option>
                    <option>其他</option>
                  </select>
                </label>
                <label>
                  上肢活动情况
                  <select name="swallowing" required>
                    <option>正常</option>
                    <option>轻微不适</option>
                    <option>明显困难</option>
                    <option>其他</option>
                  </select>
                </label>
              </div>
              <label>
                其他不适与想告诉医生的变化
                <textarea name="notes" maxLength={2000} />
              </label>
              <UploadField
                files={files}
                onChange={setFiles}
                onBusy={setUploading}
              />
              <button className="button" disabled={busy || uploading}>
                <Heartbeat size={18} />
                保存康复记录
              </button>
              <small>
                本页用于记录，尚未实时发送给医生。如不适加重，请及时联系您的医疗团队。
              </small>
            </form>
          </Panel>
        </div>
        <Panel title="历史随访与康复日志">
          {data?.logs.length ? (
            <div className="pt-stack">
              {data.logs.map((item) => (
                <article className="pt-log" key={item.id}>
                  <time>{dateTime(item.created)}</time>
                  <h3>疼痛 {item.pain}/10</h3>
                  <p>
                    进食 · {item.eating}
                    <br />
                    上肢活动 · {item.swallowing}
                  </p>
                  {item.notes && <p>{item.notes}</p>}
                  <span className="pt-tag">
                    {item.task ? '随访问卷' : '个人记录'} · 患者自述
                  </span>
                  <AttachmentList files={item.files} />
                </article>
              ))}
            </div>
          ) : (
            <Empty
              title="还没有康复日志"
              detail="从今天开始，记录一次身体感受。"
            />
          )}
        </Panel>
      </div>
    </div>
  )
}
