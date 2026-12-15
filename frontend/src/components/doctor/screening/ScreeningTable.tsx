import { Link, useNavigate } from 'react-router-dom'
import { ArrowLeft, ArrowRight, Scan } from '@phosphor-icons/react'
import type { DemoPatient } from '../../../data/patientsDemo'
import { doctorScreeningRecordPath } from '../../../data/doctorNavMeta'
import { formatDate } from '../../../services/patientCenterModel'
import type { PatientPage } from '../../../services/patientCenterModel'
import type { ScreeningRecord } from '../../../data/screeningDemo'
import { AiStateBadge, RecordStatusBadge, ReviewStatusBadge } from './screeningBits'

type Props = {
  page: PatientPage<ScreeningRecord>
  patients: readonly DemoPatient[]
  onPage: (page: number) => void
  onClearFilters: () => void
  hasFilter: boolean
}

// 桌面为标准医疗业务表格；≤700px 由 CSS 将同一份标记转为纵向记录卡片，
// 不渲染第二套结构。记录编号与患者编号强制单行（tabular-nums + nowrap）。
export default function ScreeningTable({ page, patients, onPage, onClearFilters, hasFilter }: Props) {
  const navigate = useNavigate()
  const nameOf = (id: string) => patients.find(patient => patient.id === id)

  if (page.items.length === 0) {
    return (
      <section className="dw-panel dw-sc__empty" aria-label="筛查记录列表">
        <span className="dw-sc__empty-icon"><Scan size={34} weight="duotone" aria-hidden="true" /></span>
        <h2 className="dw-panel-title">没有符合当前条件的筛查记录</h2>
        <p className="dw-caption">请调整搜索词或筛选条件；清空筛选后将恢复全部演示记录。</p>
        {hasFilter && (
          <button type="button" className="button button-secondary" onClick={onClearFilters}>
            清空筛选 <ArrowRight size={16} aria-hidden="true" />
          </button>
        )}
      </section>
    )
  }

  return (
    <section className="dw-panel dw-sc__table-panel" aria-label="筛查记录列表">
      <div className="dw-sc__table-scroll">
        <table className="dw-sc__table">
          <thead>
            <tr>
              <th scope="col">记录编号</th>
              <th scope="col">患者</th>
              <th scope="col">采集时间</th>
              <th scope="col">影像</th>
              <th scope="col">筛查状态</th>
              <th scope="col">AI 分析状态</th>
              <th scope="col">医生审核状态</th>
              <th className="dw-sc__col-action" scope="col">操作</th>
            </tr>
          </thead>
          <tbody>
            {page.items.map(record => {
              const patient = nameOf(record.patientId)
              return (
                <tr key={record.id} onClick={() => navigate(doctorScreeningRecordPath(record.id))}>
                  <td data-label="记录编号"><span className="dw-sc__code">{record.id}</span></td>
                  <td data-label="患者">
                    <p className="dw-sc__name">{patient?.name ?? '未知演示患者'}</p>
                    <p className="dw-sc__code">{patient?.patientCode ?? record.patientId}</p>
                  </td>
                  <td data-label="采集时间"><span className="dw-sc__code">{formatDate(record.capturedAt)}</span></td>
                  <td className="dw-sc__col-images" data-label="影像">{record.images.length} 张</td>
                  <td data-label="筛查状态"><RecordStatusBadge status={record.status} /></td>
                  <td data-label="AI 分析状态"><AiStateBadge /></td>
                  <td data-label="医生审核状态"><ReviewStatusBadge status={record.review.status} /></td>
                  <td className="dw-sc__col-action" data-label="操作" onClick={event => event.stopPropagation()}>
                    <Link className="text-button" to={doctorScreeningRecordPath(record.id)}>查看详情</Link>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <div className="dw-sc__pager">
        <p className="dw-caption">第 {page.page} / {page.pageCount} 页 · 共 {page.total} 条记录 · 默认按采集时间倒序</p>
        <div className="dw-sc__pager-actions">
          <button type="button" className="button button-secondary" disabled={page.page <= 1} onClick={() => onPage(page.page - 1)}>
            <ArrowLeft size={15} aria-hidden="true" />
            上一页
          </button>
          <button type="button" className="button button-secondary" disabled={page.page >= page.pageCount} onClick={() => onPage(page.page + 1)}>
            下一页
            <ArrowRight size={15} aria-hidden="true" />
          </button>
        </div>
      </div>
    </section>
  )
}
