import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Scan, ArrowRight, ShieldCheck, Printer } from '@phosphor-icons/react'
import AnimatedCheckbox from '../../components/AnimatedCheckbox'
import {
  Panel,
  UploadField,
  AttachmentList,
  Empty
} from '../../components/patient/PatientUi'
import { patientApi, reportStatus, dateTime } from '../../services/patientApi'
import type { Attachment, Report } from '../../services/patientApi'
import { usePatient } from '../../services/PatientContext'

export function PatientScreening() {
  const { busy, act } = usePatient()
  const navigate = useNavigate()
  const [files, setFiles] = useState<Attachment[]>([])
  const [uploading, setUploading] = useState(false)
  const [consent, setConsent] = useState(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = Object.fromEntries(new FormData(event.currentTarget))
    const report = await act(
      () =>
        patientApi<Report>('/reports', 'POST', {
          files: files.map((file) => file.id),
          symptoms: values,
          consent
        }),
      '照片和问卷已保存，请继续模拟分析'
    )
    if (report) navigate('/patient/reports/' + report.id)
  }
  return (
    <div className="pt-stack">
      <div className="pt-page-heading">
        <span className="pt-eyebrow">AI-ASSISTED SCREENING</span>
        <h1>记录变化，及早关注</h1>
        <p>一张清晰照片，加上一份症状记录，为专业检查提供更多线索。</p>
      </div>
      <div className="pt-screening-steps">
        <span className="current">上传照片</span>
        <ArrowRight size={16} />
        <span>症状自查</span>
        <ArrowRight size={16} />
        <span>模拟分析</span>
        <ArrowRight size={16} />
        <span>报告与审核</span>
      </div>
      <div className="pt-columns">
        <Panel title="新建乳腺辅助筛查">
          <form className="pt-form" onSubmit={submit}>
            <UploadField
              files={files}
              onChange={setFiles}
              imageOnly
              onBusy={setUploading}
            />
            <fieldset disabled={busy}>
              <legend>症状自查</legend>
              <div className="pt-form-grid">
                <label>
                  异常持续时间
                  <select name="duration" required>
                    <option value="">请选择</option>
                    <option>未发现明显异常</option>
                    <option>不足 1 周</option>
                    <option>1–3 周</option>
                    <option>超过 3 周</option>
                  </select>
                </label>
                <label>
                  当前疼痛情况
                  <select name="pain" required>
                    <option value="">请选择</option>
                    <option>无疼痛</option>
                    <option>轻微不适</option>
                    <option>影响进食或休息</option>
                  </select>
                </label>
              </div>
              <label>
                异常表现与部位
                <textarea
                  name="description"
                  maxLength={2000}
                  placeholder="例如肿块、皮肤变化、乳头异常，以及变化情况"
                />
              </label>
            </fieldset>
            <label className="pt-check">
              <AnimatedCheckbox
                checked={consent}
                onChange={(event) => setConsent(event.target.checked)}
                required
              />
              <span>
                我了解当前为模拟 AI 分析，并同意保存照片与问卷用于本次个人记录。
              </span>
            </label>
            <button
              className="button"
              disabled={busy || uploading || !files.length || !consent}
            >
              <Scan size={19} />
              保存并进入分析
            </button>
          </form>
        </Panel>
        <div className="pt-stack">
          <Panel title="拍摄建议">
            <ul className="pt-tips">
              <li>在光线均匀的环境中拍摄，保持画面清晰。</li>
              <li>对准需要记录的部位，避免遮挡和明显反光。</li>
              <li>保留原始照片，方便后续就诊时向医生说明。</li>
            </ul>
          </Panel>
          <Panel className="pt-info-panel">
            <ShieldCheck size={28} />
            <h2>辅助筛查的边界</h2>
            <p>
              当前未接入医学模型。模拟分析不识别疾病、不生成风险分数或病灶标注。
            </p>
            <p>如有持续异常，请安排专业检查。</p>
            <Link to="/patient/appointments" className="text-link">
              了解就诊入口
              <ArrowRight size={16} />
            </Link>
          </Panel>
          <Link to="/patient/reports" className="pt-link-card">
            查看历史筛查记录
            <ArrowRight size={18} />
          </Link>
        </div>
      </div>
    </div>
  )
}

export function PatientReports() {
  const { data } = usePatient()
  const [status, setStatus] = useState('all')
  const [query, setQuery] = useState('')
  const [date, setDate] = useState('')
  const reports =
    data?.reports.filter(
      (report) =>
        (status === 'all' || report.status === status) &&
        (report.id.includes(query.trim()) ||
          dateTime(report.created).includes(query.trim())) &&
        (!date || new Date(report.created).toLocaleDateString('sv-SE') === date)
    ) || []
  return (
    <div className="pt-stack">
      <div className="pt-page-heading pt-between">
        <div>
          <h1>筛查报告中心</h1>
          <p>每次筛查独立留存，AI 分析和医生审核分别记录。</p>
        </div>
        <Link className="button" to="/patient/screening">
          新建筛查
          <ArrowRight size={17} />
        </Link>
      </div>
      <Panel>
        <div className="pt-filters">
          <label>
            报告状态
            <select
              value={status}
              onChange={(event) => setStatus(event.target.value)}
            >
              <option value="all">全部报告</option>
              {Object.entries(reportStatus).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            筛查日期
            <input
              type="date"
              value={date}
              onChange={(event) => setDate(event.target.value)}
            />
          </label>
          <label>
            查找记录
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="编号或时间"
            />
          </label>
        </div>
        {reports.length ? (
          <div className="pt-report-list">
            {reports.map((report) => (
              <Link key={report.id} to={'/patient/reports/' + report.id}>
                <span className="pt-icon-tile">
                  <Scan size={24} />
                </span>
                <div>
                  <h3>乳腺辅助筛查</h3>
                  <p>{dateTime(report.created)}</p>
                  <small>编号 {report.id.slice(0, 8)}</small>
                </div>
                <span className="pt-tag">{reportStatus[report.status]}</span>
                <ArrowRight size={18} />
              </Link>
            ))}
          </div>
        ) : (
          <Empty
            title="暂无符合条件的报告"
            detail="上传照片后，报告会保存在这里。可调整筛选条件查看历史记录。"
            to="/patient/screening"
            label="开始筛查"
          />
        )}
      </Panel>
    </div>
  )
}

export function PatientReportDetail() {
  const { reportId } = useParams()
  const { data, account, busy, act } = usePatient()
  const report = data?.reports.find((item) => item.id === reportId)
  if (!report)
    return (
      <Empty
        title="报告不存在或无权访问"
        detail="请从您自己的报告列表中选择一份记录。"
        to="/patient/reports"
        label="返回报告中心"
      />
    )
  return (
    <div className="pt-stack pt-print-report">
      <div className="pt-page-heading pt-between">
        <div>
          <Link className="text-link" to="/patient/reports">
            返回报告中心
          </Link>
          <h1>乳腺辅助筛查报告</h1>
          <p>
            {dateTime(report.created)} · 编号 {report.id}
          </p>
        </div>
        <button
          className="button button-secondary pt-no-print"
          onClick={() => window.print()}
        >
          <Printer size={19} />
          打印 / 保存 PDF
        </button>
      </div>
      <div className="pt-report-meta">
        <span className="pt-tag">{reportStatus[report.status]}</span>
        <span>患者 {data?.profile?.name}</span>
        <span>模拟分析 · 非医学诊断</span>
      </div>
      <Panel title="乳腺照片与症状记录">
        <AttachmentList files={report.files} />
        <dl className="pt-details">
          <div>
            <dt>持续时间</dt>
            <dd>{report.symptoms.duration}</dd>
          </div>
          <div>
            <dt>疼痛情况</dt>
            <dd>{report.symptoms.pain}</dd>
          </div>
          <div>
            <dt>患者自述</dt>
            <dd>{report.symptoms.description || '未补充'}</dd>
          </div>
        </dl>
      </Panel>
      <div className="pt-columns">
        <Panel title="AI 辅助分析 · 模拟服务">
          {report.ai ? (
            <>
              <span className="pt-tag">风险 {report.ai.risk}</span>
              <p>{report.ai.summary}</p>
              <h3>下一步</h3>
              <p>{report.ai.advice}</p>
              <p className="pt-caption">模型未接入，无可疑区域标注。</p>
            </>
          ) : (
            <>
              <p>
                照片和问卷已保存。点击后将运行独立模拟服务，不执行医学识别。
              </p>
              <button
                className="button"
                disabled={busy}
                onClick={() =>
                  void act(
                    () => patientApi(`/reports/${report.id}/analyze`, 'POST'),
                    '模拟分析完成'
                  )
                }
              >
                <Scan size={18} />
                {busy ? '分析处理中…' : '运行模拟分析'}
              </button>
            </>
          )}
        </Panel>
        <Panel title="医生审核意见">
          {report.review ? (
            <>
              <span className="pt-tag">模拟审核回执</span>
              <h3>{report.review.doctor}</h3>
              <p>{report.review.opinion}</p>
              <small>{dateTime(report.review.at)}</small>
            </>
          ) : (
            <>
              <p>
                {report.status === 'review_pending'
                  ? '申请已保存。医生审核服务尚未接入，暂无真实审核意见。'
                  : 'AI 分析完成后，可以记录医生审核申请。'}
              </p>
              <button
                className="button button-secondary"
                disabled={busy || report.status !== 'ai_done'}
                onClick={() =>
                  void act(
                    () => patientApi(`/reports/${report.id}/review`, 'POST'),
                    '审核申请已记录'
                  )
                }
              >
                {report.status === 'review_pending'
                  ? '已申请审核'
                  : '申请医生审核'}
              </button>
              {account?.demo && report.status === 'review_pending' && (
                <button
                  className="pt-text-button"
                  disabled={busy}
                  onClick={() =>
                    void act(
                      () =>
                        patientApi(`/reports/${report.id}/demo-review`, 'POST'),
                      '已生成演示审核回执'
                    )
                  }
                >
                  生成模拟审核回执（仅演示）
                </button>
              )}
            </>
          )}
        </Panel>
      </div>
      <div className="pt-actions pt-no-print">
        <Link className="button" to="/patient/appointments">
          预约就诊
          <ArrowRight size={17} />
        </Link>
        <Link className="button button-secondary" to="/patient/messages">
          向医生留言
        </Link>
      </div>
    </div>
  )
}
