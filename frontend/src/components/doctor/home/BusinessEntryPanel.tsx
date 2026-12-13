import { Link } from 'react-router-dom'
import { ArrowRight } from '@phosphor-icons/react'
import { businessEntriesHeadTag, businessEntriesNote, doctorBusinessEntries } from '../../../data/doctorHomeDemo'
import { doctorNavPath } from '../../../data/doctorNavMeta'
import { stageIcons } from './doctorHomeIcons'

// 三大业务入口。检查与评估自第四批起是真实可演示模块（/doctor/screening），
// 其余两项仍是 ?module= 规划中说明面板；入口状态与侧边栏 doctorNav.ts 保持一致（P3-02）。
// 三个入口共用同一结构与描边按钮外观，只用图标区分，不做三张装饰过度的营销卡片。
export default function BusinessEntryPanel() {
  return (
    <section className="dw-panel dw-home__entries" aria-labelledby="dw-home-entries-title">
      <div className="dw-home__panel-head">
        <h2 className="dw-panel-title" id="dw-home-entries-title">业务入口</h2>
        <span className="dw-home__panel-tag">{businessEntriesHeadTag}</span>
      </div>

      <ul className="dw-home__entry-list">
        {doctorBusinessEntries.map(entry => {
          const EntryIcon = stageIcons[entry.stage]
          const open = entry.status === 'open'
          return (
            <li key={entry.moduleId}>
              <Link className="dw-home__entry" to={doctorNavPath(entry.moduleId)}>
                <span className="dw-home__entry-icon" aria-hidden="true"><EntryIcon size={19} /></span>
                <span className="dw-home__entry-text">
                  <span className="dw-home__entry-title">
                    {entry.title}
                    <span className={open ? 'dw-home__entry-open-tag' : 'dw-planned-tag'}>{entry.statusLabel}</span>
                  </span>
                  <span className="dw-home__entry-summary">{entry.summary}</span>
                </span>
                {/* 规划项没有真实页面可进，保留空占位让箭头始终落在同一列。 */}
                <span className="dw-home__entry-action">{entry.actionLabel}</span>
                <ArrowRight size={17} aria-hidden="true" className="dw-home__entry-arrow" />
              </Link>
            </li>
          )
        })}
      </ul>

      <p className="dw-caption">{businessEntriesNote}</p>
    </section>
  )
}
