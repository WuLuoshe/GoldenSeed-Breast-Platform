import { useState } from 'react'
import type { FormEvent } from 'react'
import { CheckCircle, FloppyDisk, Info } from '@phosphor-icons/react'
import type { ScreeningRecord } from '../../../data/screeningDemo'
import { formatDateTime } from '../../../services/patientCenterModel'
import { nowLocalIso } from '../../../services/patientStore'
import type { ReviewInput } from '../../../services/screeningModel'

type Props = {
  record: ScreeningRecord
  actor: string
  onSave: (input: ReviewInput) => void
}

// 区域 05：医生人工审核。独立于 AI 的人工操作区域，使用中性工作流词汇；
// 保存只写审核字段，不覆盖 AI 原始预测，也不声称病理确诊（医学数据边界 3）。
export default function ScreeningReviewRegion({ record, actor, onSave }: Props) {
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const reviewed = record.review.status === 'reviewed'

  function submit(event: FormEvent) {
    event.preventDefault()
    if (note.trim() === '') {
      setError('请填写审核备注')
      return
    }
    if (note.trim().length > 500) {
      setError('审核备注不超过 500 字')
      return
    }
    setError('')
    onSave({ note: note.trim(), actor, at: nowLocalIso() })
  }

  return (
    <div className="dw-sc__review">
      {reviewed ? (
        <>
          <p className="dw-sc__review-done">
            <CheckCircle size={16} aria-hidden="true" />
            演示审核记录已保存
          </p>
          <p className="dw-sc__frame-row">
            <span>审核人：{record.review.reviewer}</span>
            <span>时间：{record.review.reviewedAt ? formatDateTime(record.review.reviewedAt) : ''}</span>
          </p>
          <p className="dw-caption">{record.review.note}</p>
        </>
      ) : (
        <form className="dw-sc__form" onSubmit={submit} noValidate>
          <label className="dw-sc__field">
            <span>审核备注 <em aria-hidden="true">*</em></span>
            <textarea
              className="dw-sc__review-note"
              rows={3}
              value={note}
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? 'dw-sc-err-review' : undefined}
              onChange={event => setNote(event.target.value)}
            />
            {error && <p className="dw-sc__error" id="dw-sc-err-review" role="alert">{error}</p>}
          </label>
          <button type="submit" className="button button-small">
            <FloppyDisk size={16} aria-hidden="true" />
            保存演示审核记录
          </button>
        </form>
      )}

      {record.review.log.length > 0 && (
        <ul className="dw-sc__review-log" aria-label="审核操作记录">
          {record.review.log.map((entry, index) => (
            <li key={`${entry.at}-${index}`}>
              <span>{entry.at}</span>
              <span>{entry.actor}</span>
              <span>{entry.action}</span>
            </li>
          ))}
        </ul>
      )}

      <p className="dw-note">
        <Info size={18} aria-hidden="true" />
        医生审核为演示流程，不覆盖 AI 原始预测（若接入将独立保留），也不等同于病理确诊。
      </p>
    </div>
  )
}
