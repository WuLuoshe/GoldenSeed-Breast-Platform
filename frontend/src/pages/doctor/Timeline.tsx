import { Empty, Panel } from '../../components/patient/PatientUi'
import { eventLabels } from '../../services/breastApi'
import { formatDate } from '../../layouts/workflowConfig'
import { useWorkflow } from '../../layouts/PatientLayout'

export default function Timeline() {
  const {
    kindFilter,
    setKindFilter,
    query,
    setQuery,
    filteredEvents,
    eventCard,
    data
  } = useWorkflow()
  return (
    <>
      <Panel title="诊疗时间线 · 医患共享">
        <p>
          以下记录来自 Python 后端持久化档案。患者自述、医生记录与仿真数据来源分别标示。
        </p>
        <div className="pt-filters">
          <label>
            记录类型
            <select
              value={kindFilter}
              onChange={(event) => setKindFilter(event.target.value)}
            >
              <option value="all">全部类型</option>
              {Object.entries(eventLabels).map(([key, label]) => (
                <option value={key} key={key}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            搜索时间线
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="名称、时间或说明"
            />
          </label>
        </div>
        {filteredEvents.map(eventCard)}
        {!filteredEvents.length && (
          <Empty
            title="暂无匹配记录"
            detail="保存症状、报告、计划或反馈后，会按时间显示在这里。"
          />
        )}
      </Panel>
      <Panel title="后端已有就诊与随访记录">
        {data.timeline.encounters.map((item) => (
          <article className="bw-event" key={item.id}>
            <h3>检查登记 · {item.location_code || '未注明部位'}</h3>
            <p>
              {formatDate(item.captured_at)} · {item.images.length} 份影像 ·{' '}
              {item.status === 'registered' ? '已登记' : '已评估'}
            </p>
          </article>
        ))}
        {data.timeline.followups.filter((item) =>
          !data.events.some((event) => event.kind === 'followup_plan' && event.id === item.id)
        ).map((item) => (
          <article className="bw-event" key={item.id}>
            <h3>既有随访计划</h3>
            <p>
              {formatDate(item.scheduled_at)} ·{' '}
              {item.status === 'completed' ? '已完成' : '待完成'}
            </p>
          </article>
        ))}
      </Panel>
    </>
  )
}
