import AnimatedCheckbox from '../../AnimatedCheckbox'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowLeft, ArrowRight, Users } from '@phosphor-icons/react'
import type { DemoPatient } from '../../../data/patientsDemo'
import { doctorPatientRecordPath } from '../../../data/doctorNavMeta'
import { formatDateTime } from '../../../services/patientCenterModel'
import type { PatientPage } from '../../../services/patientCenterModel'
import { ManagementStatusBadge, PatientStageTags } from './patientBits'

type Props = {
  page: PatientPage<DemoPatient>
  selectedIds: readonly string[]
  onToggle: (id: string) => void
  onTogglePage: (ids: readonly string[], selected: boolean) => void
  onPage: (page: number) => void
  onClearFilters: () => void
  hasFilter: boolean
}

// 桌面为标准医疗管理表格；≤700px 由 CSS 将同一份标记转为患者卡片，
// 不渲染第二套结构，也不产生横向溢出（任务书 6.6）。
export default function PatientTable({ page, selectedIds, onToggle, onTogglePage, onPage, onClearFilters, hasFilter }: Props) {
  const navigate = useNavigate()
  const patients = page.items
  const pageIds = patients.map(patient => patient.id)
  const allSelected = pageIds.length > 0 && pageIds.every(id => selectedIds.includes(id))

  if (patients.length === 0) {
    return (
      <section className="dw-panel dw-pc__empty" aria-label="患者列表">
        <span className="dw-pc__empty-icon"><Users size={34} weight="duotone" aria-hidden="true" /></span>
        <h2 className="dw-panel-title">没有符合当前条件的患者</h2>
        <p className="dw-caption">请调整搜索词或筛选条件；清空筛选后将恢复全部演示患者。</p>
        {hasFilter && <button type="button" className="button button-secondary" onClick={onClearFilters}>清空筛选 <ArrowRight size={16} aria-hidden="true" /></button>}
      </section>
    )
  }

  return (
    <section className="dw-panel dw-pc__table-panel" aria-label="患者列表">
      <div className="dw-pc__table-scroll">
        <table className="dw-pc__table">
          <thead>
            <tr>
              <th className="dw-pc__col-check" scope="col">
                <AnimatedCheckbox
                  checked={allSelected}
                  aria-label="选择当前页全部患者"
                  onChange={event => onTogglePage(pageIds, event.target.checked)}
                />
              </th>
              <th scope="col">患者信息</th>
              <th scope="col">基本资料</th>
              <th scope="col">业务阶段</th>
              <th scope="col">管理状态</th>
              <th scope="col">负责医生</th>
              <th scope="col">最近活动</th>
              <th className="dw-pc__col-action" scope="col">操作</th>
            </tr>
          </thead>
          <tbody>
            {patients.map(patient => {
              const selected = selectedIds.includes(patient.id)
              return (
                <tr className={selected ? 'is-selected' : undefined} key={patient.id} onClick={() => navigate(doctorPatientRecordPath(patient.id))}>
                  <td className="dw-pc__col-check" data-label="选择" onClick={event => event.stopPropagation()}>
                    <AnimatedCheckbox
                      checked={selected}
                      aria-label={`选择 ${patient.name}`}
                      onChange={() => onToggle(patient.id)}
                    />
                  </td>
                  <td data-label="患者信息">
                    <p className="dw-pc__name">{patient.name}</p>
                    <p className="dw-pc__code">{patient.patientCode}</p>
                  </td>
                  <td data-label="基本资料">{patient.age} 岁 · {patient.gender}</td>
                  <td data-label="业务阶段"><PatientStageTags stages={patient.businessStages} /></td>
                  <td data-label="管理状态"><ManagementStatusBadge status={patient.managementStatus} /></td>
                  <td data-label="负责医生">{patient.responsibleDoctor}</td>
                  <td data-label="最近活动">{formatDateTime(patient.lastActivityAt)}</td>
                  <td className="dw-pc__col-action" data-label="操作" onClick={event => event.stopPropagation()}>
                    <Link className="text-button" to={doctorPatientRecordPath(patient.id)}>查看档案</Link>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <div className="dw-pc__pager">
        <p className="dw-caption">第 {page.page} / {page.pageCount} 页 · 共 {page.total} 位患者 · 默认按最近活动排序</p>
        <div className="dw-pc__pager-actions">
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
