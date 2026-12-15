import { Funnel, MagnifyingGlass, X } from '@phosphor-icons/react'
import { reviewStatusLabels, screeningStatusLabels } from '../../../data/screeningDemo'
import type { ReviewStatus, ScreeningRecordStatus } from '../../../data/screeningDemo'
import { isScreeningFilterActive } from '../../../services/screeningModel'
import type { ScreeningFilter } from '../../../services/screeningModel'

type Props = {
  filter: ScreeningFilter
  resultCount: number
  totalCount: number
  onChange: (filter: ScreeningFilter) => void
  onClearAll: () => void
}

const statusOrder: readonly ScreeningRecordStatus[] = ['registered', 'assessed']
const reviewOrder: readonly ReviewStatus[] = ['pending', 'reviewed']

function toggle<T>(list: readonly T[], value: T): T[] {
  return list.includes(value) ? list.filter(item => item !== value) : [...list, value]
}

// 搜索 + 三组状态筛选；≤1150px 由 CSS 将三组收进可展开区域。
export default function ScreeningFilters({ filter, resultCount, totalCount, onChange, onClearAll }: Props) {
  const active = isScreeningFilterActive(filter)
  return (
    <section className="dw-panel dw-sc__filters" aria-label="筛查搜索与筛选">
      <div className="dw-sc__filter-row">
        <label className="dw-sc__search">
          <MagnifyingGlass size={17} aria-hidden="true" />
          <input
            type="search"
            value={filter.query}
            placeholder="搜索患者姓名、编号或记录编号"
            aria-label="搜索患者姓名、编号或记录编号"
            onChange={event => onChange({ ...filter, query: event.target.value })}
          />
          {filter.query !== '' && (
            <button type="button" className="dw-sc__clear-search" aria-label="清空搜索" onClick={() => onChange({ ...filter, query: '' })}>
              <X size={15} aria-hidden="true" />
            </button>
          )}
        </label>
      </div>

      <div className="dw-sc__filter-groups">
        <div className="dw-sc__quick-group">
          <p className="dw-sc__quick-label">筛查状态（可多选）</p>
          <div className="dw-sc__chips">
            {statusOrder.map(status => (
              <button
                type="button"
                className="dw-sc__chip"
                key={status}
                aria-pressed={filter.statuses.includes(status)}
                onClick={() => onChange({ ...filter, statuses: toggle(filter.statuses, status) })}
              >
                {screeningStatusLabels[status]}
              </button>
            ))}
          </div>
        </div>
        <div className="dw-sc__quick-group">
          <p className="dw-sc__quick-label">AI 分析状态</p>
          <div className="dw-sc__chips">
            <button
              type="button"
              className="dw-sc__chip"
              aria-pressed={filter.aiStates.includes('not-connected')}
              onClick={() => onChange({ ...filter, aiStates: toggle(filter.aiStates, 'not-connected') })}
            >
              未接入
            </button>
          </div>
        </div>
        <div className="dw-sc__quick-group">
          <p className="dw-sc__quick-label">医生审核状态（可多选）</p>
          <div className="dw-sc__chips">
            {reviewOrder.map(status => (
              <button
                type="button"
                className="dw-sc__chip"
                key={status}
                aria-pressed={filter.reviews.includes(status)}
                onClick={() => onChange({ ...filter, reviews: toggle(filter.reviews, status) })}
              >
                {reviewStatusLabels[status]}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="dw-sc__filter-foot">
        <p className="dw-sc__result">
          {active ? `筛选出 ${resultCount} / ${totalCount} 条演示筛查记录。` : `当前显示全部 ${totalCount} 条演示筛查记录。`}
        </p>
        {active && (
          <button type="button" className="text-button" onClick={onClearAll}>
            <Funnel size={15} aria-hidden="true" />
            清空筛选
          </button>
        )}
      </div>
    </section>
  )
}
