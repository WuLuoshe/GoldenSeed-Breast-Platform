import SectionArt from '../workflow/SectionArt'
import { useState } from 'react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  UploadSimple,
  X,
  FileText,
  CheckCircle
} from '@phosphor-icons/react'
import { fileUrl, patientApi, uploadPatientFile } from '../../services/patientApi'
import type { Attachment } from '../../services/patientApi'

export function Panel({
  title,
  icon,
  children,
  className = '',
  action
}: {
  title?: string
  icon?: ReactNode
  children: ReactNode
  className?: string
  action?: ReactNode
}) {
  const artwork = title && ([
    [/处理记录/, 'history'], [/信息核对/, 'review'], [/资料接收/, 'reports'], [/提交复核/, 'review'], [/AI|辅助提示/, 'upload'], [/诊断分流/, 'review'], [/定期观察/, 'planning'],
    [/病理|切片/, 'pathology'], [/随访|复评/, 'followup'], [/检查|影像/, 'screening'],
    [/治疗|方案/, 'treatment'], [/资料|上传/, 'files'], [/沟通|留言/, 'messages'],
    [/时间线|记录/, 'timeline'], [/档案|建档/, 'profile'], [/预约|就诊/, 'appointments'],
    [/宣教|知识/, 'education'], [/设置|账户/, 'account']
  ] as [RegExp, string][]).find(([pattern]) => pattern.test(title))?.[1]
  return (
    <section className={'pt-panel ' + className}>
      {title && (
        <div className="pt-panel-heading">
          <h2>{icon}{title}</h2>
          {action}
          {artwork && <span className="doctor-panel-art"><SectionArt scene={artwork} /></span>}
        </div>
      )}
      {children}
    </section>
  )
}
export function Empty({
  title,
  detail,
  to,
  label
}: {
  title: string
  detail: string
  to?: string
  label?: string
}) {
  return (
    <div className="pt-empty">
      <FileText size={30} />
      <h3>{title}</h3>
      <p>{detail}</p>
      {to && (
        <Link className="button button-small" to={to}>
          {label || '开始'}
          <ArrowRight size={16} />
        </Link>
      )}
    </div>
  )
}
export function AttachmentList({ files }: { files: Attachment[] }) {
  return (
    <div className="pt-attachments">
      {files.map((file) => (
        <a
          key={file.id}
          href={fileUrl(file.id)}
          target="_blank"
          rel="noreferrer"
          className="pt-attachment"
        >
          {file.mime.startsWith('image/') ? (
            <img src={fileUrl(file.id)} alt={file.name} />
          ) : (
            <FileText size={32} />
          )}
          <span>{file.name}</span>
        </a>
      ))}
    </div>
  )
}
export function UploadField({
  files,
  onChange,
  imageOnly = false,
  onBusy
}: {
  files: Attachment[]
  onChange: (files: Attachment[]) => void
  imageOnly?: boolean
  onBusy?: (value: boolean) => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function remove(id: string) {
    if (busy) return
    setBusy(true)
    onBusy?.(true)
    setError('')
    try {
      await patientApi('/files/' + id, 'DELETE')
      onChange(files.filter((file) => file.id !== id))
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setBusy(false)
      onBusy?.(false)
    }
  }
  async function select(selected: FileList | null) {
    if (!selected?.length || busy) return
    setError('')
    if (selected.length + files.length > 5) {
      setError('每次最多关联 5 份附件')
      return
    }
    setBusy(true)
    onBusy?.(true)
    const next = [...files]
    try {
      for (const file of Array.from(selected)) {
        next.push(await uploadPatientFile(file, imageOnly))
        onChange([...next])
      }
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setBusy(false)
      onBusy?.(false)
    }
  }
  return (
    <div className="pt-upload-field">
      <div className="pt-upload">
        <UploadSimple size={27} />
        <strong>
          {busy
            ? '正在校验并上传…'
            : imageOnly
              ? '添加清晰的乳腺照片'
              : '上传检查资料或图片'}
        </strong>
        <p>
          {imageOnly
            ? 'JPEG / PNG / WebP，短边至少 320 像素'
            : 'JPEG / PNG / WebP / PDF'}
          ，每份不超过 5 MB
        </p>
        <div className="pt-actions">
          <label className="button button-secondary button-small">
            选择文件
            <input
              aria-label={imageOnly ? '选择乳腺照片' : '选择附件'}
              type="file"
              multiple
              disabled={busy || files.length >= 5}
              accept={
                imageOnly
                  ? 'image/jpeg,image/png,image/webp'
                  : 'image/jpeg,image/png,image/webp,application/pdf'
              }
              onChange={(event) => {
                void select(event.target.files)
                event.target.value = ''
              }}
            />
          </label>
          {imageOnly && (
            <label className="button button-secondary button-small">
              手机拍照
              <input
                aria-label="手机拍照上传"
                type="file"
                accept="image/*"
                capture="environment"
                disabled={busy || files.length >= 5}
                onChange={(event) => {
                  void select(event.target.files)
                  event.target.value = ''
                }}
              />
            </label>
          )}
        </div>
      </div>
      {error && (
        <p className="pt-error" role="alert">
          {error}
        </p>
      )}
      {files.length > 0 && (
        <>
          <AttachmentList files={files} />
          <p className="pt-success">
            <CheckCircle size={16} />
            基础质量校验通过。图片已检查尺寸、曝光与细节，PDF 已检查格式和容量。拍摄部位请人工确认。
          </p>
          <div className="pt-actions">
            {files.map((file) => (
              <button
                type="button"
                className="pt-chip"
                key={file.id}
                disabled={busy}
                onClick={() => void remove(file.id)}
              >
                <X size={13} />
                {file.name}
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  )
}
