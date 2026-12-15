import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Scan } from '@phosphor-icons/react'
import ScreeningAiRegion from '../../components/doctor/screening/ScreeningAiRegion'
import ScreeningImageViewer from '../../components/doctor/screening/ScreeningImageViewer'
import ScreeningReviewRegion from '../../components/doctor/screening/ScreeningReviewRegion'
import ScreeningTrackingRegion from '../../components/doctor/screening/ScreeningTrackingRegion'
import ScreeningTriageRegion from '../../components/doctor/screening/ScreeningTriageRegion'
import { AiStateBadge, RecordStatusBadge, ReviewStatusBadge } from '../../components/doctor/screening/screeningBits'
import { DOCTOR_SCREENING_PATH, doctorPatientRecordPath } from '../../data/doctorNavMeta'
import { currentDemoDoctor } from '../../data/patientsDemo'
import { screeningDemoNotice } from '../../data/screeningDemo'
import { formatDateTime } from '../../services/patientCenterModel'
import { usePatientStore } from '../../services/patientStore'
import { screeningStore, useScreeningStore } from '../../services/screeningStore'
import '../../styles/screening.css'

const regions = [
  { id: '01', label: '影像资料' },
  { id: '02', label: 'AI 病变识别' },
  { id: '03', label: '病变动态追踪' },
  { id: '04', label: '多模态辅助分诊' },
  { id: '05', label: '医生人工审核' }
]

// 筛查记录详情（第四批 P5）：≥1151px 左影像查看区 + 右业务区域双栏；
// 五个区域同屏对照，用页内目录而非标签页切换。
export default function ScreeningRecordPage() {
  const { recordId } = useParams()
  const { records } = useScreeningStore()
  const { patients } = usePatientStore()
  const record = records.find(item => item.id === recordId)

  if (!record) {
    return (
      <section className="dw-panel dw-sc__empty" aria-label="筛查记录详情">
        <span className="dw-sc__empty-icon"><Scan size={34} weight="duotone" aria-hidden="true" /></span>
        <h1 className="dw-page-title">未找到该筛查记录</h1>
        <p className="dw-caption">编号 {recordId ?? ''} 不在当前演示记录中，可能从未创建或仅存在于其他演示会话。</p>
        <Link className="button" to={DOCTOR_SCREENING_PATH}>返回筛查工作台</Link>
      </section>
    )
  }

  const patient = patients.find(item => item.id === record.patientId)

  return (
    <div className="dw-sc">
      <section className="dw-panel dw-sc__summary" aria-label="筛查记录摘要">
        <div className="dw-sc__summary-head">
          <h1 className="dw-page-title">{record.id}</h1>
          <div className="dw-sc__summary-badges">
            <RecordStatusBadge status={record.status} />
            <AiStateBadge />
            <ReviewStatusBadge status={record.review.status} />
            <span className="dw-sc__badge">虚构演示资料</span>
          </div>
        </div>
        <dl className="dw-sc__summary-meta">
          <div>
            <dt>患者</dt>
            <dd>
              {patient ? <Link className="text-button" to={doctorPatientRecordPath(patient.id)}>{patient.name}（{patient.patientCode}）</Link> : record.patientId}
            </dd>
          </div>
          <div>
            <dt>采集时间</dt>
            <dd>{formatDateTime(record.capturedAt)}</dd>
          </div>
          <div>
            <dt>影像数量</dt>
            <dd>{record.images.length} 张</dd>
          </div>
          <div>
            <dt>采集说明</dt>
            <dd>{record.note === '' ? '未填写' : record.note}</dd>
          </div>
        </dl>
        <div className="dw-sc__summary-foot">
          <Link className="text-button" to={DOCTOR_SCREENING_PATH}>
            <ArrowLeft size={16} aria-hidden="true" />
            返回筛查工作台
          </Link>
          <p className="dw-caption">{screeningDemoNotice}</p>
        </div>
      </section>

      <nav className="dw-sc__toc" aria-label="页面区域">
        {regions.map(region => (
          <a key={region.id} href={`#dw-sc-region-${region.id}`}>{region.id} {region.label}</a>
        ))}
      </nav>

      <div className="dw-sc__detail">
        <div className="dw-sc__viewer-col">
          <section className="dw-panel dw-sc__region" id="dw-sc-region-01" aria-labelledby="dw-sc-title-01">
            <h2 className="dw-sc__region-title" id="dw-sc-title-01">01 影像资料</h2>
            <ScreeningImageViewer images={record.images} />
          </section>
        </div>

        <div className="dw-sc__regions">
          <section className="dw-panel dw-sc__region" id="dw-sc-region-02" aria-labelledby="dw-sc-title-02">
            <h2 className="dw-sc__region-title" id="dw-sc-title-02">02 AI 病变识别</h2>
            <ScreeningAiRegion />
          </section>
          <section className="dw-panel dw-sc__region" id="dw-sc-region-03" aria-labelledby="dw-sc-title-03">
            <h2 className="dw-sc__region-title" id="dw-sc-title-03">03 病变动态追踪</h2>
            <ScreeningTrackingRegion records={records} patientId={record.patientId} />
          </section>
          <section className="dw-panel dw-sc__region" id="dw-sc-region-04" aria-labelledby="dw-sc-title-04">
            <h2 className="dw-sc__region-title" id="dw-sc-title-04">04 多模态辅助分诊</h2>
            <ScreeningTriageRegion />
          </section>
          <section className="dw-panel dw-sc__region" id="dw-sc-region-05" aria-labelledby="dw-sc-title-05">
            <h2 className="dw-sc__region-title" id="dw-sc-title-05">05 医生人工审核</h2>
            <ScreeningReviewRegion
              record={record}
              actor={currentDemoDoctor}
              onSave={input => screeningStore.saveReview(record.id, input)}
            />
          </section>
        </div>
      </div>
    </div>
  )
}
