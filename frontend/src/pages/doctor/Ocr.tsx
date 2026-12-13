import { useState } from 'react'
import {
  CheckCircle,
  CircleNotch,
  FileArrowUp,
  FileText,
  FolderOpen,
  Scan
} from '@phosphor-icons/react'
import '../../styles/highlight-pages.css'
import { breastApi } from '../../services/breastApi'

type OcrFields = {
  er: string
  pr: string
  her2: string
  ki67: string
  subtype: string
}

const mockFields: OcrFields = {
  er: '阳性 90%',
  pr: '阳性 70%',
  her2: '1+',
  ki67: '25%',
  subtype: 'Luminal A（Mock）'
}

export default function Ocr() {
  const [file, setFile] = useState<File | null>(null)
  const [extracting, setExtracting] = useState(false)
  const [text, setText] = useState('')
  const [fields, setFields] = useState<OcrFields | null>(null)
  const [message, setMessage] = useState('')
  function pick(next?: File) {
    if (!next) return
    if (!/image\/(png|jpe?g)|application\/pdf/.test(next.type)) {
      setMessage('请上传 PNG、JPEG 或 PDF 格式的病理报告')
      return
    }
    if (extracting) return
    setFile(next)
    setFields(null)
    setExtracting(false)
    setMessage('')
    setText('')
  }

  async function extract() {
    if (extracting) return
    setMessage('')
    if (!text.trim()) {
      setFields(mockFields)
      setMessage('固定示例数据，未识别所选文件，未写入档案。')
      return
    }
    setExtracting(true)
    setFields(null)
    try {
      const data = await breastApi<Record<string, string | null>>('/workflow/report-fields', 'POST', { text })
      const labels: Record<string, string> = { positive: '阳性', negative: '阴性', weak: '弱阳性' }
      function receptor(key: string) {
        return [labels[data[key] || ''], data[key + '_percent_raw']].filter(Boolean).join(' ') || '待核对'
      }
      setFields({
        er: receptor('er'),
        pr: receptor('pr'),
        her2: data.her2 && data.her2 !== 'unknown' ? data.her2 : '待核对',
        ki67: data.ki67_raw || '待核对',
        subtype: data.report_molecular_subtype || '待核对'
      })
      setMessage('已解析粘贴的报告文字，请核对原文。结果未写入档案。')
    } catch (error) {
      setMessage((error as Error).message)
    } finally {
      setExtracting(false)
    }
  }

  const resultFields = fields
    ? [
        { label: 'ER 受体', value: fields.er },
        { label: 'PR 受体', value: fields.pr },
        { label: 'HER2', value: fields.her2 },
        { label: 'Ki-67 增殖指数', value: fields.ki67 },
        { label: '分子分型', value: fields.subtype }
      ]
    : []

  return (
    <>
      <div className="ocr-workspace">
        <section className="ocr-panel ocr-upload-panel">
          <div className="ocr-panel-heading">
            <div>
              <span className="pt-eyebrow">PATHOLOGY REPORT OCR</span>
              <h2>上传病理报告</h2>
            </div>
            <span className="ocr-heading-icon" aria-hidden="true">
              <Scan size={23} />
            </span>
          </div>

          <label
            className="ocr-dropzone"
            onDragOver={(event) => event.preventDefault()}
            onDrop={(event) => {
              event.preventDefault()
              pick(event.dataTransfer.files[0])
            }}
          >
            <input
              aria-label="选择病理报告文件"
              type="file"
              accept="image/png,image/jpeg,application/pdf,.pdf"
              onChange={(event) => pick(event.target.files?.[0])}
            />
            <span className="ocr-upload-icon" aria-hidden="true">
              <FileArrowUp size={34} weight="duotone" />
            </span>
            <strong>点击或拖拽上传病理报告图片</strong>
            <p>PNG / JPEG / PDF 仅用于演示选取。请粘贴报告文字提取字段。</p>
            <span className="ocr-browse-label">选择本地文件</span>
          </label>

          <div className={`ocr-document-preview ${file ? 'has-file' : ''}`}>
            {file ? (
              <>
                <div className="ocr-paper-preview" aria-label="已选择报告预览">
                  <FileText size={34} weight="duotone" />
                  <strong>PATHOLOGY REPORT</strong>
                  <span />
                  <span />
                  <span />
                  <small>MOCK DOCUMENT</small>
                </div>
                <div className="ocr-file-meta">
                  <span>已选择报告</span>
                  <strong>{file.name}</strong>
                  <small>{Math.max(1, Math.round(file.size / 1024))} KB</small>
                </div>
              </>
            ) : (
              <div className="ocr-preview-empty">
                <FolderOpen size={30} weight="duotone" />
                <div>
                  <strong>报告预览区</strong>
                  <p>选择文件后，这里会显示报告预览与文件信息。</p>
                </div>
              </div>
            )}
          </div>

          <label>病理报告文字
            <textarea rows={5} maxLength={20000} disabled={extracting} value={text}
              onChange={event => {
                setText(event.target.value)
                setFields(null)
                setMessage('')
              }} />
          </label>
          <button
            className="button ocr-extract-button"
            disabled={(!file && !text.trim()) || extracting}
            onClick={extract}
          >
            {extracting ? (
              <>
                <CircleNotch className="spin" size={19} />
                正在提取…
              </>
            ) : (
              <>
                <Scan size={19} />
                {text.trim() ? '提取文字字段' : '查看固定示例'}
              </>
            )}
          </button>
          {message && (
            <p role="status" className="pt-success pt-feedback">
              {message}
            </p>
          )}
        </section>

        <section className="ocr-panel ocr-results-panel" aria-busy={extracting}>
          <div className="ocr-panel-heading">
            <div>
              <span className="pt-eyebrow">EXTRACTED FIELDS</span>
              <h2>结构化提取结果</h2>
            </div>
            <span className="ocr-ai-badge">字段预览</span>
          </div>

          {fields ? (
            <>
              <div className="ocr-field-list" aria-live="polite">
                {resultFields.map((item) => (
                  <div className="ocr-field-card" key={item.label}>
                    <div>
                      <span>{item.label}</span>
                      <strong>{item.value}</strong>
                    </div>
                    <span className="ocr-field-tag">{text.trim() ? '文字解析' : '固定示例'}</span>
                  </div>
                ))}
              </div>
              <div className="ocr-result-note">
                <CheckCircle size={17} weight="fill" />
                <span>预览结果未写入档案，请医生核对后在临床档案中录入。</span>
              </div>
            </>
          ) : (
            <div className="ocr-results-empty" aria-live="polite">
              <Scan size={42} weight="duotone" />
              <h3>等待报告提取</h3>
              <p>
                粘贴报告文字并点击“提取文字字段”后，这里会展示 ER、PR、HER2、Ki-67 和分子分型。
              </p>
            </div>
          )}
        </section>
      </div>

    </>
  )
}
