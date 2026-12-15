import type { PatientStats as PatientStatsModel } from '../../../services/patientCenterModel'

// 四项紧凑统计：数字全部由页面从同一患者快照实时计算传入，组件不写死任何数值。
export default function PatientStats({ stats }: { stats: PatientStatsModel }) {
  const items = [
    { id: 'total', label: '患者总数', value: stats.total },
    { id: 'active', label: '在管患者', value: stats.active },
    { id: 'contact', label: '待联系患者', value: stats.contactPending },
    { id: 'archived', label: '已归档患者', value: stats.archived }
  ]
  return (
    <section className="dw-pc__stats" aria-label="患者统计">
      <ul>
        {items.map(item => (
          <li className="dw-pc__stat" key={item.id}>
            <p className="dw-pc__stat-value">{item.value}</p>
            <p className="dw-pc__stat-label">{item.label}</p>
          </li>
        ))}
      </ul>
      <p className="dw-caption">虚构演示数据；统计由当前患者目录实时计算，管理状态变化后同步更新。</p>
    </section>
  )
}
