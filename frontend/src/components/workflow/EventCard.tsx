import { Files } from '@phosphor-icons/react'
import { readBreastSession, eventLabels } from '../../services/breastApi'
import type { WorkflowEvent } from '../../services/breastApi'
import { formatDate, roles } from '../../layouts/workflowConfig'

export default function EventCard({
  event,
  patientId,
  onError
}: {
  event: WorkflowEvent
  patientId: string
  onError?: (message: string) => void
}) {
  async function download() {
    try {
      const session = readBreastSession()
      const response = await fetch(
        `/v1/workflow/patients/${patientId}/files/${event.detail.download_id}`,
        { headers: { Authorization: 'Bearer ' + session?.access_token } }
      )
      if (!response.ok) throw new Error('附件读取失败或当前身份无权访问')
      const url = URL.createObjectURL(await response.blob())
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = event.detail.filename || 'report'
      anchor.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (failure) {
      onError?.((failure as Error).message)
    }
  }

  return (
    <article className="bw-event">
      <div className="pt-between">
        <h3>{event.title}</h3>
        <span className="pt-tag">
          {eventLabels[event.kind]} · {roles[event.role]}
        </span>
      </div>
      <time>{formatDate(event.created_at)}</time>
      <p>{event.detail.notes}</p>
      {event.detail.date && <p>安排时间 {formatDate(event.detail.date)}</p>}
      {event.detail.pain !== null && event.detail.pain !== undefined && (
        <p>患者自述疼痛 {event.detail.pain}/10</p>
      )}
      {event.detail.download_id ? (
        <button className="pt-text-button" onClick={() => void download()}>
          <Files size={16} />
          查看附件 {event.detail.filename || '报告'}（{event.detail.size_bytes} 字节）
        </button>
      ) : event.detail.filename && <span>{event.detail.filename}（无可下载文件）</span>}
    </article>
  )
}
