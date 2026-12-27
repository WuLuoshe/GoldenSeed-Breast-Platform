import SectionArt from '../../components/workflow/SectionArt'
import { useRef, useState } from 'react'
import {
  CheckCircle,
  CircleNotch,
  FileArrowUp,
  FileText,
  FolderOpen,
  Scan
} from '@phosphor-icons/react'
import '../../styles/highlight-pages.css'
import { canOpenTab } from '../../layouts/workflowConfig'
import type { PlanRequest } from '../../services/followupModel'
import { submitWorkflowEvent, useWorkflow } from '../../layouts/PatientLayout'
import { breastApi, type BreastProfile } from '../../services/breastApi'

export type Report = Record<
  'er' | 'pr' | 'her2' | 'er_percent_raw' | 'pr_percent_raw' | 'ki67_raw' |
  'report_molecular_subtype' | 'derived_subtype' | 'subtype_reason' | 'subtype_source' |
  'pathology_type' | 'histologic_grade' | 'tnm_t' | 'tnm_n' | 'tnm_m' | 'clinical_stage',
  string | null
> & { evidence: Record<string, string> }

export function reportUpdates(data: Report) {
  const updates: Record<string, string | number> = {}
  for (const key of ['er', 'pr'] as const) {
    const value = data[key]
    if (value === 'positive' || value === 'negative') updates[key + '_status'] = value
  }
  if (data.her2 && ['0', '1+', '2+', '3+'].includes(data.her2)) updates.her2_status = data.her2
  for (const [key, raw] of Object.entries({
    er_percent: data.er_percent_raw, pr_percent: data.pr_percent_raw, ki67_percent: data.ki67_raw
  })) {
    if (!raw || !/^\d+(?:\.\d+)?\s*%$/.test(raw)) continue
    const value = Number(raw.slice(0, -1))
    if (value <= 100) updates[key] = value
  }
  const subtype = data.report_molecular_subtype || data.derived_subtype
  if (subtype && subtype !== 'unknown') updates.molecular_subtype = subtype
  return updates
}

export function mergeReport(profile: BreastProfile, data: Report) {
  const { lesion_nature, management_stage, birads, er_status, er_percent, pr_status,
    pr_percent, her2_status, ki67_percent, molecular_subtype, pcr_response,
    recurrence_risk_score, recurrence_risk_level, clinical_summary } = profile
  return { lesion_nature, management_stage, birads, er_status, er_percent, pr_status,
    pr_percent, her2_status, ki67_percent, molecular_subtype, pcr_response,
    recurrence_risk_score, recurrence_risk_level, clinical_summary, ...reportUpdates(data) }
}

type OcrFields = {
  report: Report
  er: string
  pr: string
  her2: string
  ki67: string
  subtype: string
}

export function OcrError({ error }: { error: string }) {
  return error ? <p role="alert" className="pt-error">{error}</p> : null
}

export function reviewPayload(title: string, note: string, fields: { label: string; value: string | null }[], text: string) {
  const summary = fields.filter(field => field.value)
    .map(field => field.label + '：' + field.value?.slice(0, 60)).join('，')
  const notes = [note.trim().slice(0, 1000), '提取字段：' + summary, '原文预览：' + text.trim()].join('\n')
  return { kind: 'message', title, notes: notes.slice(0, 2000).replace(/[\uD800-\uDBFF]$/, '') }
}

export default function Ocr() {
  const { patientId, session } = useWorkflow()
  return <ReportEditor key={patientId + session.role} />
}

function ReportEditor() {
  const [file, setFile] = useState<File | null>(null)
  const [extracting, setExtracting] = useState(false)
  const [text, setText] = useState('')
  const [fields, setFields] = useState<OcrFields | null>(null)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const { session, patientId, profile, busy, act, updateProfile } = useWorkflow()
  const pendingReview = useRef<Map<string, PlanRequest> | null>(null)
  const canSave = session.role === 'clinician' || session.role === 'admin'
  const updates = fields ? Object.entries(reportUpdates(fields.report)) : []

  async function save() {
    if (!canSave || !fields || !updates.length || busy) return
    if (!window.confirm('本人已核对患者 ' + patientId + ' 的报告原文，确认写入以下字段？\n' +
      updates.map(([name, value]) => name + ' = ' + value).join('\n'))) return
    const saved = await act(async () => {
      const latest = await breastApi<BreastProfile>('/patients/' + patientId + '/breast-profile')
      if (latest.updated_at !== profile.updated_at) throw new Error('档案已变更，请刷新并重新核对')
      await updateProfile(mergeReport(latest, fields.report))
    }, '医生本人已确认，核对字段已写入临床档案')
    if (saved) {
      setFields(null)
      setMessage(session.localDemo || session.access_token.startsWith('demo-fallback-')
        ? '本人已确认，仅保存到本地模拟档案。' : '医生本人已确认，核对字段已写入临床档案。')
    }
  }
  if (!canOpenTab(session.role, 'ocr')) return <OcrError error="无权限解析报告" />

  function pick(next?: File) {
    if (!next || extracting) return
    setMessage('')
    setError('')
    if (!/image\/(png|jpe?g)|application\/pdf/.test(next.type)) {
      setError('请选择 PNG、JPEG 或 PDF 格式的病理报告')
      return
    }
    setFile(next)
    setFields(null)
  }

  async function extract() {
    if (extracting) return
    setMessage('')
    setError('')
    if (!text.trim()) return
    setExtracting(true)
    setFields(null)
    try {
      const data = await breastApi<Report>('/workflow/report-fields', 'POST', { text })
      const labels: Record<string, string> = { positive: '阳性', negative: '阴性', weak: '弱阳性' }
      function receptor(key: 'er' | 'pr') {
        return [labels[data[key] || ''], data[key === 'er' ? 'er_percent_raw' : 'pr_percent_raw']].filter(Boolean).join(' ') || '待核对'
      }
      setFields({
        report: data,
        er: receptor('er'),
        pr: receptor('pr'),
        her2: data.her2 && data.her2 !== 'unknown' ? data.her2 : '待核对',
        ki67: data.ki67_raw || '待核对',
        subtype: data.report_molecular_subtype || '待核对'
      })
      setMessage('已解析粘贴的报告文字，请核对原文。结果未写入档案。')
    } catch (error) {
      setError((error as Error).message)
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
        { label: '报告分子分型', value: fields.subtype },
        { label: '规则推导分型', value: fields.report.derived_subtype },
        { label: '病理类型', value: fields.report.pathology_type },
        { label: '组织学分级', value: fields.report.histologic_grade },
        { label: 'TNM', value: [fields.report.tnm_t, fields.report.tnm_n, fields.report.tnm_m].filter(Boolean).join(' ') },
        { label: '推导临床分期', value: fields.report.clinical_stage }
      ]
    : []

  return (
    <>
      <div className="ocr-workspace">
        <section className="ocr-panel ocr-upload-panel">
          <div className="ocr-panel-heading">
            <div>
              <span className="pt-eyebrow">REPORT TEXT EXTRACTION</span>
              <h2>报告文字提取</h2>
            </div>
            <span className="ocr-heading-art"><SectionArt scene="upload" /></span>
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
            <strong>点击或拖拽选择 PNG / JPEG / PDF</strong>
            <p>本地文件演示（不会上传图片识别，请在下方粘贴报告文字解析）</p>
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

          <p>当前平台默认解析粘贴报告文字；图片 OCR 见独立模块 breast-report-ocr。字段名后请加冒号。</p>
          <label className="ocr-text-label">病理报告文字
            <textarea placeholder="请粘贴报告原文，例如 ER：阳性 90%，PR：阳性 70%…" rows={7} maxLength={20000} disabled={extracting} value={text}
              onChange={event => {
                setError('')
                setText(event.target.value)
                setFields(null)
                setMessage('')
              }} />
          </label>
          <div className="ocr-editor-actions"><button type="button" className="button button-secondary" disabled={extracting}
            onClick={() => {
              setText('ER：阳性 90%，PR：阳性 70%，HER2：1+，Ki-67：10%，分子分型：Luminal A')
              setFields(null)
              setError('')
              setMessage('已填入示例文本，未读取所选文件。')
            }}>填入示例文本</button>
          <button
            className="button ocr-extract-button"
            disabled={!text.trim() || extracting}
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
                提取文字字段
              </>
            )}
          </button>
          </div>
          <OcrError error={error} />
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
                      <strong>{item.value && item.value !== 'unknown' ? item.value : '待核对'}</strong>
                    </div>
                    <span className="ocr-field-tag">{text.trim() ? '文字解析' : '固定示例'}</span>
                  </div>
                ))}
              </div>
              <p>推导依据（{fields.report.subtype_source}）{fields.report.subtype_reason}</p>
              {Object.entries(fields.report.evidence).map(([key, quote]) =>
                <p key={key}>原文 · <q>{quote}</q></p>)}
              <div className="ocr-result-note">
                <CheckCircle size={17} weight="fill" />
                <span>预览未写入档案。分型优先采用报告原文，缺失时采用明确的推导结果。弱阳性、未知状态、区间及带限定符的百分比须另行复核。</span>
              </div>
              {canSave ? <>
                <p>拟更新字段 · {updates.map(([key, value]) => key + ' = ' + value).join('，') || '无可直接写入的字段'}</p>
                <button className="button" disabled={busy || !updates.length} onClick={save}>核对并写入临床档案</button>
              </> : <p>当前身份仅可查看，临床档案须由医生复核。</p>}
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

      {session.role === 'screener' && fields && <section className="pt-panel"><h2>提交复核</h2><p>请核对原文与提取结果，通过共享档案留言提交医生。此操作不会写入诊断字段，医生复核结果请在处理记录中查看。</p>
        <form className="pt-form" onSubmit={async event => {
          event.preventDefault()
          if (busy) return
          const form = event.currentTarget
          const values = new FormData(form)
          const payload = reviewPayload(String(values.get('title')), String(values.get('notes')), resultFields, text)
          const saved = await act(() => submitWorkflowEvent(pendingReview, patientId, payload, body =>
            breastApi('/workflow/patients/' + patientId + '/events', 'POST', body)
          ), '影像报告已提交医生复核')
          if (saved) form.reset()
        }}>
          <label>记录名称<input name="title" required maxLength={120} defaultValue="影像报告待医生复核" /></label>
          <label>补充说明<textarea name="notes" required maxLength={1000}
            placeholder="请填写报告名称、核对结果和需医生确认的内容" /></label>
          <button className="button" disabled={busy}>{busy ? '正在保存…' : '提交复核'}</button>
        </form>
      </section>}
    </>
  )
}
