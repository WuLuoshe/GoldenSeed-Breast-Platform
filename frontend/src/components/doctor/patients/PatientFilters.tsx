import { useEffect, useState } from 'react'
import { MagnifyingGlass, SlidersHorizontal, X } from '@phosphor-icons/react'
import { careStageFullLabels } from '../../../data/doctorHomeDemo'
import type { CareStageId } from '../../../data/doctorHomeDemo'
import { managementStatusLabels } from '../../../data/patientsDemo'
import type { ManagementStatusId } from '../../../data/patientsDemo'
import { emptyPatientFilter, filterSummaryParts, isFilterActive } from '../../../services/patientCenterModel'
import type { PatientFilter } from '../../../services/patientCenterModel'

type Props = {
  filter: PatientFilter
  doctors: readonly string[]
  resultCount: number
  totalCount: number
  onChange: (next: PatientFilter) => void
  onClearAll: () => void
  /** 父级清空筛选时递增，用于同步重置高级筛选草稿。 */
  resetToken: number
}

type AdvancedDraft = {
  ageMin: string
  ageMax: string
  doctor: string
  createdAtFrom: string
  createdAtTo: string
  activityFrom: string
  activityTo: string
}

const emptyDraft: AdvancedDraft = { ageMin: '', ageMax: '', doctor: '', createdAtFrom: '', createdAtTo: '', activityFrom: '', activityTo: '' }

function draftFromFilter(filter: PatientFilter): AdvancedDraft {
  return {
    ageMin: filter.ageMin === null ? '' : String(filter.ageMin),
    ageMax: filter.ageMax === null ? '' : String(filter.ageMax),
    doctor: filter.doctor ?? '',
    createdAtFrom: filter.createdAtFrom ?? '',
    createdAtTo: filter.createdAtTo ?? '',
    activityFrom: filter.activityFrom ?? '',
    activityTo: filter.activityTo ?? ''
  }
}

function parseAge(value: string): number | null {
  const trimmed = value.trim()
  if (!/^\d{1,3}$/.test(trimmed)) return null
  return Number(trimmed)
}

const stageOrder: readonly CareStageId[] = ['pre', 'on', 'post']
const statusOrder: readonly ManagementStatusId[] = ['active', 'contact-pending', 'archived']

// 搜索 + 快捷筛选即时生效；高级筛选为草稿态，需「应用筛选」提交，
// 避免展开面板时误触即改变结果（任务书 6.5）。
export default function PatientFilters({ filter, doctors, resultCount, totalCount, onChange, onClearAll, resetToken }: Props) {
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState<AdvancedDraft>(() => draftFromFilter(filter))

  useEffect(() => {
    setDraft(draftFromFilter(emptyPatientFilter))
  }, [resetToken])

  const parts = filterSummaryParts(filter)

  function toggleStage(stage: CareStageId) {
    const stages = filter.stages.includes(stage) ? filter.stages.filter(item => item !== stage) : [...filter.stages, stage]
    onChange({ ...filter, stages })
  }

  function applyAdvanced() {
    onChange({
      ...filter,
      ageMin: parseAge(draft.ageMin),
      ageMax: parseAge(draft.ageMax),
      doctor: draft.doctor === '' ? null : draft.doctor,
      createdAtFrom: draft.createdAtFrom === '' ? null : draft.createdAtFrom,
      createdAtTo: draft.createdAtTo === '' ? null : draft.createdAtTo,
      activityFrom: draft.activityFrom === '' ? null : draft.activityFrom,
      activityTo: draft.activityTo === '' ? null : draft.activityTo
    })
  }

  function resetAdvanced() {
    setDraft(emptyDraft)
    onChange({ ...filter, ageMin: null, ageMax: null, doctor: null, createdAtFrom: null, createdAtTo: null, activityFrom: null, activityTo: null })
  }

  function clearAll() {
    setDraft(emptyDraft)
    onClearAll()
  }

  return (
    <section className="dw-panel dw-pc__filters" aria-label="患者搜索与筛选">
      <div className="dw-pc__filter-row">
        <div className="dw-pc__search">
          <MagnifyingGlass size={17} aria-hidden="true" />
          <input
            type="search"
            value={filter.query}
            placeholder="搜索患者姓名或编号"
            aria-label="搜索患者姓名或编号"
            onChange={event => onChange({ ...filter, query: event.target.value })}
          />
          {filter.query !== '' && (
            <button type="button" className="icon-button dw-pc__clear-search" aria-label="清空搜索" onClick={() => onChange({ ...filter, query: '' })}>
              <X size={15} aria-hidden="true" />
            </button>
          )}
        </div>
        <button type="button" className="button button-secondary dw-pc__advanced-toggle" aria-expanded={open} aria-controls="dw-pc-advanced" onClick={() => setOpen(value => !value)}>
          <SlidersHorizontal size={16} aria-hidden="true" />
          高级筛选
        </button>
      </div>

      <div className="dw-pc__quick">
        <div className="dw-pc__quick-group">
          <span className="dw-pc__quick-label" id="dw-pc-stage-label">业务阶段（可多选）</span>
          <div className="dw-pc__chips" role="group" aria-labelledby="dw-pc-stage-label">
            <button type="button" className="dw-pc__chip" aria-pressed={filter.stages.length === 0} onClick={() => onChange({ ...filter, stages: [] })}>全部</button>
            {stageOrder.map(stage => (
              <button type="button" className="dw-pc__chip" key={stage} aria-pressed={filter.stages.includes(stage)} onClick={() => toggleStage(stage)}>
                {careStageFullLabels[stage]}
              </button>
            ))}
          </div>
        </div>
        <div className="dw-pc__quick-group">
          <span className="dw-pc__quick-label" id="dw-pc-status-label">患者管理状态</span>
          <div className="dw-pc__chips" role="group" aria-labelledby="dw-pc-status-label">
            <button type="button" className="dw-pc__chip" aria-pressed={filter.statuses.length === 0} onClick={() => onChange({ ...filter, statuses: [] })}>全部</button>
            {statusOrder.map(status => (
              <button type="button" className="dw-pc__chip" key={status} aria-pressed={filter.statuses[0] === status && filter.statuses.length === 1} onClick={() => onChange({ ...filter, statuses: [status] })}>
                {managementStatusLabels[status]}
              </button>
            ))}
          </div>
        </div>
      </div>

      {open && (
        <div className="dw-pc__advanced" id="dw-pc-advanced">
          <div className="dw-pc__advanced-grid">
            <label className="dw-pc__field">
              <span>最小年龄</span>
              <input type="number" min={0} max={120} value={draft.ageMin} onChange={event => setDraft({ ...draft, ageMin: event.target.value })} />
            </label>
            <label className="dw-pc__field">
              <span>最大年龄</span>
              <input type="number" min={0} max={120} value={draft.ageMax} onChange={event => setDraft({ ...draft, ageMax: event.target.value })} />
            </label>
            <label className="dw-pc__field">
              <span>负责医生</span>
              <select value={draft.doctor} onChange={event => setDraft({ ...draft, doctor: event.target.value })}>
                <option value="">全部医生</option>
                {doctors.map(doctor => <option key={doctor} value={doctor}>{doctor}</option>)}
              </select>
            </label>
            <label className="dw-pc__field">
              <span>建档时间起</span>
              <input type="date" value={draft.createdAtFrom} onChange={event => setDraft({ ...draft, createdAtFrom: event.target.value })} />
            </label>
            <label className="dw-pc__field">
              <span>建档时间止</span>
              <input type="date" value={draft.createdAtTo} onChange={event => setDraft({ ...draft, createdAtTo: event.target.value })} />
            </label>
            <label className="dw-pc__field">
              <span>最近活动起</span>
              <input type="date" value={draft.activityFrom} onChange={event => setDraft({ ...draft, activityFrom: event.target.value })} />
            </label>
            <label className="dw-pc__field">
              <span>最近活动止</span>
              <input type="date" value={draft.activityTo} onChange={event => setDraft({ ...draft, activityTo: event.target.value })} />
            </label>
          </div>
          <div className="dw-pc__advanced-actions">
            <button type="button" className="button" onClick={applyAdvanced}>应用筛选</button>
            <button type="button" className="button button-secondary" onClick={resetAdvanced}>重置筛选</button>
          </div>
        </div>
      )}

      <div className="dw-pc__filter-foot">
        <p className="dw-pc__result" role="status">
          {resultCount === totalCount ? `当前显示全部 ${totalCount} 位演示患者。` : `当前筛选下有 ${resultCount} 位患者，共 ${totalCount} 位。`}
        </p>
        {isFilterActive(filter) && (
          <div className="dw-pc__summary">
            <span className="dw-pc__quick-label">当前筛选</span>
            <ul>{parts.map(part => <li key={part}>{part}</li>)}</ul>
            <button type="button" className="text-button" onClick={clearAll}>清空筛选</button>
          </div>
        )}
      </div>
    </section>
  )
}
