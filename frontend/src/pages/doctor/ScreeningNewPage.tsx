import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeft, CheckCircle, UserPlus } from '@phosphor-icons/react'
import ScreeningForm from '../../components/doctor/screening/ScreeningForm'
import { DOCTOR_SCREENING_PATH, doctorScreeningRecordPath } from '../../data/doctorNavMeta'
import { screeningDemoNotice } from '../../data/screeningDemo'
import type { ScreeningImageAsset, ScreeningRecord } from '../../data/screeningDemo'
import type { NewScreeningDraft } from '../../services/screeningModel'
import { patientStore, usePatientStore } from '../../services/patientStore'
import { screeningStore, useScreeningStore } from '../../services/screeningStore'
import '../../styles/screening.css'

// 新建筛查记录（第四批 P4）：独立页面、单页表单，创建成功后给出明确反馈，
// 并保证工作台列表、统计与待审核辅助区立即可见。
export default function ScreeningNewPage() {
  const { patients } = usePatientStore()
  const { records } = useScreeningStore()
  const [created, setCreated] = useState<ScreeningRecord | null>(null)

  function submit(draft: NewScreeningDraft, images: ScreeningImageAsset[]) {
    const record = screeningStore.addRecord(draft, images)
    patientStore.recordVisit(draft.patientId)
    setCreated(record)
  }

  return (
    <div className="dw-sc">
      <header className="dw-sc__head">
        <div>
          <h1 className="dw-page-title">新建筛查记录</h1>
          <p className="dw-caption">{screeningDemoNotice}</p>
        </div>
        <Link className="button button-secondary" to={DOCTOR_SCREENING_PATH}>
          <ArrowLeft size={16} aria-hidden="true" />
          返回筛查工作台
        </Link>
      </header>

      {created ? (
        <section className="dw-panel dw-sc__success" aria-labelledby="dw-sc-success-title">
          <span className="dw-sc__success-icon"><CheckCircle size={34} weight="duotone" aria-hidden="true" /></span>
          <h2 className="dw-panel-title" id="dw-sc-success-title">保存成功（演示）</h2>
          <p className="dw-sc__success-line">记录 {created.id} 已保存为演示筛查记录，工作台列表与统计已同步更新。</p>
          <p className="dw-caption">影像仅保存在本次演示会话的内存中，未上传任何服务器。</p>
          <div className="dw-sc__form-actions">
            <Link className="button" to={doctorScreeningRecordPath(created.id)}>
              查看记录详情 <UserPlus size={16} aria-hidden="true" />
            </Link>
            <Link className="button button-secondary" to={DOCTOR_SCREENING_PATH}>返回工作台</Link>
            <button type="button" className="text-button" onClick={() => setCreated(null)}>继续新建一条</button>
          </div>
        </section>
      ) : (
        <ScreeningForm patients={patients} records={records} onSubmit={submit} />
      )}
    </div>
  )
}
