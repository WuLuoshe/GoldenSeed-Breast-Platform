import { Link } from 'react-router-dom'
import { ClipboardText } from '@phosphor-icons/react'
import type { DemoPatient } from '../../../data/patientsDemo'
import { doctorScreeningRecordPath } from '../../../data/doctorNavMeta'
import { formatDateTime } from '../../../services/patientCenterModel'
import type { ScreeningRecord } from '../../../data/screeningDemo'

type Props = {
  records: readonly ScreeningRecord[]
  patients: readonly DemoPatient[]
}

// 待审核快捷列表：最多 5 条，按采集时间倒序；点击直达详情审核区域。
export default function ScreeningAside({ records, patients }: Props) {
  const pending = records
    .filter(record => record.review.status === 'pending')
    .sort((a, b) => b.capturedAt.localeCompare(a.capturedAt))
    .slice(0, 5)
  const nameOf = (id: string) => patients.find(patient => patient.id === id)?.name ?? '未知演示患者'

  return (
    <section className="dw-panel dw-sc__aside" aria-label="待审核记录">
      <h2 className="dw-panel-title">待审核记录</h2>
      {pending.length === 0 ? (
        <p className="dw-caption">当前没有待审核的演示筛查记录。</p>
      ) : (
        <ul>
          {pending.map(record => (
            <li className="dw-sc__aside-item" key={record.id}>
              <Link to={doctorScreeningRecordPath(record.id)}>
                <ClipboardText size={16} aria-hidden="true" />
                <span>
                  <strong>{nameOf(record.patientId)}</strong>
                  <small>{record.id} · {formatDateTime(record.capturedAt)}</small>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      <p className="dw-caption">审核为演示流程，不构成病理确诊。</p>
    </section>
  )
}
