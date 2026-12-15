import { Info } from '@phosphor-icons/react'
import { screeningTrackingNotice } from '../../../data/screeningDemo'
import type { ScreeningRecord } from '../../../data/screeningDemo'
import { formatDateTime } from '../../../services/patientCenterModel'
import { TRACKING_NOT_MEASURED_NOTICE, trackingForPatient } from '../../../services/screeningModel'

type Props = {
  records: readonly ScreeningRecord[]
  patientId: string
}

// 区域 03：病变动态追踪。演示层没有经过验证的病灶—时点对应关系，
// 因此只做时点影像并列并明确「未测量」，不输出百分比或趋势曲线（医学数据边界 5）。
export default function ScreeningTrackingRegion({ records, patientId }: Props) {
  const tracking = trackingForPatient(records, patientId)
  return (
    <div className="dw-sc__frame">
      <p className="dw-note">
        <Info size={18} aria-hidden="true" />
        {screeningTrackingNotice}
      </p>
      {tracking.records.length === 0 ? (
        <p className="dw-caption">该患者暂无筛查记录时点。</p>
      ) : (
        <div className="dw-sc__tracking-grid">
          {tracking.records.map(record => (
            <div className="dw-sc__tracking-cell" key={record.id}>
              {record.images[0] && <img src={record.images[0].src} alt={`时点影像 ${record.id}`} />}
              <small>{record.id} · {formatDateTime(record.capturedAt)}</small>
            </div>
          ))}
        </div>
      )}
      <p className="dw-sc__frame-row">
        <span>面积变化（area_change_percent）：null</span>
        <span>{TRACKING_NOT_MEASURED_NOTICE}</span>
      </p>
    </div>
  )
}
