import { Info } from '@phosphor-icons/react'
import { demoDataNotice } from '../../../data/doctorHomeDemo'
import { summarySentence } from '../../../services/doctorHomeModel'
import type { DoctorHomeSummary } from '../../../services/doctorHomeModel'

// 概览区：全页唯一的 h1，加两个演示标记、一句由演示数据实时计算的今日摘要，
// 以及固定的虚构数据声明。摘要不含虚构趋势、环比或增长数字。
export default function OverviewHeader({ summary }: { summary: DoctorHomeSummary }) {
  return (
    <header className="dw-home__overview">
      <div className="dw-home__title-row">
        <h1 className="dw-page-title">医生工作台</h1>
        <span className="dw-demo-badge">科研原型</span>
        <span className="dw-demo-badge">演示数据</span>
      </div>
      <p className="dw-home__summary">{summarySentence(summary)}</p>
      <p className="dw-home__notice">
        <Info size={17} aria-hidden="true" />
        {demoDataNotice}
      </p>
    </header>
  )
}
