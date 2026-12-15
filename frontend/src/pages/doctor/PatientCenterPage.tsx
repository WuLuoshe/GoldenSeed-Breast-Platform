import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus } from '@phosphor-icons/react'
import PatientBulkBar from '../../components/doctor/patients/PatientBulkBar'
import PatientFilters from '../../components/doctor/patients/PatientFilters'
import PatientRecentVisits from '../../components/doctor/patients/PatientRecentVisits'
import PatientStats from '../../components/doctor/patients/PatientStats'
import PatientTable from '../../components/doctor/patients/PatientTable'
import { DOCTOR_PATIENTS_NEW_PATH } from '../../data/doctorNavMeta'
import { demoDoctors, managementStatusLabels, patientDemoNotice } from '../../data/patientsDemo'
import type { ManagementStatusId } from '../../data/patientsDemo'
import {
  computePatientStats,
  emptyPatientFilter,
  filterPatients,
  isFilterActive,
  paginatePatients,
  pruneSelection
} from '../../services/patientCenterModel'
import type { PatientFilter } from '../../services/patientCenterModel'
import { patientStore, usePatientStore } from '../../services/patientStore'
import '../../styles/patient-center.css'

// 患者中心（第三批 P1/P2）：统计、搜索、快捷与高级筛选、表格、批量管理、最近访问。
// 页面只持有交互状态；数据与纯逻辑分别在 data/patientsDemo 与 services/patientCenterModel。
export default function PatientCenterPage() {
  const { patients, visits } = usePatientStore()
  const [filter, setFilter] = useState<PatientFilter>(emptyPatientFilter)
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState<readonly string[]>([])
  const [resetToken, setResetToken] = useState(0)
  const [announcement, setAnnouncement] = useState('')

  const filtered = useMemo(() => filterPatients(patients, filter), [patients, filter])
  const stats = useMemo(() => computePatientStats(patients), [patients])
  const paged = useMemo(() => paginatePatients(filtered, page), [filtered, page])

  // 筛选变化后清理不再出现在结果中的选择（任务书 8.1）。
  useEffect(() => {
    setSelected(prev => {
      const next = pruneSelection(prev, filtered)
      return next.length === prev.length ? prev : next
    })
  }, [filtered])

  function changeFilter(next: PatientFilter) {
    setFilter(next)
    setPage(1)
  }

  function clearAllFilters() {
    setFilter(emptyPatientFilter)
    setPage(1)
    setResetToken(token => token + 1)
  }

  function toggleSelected(id: string) {
    setSelected(prev => (prev.includes(id) ? prev.filter(item => item !== id) : [...prev, id]))
  }

  function togglePage(ids: readonly string[], nextSelected: boolean) {
    setSelected(prev => {
      const kept = prev.filter(id => !ids.includes(id))
      return nextSelected ? [...kept, ...ids] : kept
    })
  }

  function bulkAssign(doctor: string) {
    patientStore.assignDoctor(selected, doctor)
    setAnnouncement(`已将 ${selected.length} 位患者的负责医生调整为 ${doctor}（演示）。`)
  }

  function bulkStatus(status: ManagementStatusId) {
    patientStore.setManagementStatus(selected, status)
    setAnnouncement(`已将 ${selected.length} 位患者的管理状态调整为${managementStatusLabels[status]}（演示）。`)
  }

  return (
    <div className="dw-pc">
      <header className="dw-pc__head">
        <div>
          <h1 className="dw-page-title">患者中心</h1>
          <p className="dw-caption">{patientDemoNotice}</p>
        </div>
        <Link className="button" to={DOCTOR_PATIENTS_NEW_PATH}>
          <Plus size={17} aria-hidden="true" />
          新增患者
        </Link>
      </header>

      <PatientStats stats={stats} />

      <div className="dw-pc__body">
        <div className="dw-pc__main">
          <PatientFilters
            filter={filter}
            doctors={demoDoctors}
            resultCount={filtered.length}
            totalCount={patients.length}
            onChange={changeFilter}
            onClearAll={clearAllFilters}
            resetToken={resetToken}
          />
          <PatientBulkBar
            selectedCount={selected.length}
            doctors={demoDoctors}
            onAssign={bulkAssign}
            onSetStatus={bulkStatus}
            onClear={() => setSelected([])}
          />
          <PatientTable
            page={paged}
            selectedIds={selected}
            onToggle={toggleSelected}
            onTogglePage={togglePage}
            onPage={setPage}
            onClearFilters={clearAllFilters}
            hasFilter={isFilterActive(filter)}
          />
        </div>
        <aside className="dw-pc__aside">
          <PatientRecentVisits visits={visits} patients={patients} />
        </aside>
      </div>

      <p className="dw-sr-only" role="status" aria-live="polite">{announcement}</p>
    </div>
  )
}
