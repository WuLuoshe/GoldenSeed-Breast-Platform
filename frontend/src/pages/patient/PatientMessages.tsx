import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { PaperPlaneTilt, ChatCircleDots } from '@phosphor-icons/react'
import { Link } from 'react-router-dom'
import {
  Panel,
  UploadField,
  AttachmentList
} from '../../components/patient/PatientUi'
import { patientApi, dateTime } from '../../services/patientApi'
import type { Attachment } from '../../services/patientApi'
import { usePatient } from '../../services/PatientContext'

export default function PatientMessages() {
  const { account, data, catalog, busy, act } = usePatient()
  const [doctor, setDoctor] = useState('')
  useEffect(() => {
    if (!doctor && catalog?.doctors[0]) setDoctor(catalog.doctors[0].id)
  }, [catalog, doctor])
  const [files, setFiles] = useState<Attachment[]>([])
  const [uploading, setUploading] = useState(false)
  const end = useRef<HTMLDivElement>(null)
  const messages =
    data?.messages
      .filter((item) => item.doctor === doctor)
      .slice()
      .reverse() || []
  useEffect(() => {
    end.current?.scrollIntoView({ block: 'nearest' })
  }, [messages.length, doctor])
  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const values = Object.fromEntries(new FormData(form))
    const saved = await act(
      () =>
        patientApi('/messages', 'POST', {
          ...values,
          doctor,
          files: files.map((file) => file.id)
        }),
      '留言已在本地保存，待接入真实医生服务'
    )
    if (saved) {
      setFiles([])
      form.reset()
    }
  }
  return (
    <div className="pt-stack">
      <div className="pt-page-heading">
        <h1>把关心的问题，认真记录</h1>
        <p>
          按医生整理沟通记录，支持关联图片与筛查报告。当前留言仅在本地保存。
        </p>
      </div>
      <div className="pt-chat-layout">
        <Panel title="沟通对象">
          <div className="pt-chat-doctors">
            {catalog?.doctors.map((item) => (
              <button
                key={item.id}
                className={doctor === item.id ? 'selected' : ''}
                onClick={() => setDoctor(item.id)}
              >
                <ChatCircleDots size={23} />
                <span>
                  <strong>{item.name}</strong>
                  <small>{item.department}</small>
                </span>
              </button>
            ))}
          </div>
        </Panel>
        <Panel
          title={catalog?.doctors.find((item) => item.id === doctor)?.name}
        >
          <div
            className="pt-chat-history"
            aria-label="历史沟通记录"
            role="log"
            aria-live="polite"
          >
            {messages.length ? (
              messages.map((item) => (
                <article
                  className={
                    'pt-message ' +
                    (item.direction === 'patient' ? 'outgoing' : '')
                  }
                  key={item.id}
                >
                  <time>{dateTime(item.created)}</time>
                  <div>
                    <p>{item.text}</p>
                    <AttachmentList files={item.files} />
                    {item.report && (
                      <Link
                        className="text-link"
                        to={'/patient/reports/' + item.report}
                      >
                        查看关联报告
                      </Link>
                    )}
                  </div>
                  <small>
                    {item.simulated
                      ? '系统生成的模拟回复'
                      : '已本地保存 · 未发送给真实医生'}
                  </small>
                </article>
              ))
            ) : (
              <div className="pt-empty">
                <ChatCircleDots size={32} />
                <h3>从一条留言开始</h3>
                <p>记录希望在复诊时咨询的问题。</p>
              </div>
            )}
            <div ref={end} />
          </div>
          <form className="pt-form" onSubmit={send}>
            <label>
              留言内容
              <textarea
                name="text"
                required
                maxLength={2000}
                placeholder="描述您希望咨询的问题…"
              />
            </label>
            <label>
              关联我的报告
              <select name="report">
                <option value="">不关联报告</option>
                {data?.reports.map((item) => (
                  <option value={item.id} key={item.id}>
                    {dateTime(item.created)} · {item.id.slice(0, 8)}
                  </option>
                ))}
              </select>
            </label>
            <UploadField
              files={files}
              onChange={setFiles}
              onBusy={setUploading}
            />
            <div className="pt-actions">
              <button className="button" disabled={busy || uploading}>
                <PaperPlaneTilt size={17} />
                保存留言
              </button>
              {account?.demo && (
                <button
                  type="button"
                  className="button button-secondary"
                  disabled={busy}
                  onClick={() =>
                    void act(
                      () =>
                        patientApi('/messages/demo-reply', 'POST', { doctor }),
                      '已生成模拟回复'
                    )
                  }
                >
                  体验模拟医生回复
                </button>
              )}
            </div>
          </form>
        </Panel>
      </div>
    </div>
  )
}
