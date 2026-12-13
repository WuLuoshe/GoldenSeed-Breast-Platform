import { useEffect, useRef, useState } from 'react'
import type { ChangeEvent, FormEvent } from 'react'
import { ArrowLeft, FloppyDisk, Image as ImageIcon, Trash } from '@phosphor-icons/react'
import { Link } from 'react-router-dom'
import { careStageLabels } from '../../../data/doctorHomeDemo'
import { DOCTOR_SCREENING_PATH } from '../../../data/doctorNavMeta'
import type { DemoPatient } from '../../../data/patientsDemo'
import { screeningConsentNotice } from '../../../data/screeningDemo'
import type { ScreeningImageAsset, ScreeningRecord } from '../../../data/screeningDemo'
import { formatDateTime } from '../../../services/patientCenterModel'
import { validateNewScreening } from '../../../services/screeningModel'
import type { NewScreeningDraft, NewScreeningErrors } from '../../../services/screeningModel'
import { nowLocalIso } from '../../../services/patientStore'

type LocalFile = { id: string; name: string; url: string }

type Props = {
  patients: readonly DemoPatient[]
  records: readonly ScreeningRecord[]
  onSubmit: (draft: NewScreeningDraft, images: ScreeningImageAsset[]) => void
}

const MAX_IMAGES = 4
const MAX_BYTES = 8 * 1024 * 1024
const ACCEPTED = ['image/png', 'image/jpeg']

// 新建筛查记录：单页表单。影像仅用 object URL 做本地演示预览，不上传服务器；
// 移除与卸载时 revoke，提交后所有权转移给 store，避免内存泄漏（任务书 P4）。
export default function ScreeningForm({ patients, records, onSubmit }: Props) {
  const [patientId, setPatientId] = useState('')
  const [capturedAt, setCapturedAt] = useState(() => nowLocalIso())
  const [note, setNote] = useState('')
  const [files, setFiles] = useState<LocalFile[]>([])
  const [errors, setErrors] = useState<NewScreeningErrors>({})
  const [fileError, setFileError] = useState('')
  const [confirming, setConfirming] = useState(false)
  const ownedUrls = useRef<Set<string>>(new Set())

  useEffect(() => {
    const urls = ownedUrls.current
    return () => urls.forEach(url => URL.revokeObjectURL(url))
  }, [])

  const patientRecords = records.filter(record => record.patientId === patientId)
  const latest = patientRecords.length > 0
    ? patientRecords.reduce((a, b) => (a.capturedAt >= b.capturedAt ? a : b))
    : null

  function onPickFiles(event: ChangeEvent<HTMLInputElement>) {
    const picked = Array.from(event.target.files ?? [])
    event.target.value = ''
    const room = MAX_IMAGES - files.length
    if (picked.length === 0) return
    if (picked.length > room) setFileError(`最多添加 ${MAX_IMAGES} 张影像，本次仅取前 ${room} 张。`)
    const next: LocalFile[] = []
    for (const file of picked.slice(0, room)) {
      if (!ACCEPTED.includes(file.type)) {
        setFileError(`仅支持 PNG / JPEG 演示影像，已跳过 ${file.name}。`)
        continue
      }
      if (file.size > MAX_BYTES) {
        setFileError(`${file.name} 超过 8MB，已跳过。`)
        continue
      }
      const url = URL.createObjectURL(file)
      ownedUrls.current.add(url)
      next.push({ id: `IMG-${Date.now()}-${next.length}`, name: file.name, url })
    }
    if (next.length > 0) setFiles(prev => [...prev, ...next])
  }

  function removeFile(id: string) {
    setFiles(prev => {
      const target = prev.find(item => item.id === id)
      if (target) {
        ownedUrls.current.delete(target.url)
        URL.revokeObjectURL(target.url)
      }
      return prev.filter(item => item.id !== id)
    })
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    const nextErrors = validateNewScreening({ patientId, capturedAt, note }, files, nowLocalIso())
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) return
    setConfirming(true)
  }

  function confirmSave() {
    const images: ScreeningImageAsset[] = files.map(file => ({
      id: file.id,
      src: file.url,
      source: 'local-demo',
      fileName: file.name,
      captureTime: capturedAt
    }))
    // 所有权转移给 store：不再由本组件 revoke。
    files.forEach(file => ownedUrls.current.delete(file.url))
    setFiles([])
    onSubmit({ patientId, capturedAt, note }, images)
  }

  return (
    <form className="dw-panel dw-sc__form" onSubmit={submit} noValidate>
      <div className="dw-sc__form-grid">
        <label className="dw-sc__field">
          <span>选择患者 <em aria-hidden="true">*</em></span>
          <select
            className="dw-sc__patient-select"
            value={patientId}
            aria-invalid={errors.patientId ? true : undefined}
            aria-describedby={errors.patientId ? 'dw-sc-err-patient' : undefined}
            onChange={event => setPatientId(event.target.value)}
          >
            <option value="">请选择已有患者</option>
            {patients.map(patient => (
              <option key={patient.id} value={patient.id}>
                {patient.name}（{patient.patientCode}）· {patient.businessStages.map(stage => careStageLabels[stage]).join('、') || '未选择阶段'}
              </option>
            ))}
          </select>
          {errors.patientId && <p className="dw-sc__error" id="dw-sc-err-patient" role="alert">{errors.patientId}</p>}
          <p className="dw-sc__patient-echo">
            {patientId === ''
              ? '患者资料复用第三批患者中心目录，不创建第二套患者体系。'
              : `该患者已有 ${patientRecords.length} 条演示筛查记录${latest ? `，最近采集 ${formatDateTime(latest.capturedAt)}` : ''}。`}
          </p>
        </label>

        <label className="dw-sc__field">
          <span>采集时间 <em aria-hidden="true">*</em></span>
          <input
            type="datetime-local"
            value={capturedAt}
            aria-invalid={errors.capturedAt ? true : undefined}
            aria-describedby={errors.capturedAt ? 'dw-sc-err-captured' : undefined}
            onChange={event => setCapturedAt(event.target.value)}
          />
          {errors.capturedAt && <p className="dw-sc__error" id="dw-sc-err-captured" role="alert">{errors.capturedAt}</p>}
        </label>
      </div>

      <div className="dw-sc__field dw-sc__field--wide dw-sc__upload">
        <span>乳腺影像（1 - {MAX_IMAGES} 张） <em aria-hidden="true">*</em></span>
        <div className="dw-sc__upload-drop">
          <input type="file" accept="image/png,image/jpeg" multiple aria-label="选择乳腺影像演示文件" onChange={onPickFiles} />
          <p className="dw-caption">仅做浏览器本地预览（object URL），本原型不上传服务器；刷新后预览失效。</p>
        </div>
        {fileError && <p className="dw-sc__error" role="alert">{fileError}</p>}
        {errors.images && <p className="dw-sc__error" role="alert">{errors.images}</p>}
        {files.length > 0 && (
          <div className="dw-sc__thumbs">
            {files.map(file => (
              <div className="dw-sc__thumb" key={file.id}>
                <img src={file.url} alt={`待上传演示影像 ${file.name}`} />
                <small>{file.name}</small>
                <button type="button" className="text-button dw-sc__thumb-remove" onClick={() => removeFile(file.id)}>
                  <Trash size={15} aria-hidden="true" />
                  移除
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      <label className="dw-sc__field dw-sc__field--wide">
        <span>采集说明（可选）</span>
        <textarea rows={3} value={note} onChange={event => setNote(event.target.value)} />
      </label>

      <p className="dw-note dw-sc__consent">
        <ImageIcon size={18} aria-hidden="true" />
        {screeningConsentNotice}
      </p>

      {confirming && (
        <div className="dw-sc__form-confirm" role="alert">
          <p>确认保存该演示筛查记录（{files.length} 张本地演示影像）？记录仅存在于本次演示会话。</p>
          <div className="dw-sc__form-confirm-actions">
            <button type="button" className="button" onClick={confirmSave}>确认保存</button>
            <button type="button" className="button button-secondary" onClick={() => setConfirming(false)}>返回修改</button>
          </div>
        </div>
      )}

      <div className="dw-sc__form-actions">
        <button type="submit" className="button">
          <FloppyDisk size={17} aria-hidden="true" />
          保存演示筛查记录
        </button>
        <Link className="button button-secondary" to={DOCTOR_SCREENING_PATH}>
          <ArrowLeft size={16} aria-hidden="true" />
          取消返回
        </Link>
      </div>
    </form>
  )
}
