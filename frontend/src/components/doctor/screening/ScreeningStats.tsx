import type { ScreeningStats as ScreeningStatsModel } from '../../../services/screeningModel'

// 四项紧凑统计：数字全部由页面从同一记录快照实时计算传入，组件不写死任何数值。
export default function ScreeningStats({ stats }: { stats: ScreeningStatsModel }) {
  const items = [
    { id: 'total', label: '筛查记录总数', value: stats.total },
    { id: 'pending', label: '待医生审核', value: stats.pendingReview },
    { id: 'reviewed', label: '已审核记录', value: stats.reviewed },
    { id: 'patients', label: '涉及患者数', value: stats.patientCount }
  ]
  return (
    <section className="dw-sc__stats" aria-label="筛查统计">
      <ul>
        {items.map(item => (
          <li className="dw-sc__stat" key={item.id}>
            <p className="dw-sc__stat-value">{item.value}</p>
            <p className="dw-sc__stat-label">{item.label}</p>
          </li>
        ))}
      </ul>
      <p className="dw-caption">统计由当前演示筛查记录实时计算；AI 分析未接入，不计入任何模型指标。</p>
    </section>
  )
}
