import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus } from '@phosphor-icons/react'
import ScreeningAside from '../../components/doctor/screening/ScreeningAside'
import ScreeningFilters from '../../components/doctor/screening/ScreeningFilters'
import ScreeningStats from '../../components/doctor/screening/ScreeningStats'
import ScreeningTable from '../../components/doctor/screening/ScreeningTable'
import { DOCTOR_SCREENING_NEW_PATH } from '../../data/doctorNavMeta'
import { screeningDemoNotice } from '../../data/screeningDemo'
import { paginatePatients } from '../../services/patientCenterModel'
import {
  computeScreeningStats,
  emptyScreeningFilter,
  filterScreeningRecords,
  isScreeningFilterActive
} from '../../services/screeningModel'
import type { ScreeningFilter } from '../../services/screeningModel'
import { useScreeningStore } from '../../services/screeningStore'
import { usePatientStore } from '../../services/patientStore'
import '../../styles/screening.css'

// 检查与诊断评估工作台（第四批 P3）：统计、搜索、三组状态筛选、表格与待审核辅助区。
// 页面只持有交互状态；数据与纯逻辑分别在 data/screeningDemo 与 services/screeningModel。
export default function ScreeningCenterPage() {
  const { records } = useScreeningStore()
  const { patients } = usePatientStore()
  const [filter, setFilter] = useState<ScreeningFilter>(emptyScreeningFilter)
  const [page, setPage] = useState(1)

  const filtered = useMemo(() => filterScreeningRecords(records, patients, filter), [records, patients, filter])
  const stats = useMemo(() => computeScreeningStats(records), [records])
  const paged = useMemo(() => paginatePatients(filtered, page), [filtered, page])

  // 筛选变化后页码归一，避免停留在越界页。
  useEffect(() => {
    setPage(1)
  }, [filter])

  function clearAllFilters() {
    setFilter(emptyScreeningFilter)
    setPage(1)
  }

  return (
    <div className="dw-sc">
      <header className="dw-sc__head">
        <div>
          <h1 className="dw-page-title">检查与诊断评估</h1>
          <p className="dw-caption">{screeningDemoNotice}</p>
        </div>
        <Link className="button" to={DOCTOR_SCREENING_NEW_PATH}>
          <Plus size={17} aria-hidden="true" />
          新建筛查记录
        </Link>
      </header>

      <ScreeningStats stats={stats} />

      <div className="dw-sc__body">
        <div className="dw-sc__main">
          <ScreeningFilters
            filter={filter}
            resultCount={filtered.length}
            totalCount={records.length}
            onChange={setFilter}
            onClearAll={clearAllFilters}
          />
          <ScreeningTable
            page={paged}
            patients={patients}
            onPage={setPage}
            onClearFilters={clearAllFilters}
            hasFilter={isScreeningFilterActive(filter)}
          />
        </div>
        <aside className="dw-sc__aside-col">
          <ScreeningAside records={records} patients={patients} />
        </aside>
      </div>
    </div>
  )
}
