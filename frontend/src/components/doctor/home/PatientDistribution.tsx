import {
  careStageFullLabels,
  doctorStageCounts,
  managedPatientTotal,
  stageDistributionNote
} from '../../../data/doctorHomeDemo'
import { stageIcons } from './doctorHomeIcons'

// 三个业务阶段各自独立成行，不做饼图也不做堆叠条：
// 三个阶段允许交叉计数，任何“互斥比例”的表达都会误导（任务书 8.2）。
// 细条只按各自占管理患者总数的比例示意，独立刻度，且不显示百分比数字。
export default function PatientDistribution() {
  return (
    <section className="dw-panel dw-home__distribution" aria-labelledby="dw-home-distribution-title">
      <div className="dw-home__panel-head">
        <h2 className="dw-panel-title" id="dw-home-distribution-title">患者业务阶段分布</h2>
        <span className="dw-home__panel-tag">虚构演示数据</span>
      </div>

      <ul className="dw-home__distribution-list" role="list">
        {doctorStageCounts.map(item => {
          const StageIcon = stageIcons[item.stage]
          const label = careStageFullLabels[item.stage]
          return (
            <li className="dw-home__distribution-row" key={item.stage}>
              <span className="dw-home__distribution-icon" aria-hidden="true"><StageIcon size={17} /></span>
              <span className="dw-home__distribution-name">{label}</span>
              <span className="dw-home__distribution-value">{item.count}</span>
              <span className="dw-home__distribution-track" aria-hidden="true">
                <span
                  className="dw-home__distribution-fill"
                  style={{ width: `${Math.round((item.count / managedPatientTotal) * 100)}%` }}
                />
              </span>
              <span className="dw-sr-only">{label} {item.count} 名患者（虚构演示数据）</span>
            </li>
          )
        })}
      </ul>

      <p className="dw-caption">{stageDistributionNote}</p>
    </section>
  )
}
