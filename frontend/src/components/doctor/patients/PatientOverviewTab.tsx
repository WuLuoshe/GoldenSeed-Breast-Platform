import { careStageFullLabels, careStageLabels } from '../../../data/doctorHomeDemo'
import type { CareStageId } from '../../../data/doctorHomeDemo'
import type { DemoPatient, DemoTimelineEvent } from '../../../data/patientsDemo'
import { patientMedicalReviewLabel } from '../../../data/patientsDemo'
import { formatDate, formatDateTime } from '../../../services/patientCenterModel'
import { PatientStageTags } from './patientBits'

type Props = {
  patient: DemoPatient
  events: readonly DemoTimelineEvent[]
}

const stageOrder: readonly CareStageId[] = ['pre', 'on', 'post']

// 档案概览：管理资料 + 业务参与 + 最近活动；AI 分析与医学审核分开表达，
// 没有演示记录时给真实空状态，不编造结果（任务书 9.3、9.5）。
export default function PatientOverviewTab({ patient, events }: Props) {
  const latest = events[0]
  const recordEvents = events.filter(event => event.eventType === 'screening-record' || event.eventType === 'report-status')
  const aiEvents = events.filter(event => event.eventType === 'ai-analysis')

  return (
    <div className="dw-pc__overview">
      <section className="dw-pc__ov-block" aria-labelledby="dw-pc-ov-base">
        <h3 className="dw-panel-title" id="dw-pc-ov-base">基本资料摘要</h3>
        <dl className="dw-pc__ov-list">
          <div><dt>年龄 / 性别</dt><dd>{patient.age} 岁 · {patient.gender}</dd></div>
          <div><dt>建档时间</dt><dd>{formatDate(patient.createdAt)}</dd></div>
          <div><dt>联系手机号</dt><dd>{patient.contactPhone ?? '未填写'}</dd></div>
          <div><dt>管理备注</dt><dd>{patient.administrativeNote ?? '无'}</dd></div>
        </dl>
      </section>

      <section className="dw-pc__ov-block" aria-labelledby="dw-pc-ov-stage">
        <h3 className="dw-panel-title" id="dw-pc-ov-stage">业务阶段参与</h3>
        <PatientStageTags stages={patient.businessStages} />
        <ul className="dw-pc__ov-stage-list">
          {stageOrder.map(stage => (
            <li key={stage}>
              {careStageFullLabels[stage]}：{events.filter(event => event.businessStage === stage).length} 条演示记录
            </li>
          ))}
        </ul>
      </section>

      <section className="dw-pc__ov-block" aria-labelledby="dw-pc-ov-activity">
        <h3 className="dw-panel-title" id="dw-pc-ov-activity">最近业务活动</h3>
        {latest ? (
          <p className="dw-pc__ov-line">{latest.title} · {formatDateTime(latest.occurredAt)}（{careStageLabels[latest.businessStage]}）</p>
        ) : (
          <p className="dw-caption">该患者暂无业务活动记录。</p>
        )}
        <h3 className="dw-panel-title">最近检查或资料登记</h3>
        {recordEvents[0] ? (
          <p className="dw-pc__ov-line">{recordEvents[0].title} · {formatDateTime(recordEvents[0].occurredAt)}</p>
        ) : (
          <p className="dw-caption">暂无检查或资料登记记录。</p>
        )}
      </section>

      <section className="dw-pc__ov-block" aria-labelledby="dw-pc-ov-ai">
        <h3 className="dw-panel-title" id="dw-pc-ov-ai">AI 分析状态</h3>
        {aiEvents.length > 0 ? (
          <>
            <p className="dw-pc__ov-line">{aiEvents[0].title} · {formatDateTime(aiEvents[0].occurredAt)}（共 {aiEvents.length} 条演示记录）</p>
            <p className="dw-caption">AI 分析为演示用途，不构成诊断；AI 分析已生成不代表医生已经审核。</p>
          </>
        ) : (
          <p className="dw-caption">暂无 AI 分析演示记录。</p>
        )}
        <h3 className="dw-panel-title">医学审核状态</h3>
        <p className="dw-pc__review">{patientMedicalReviewLabel}</p>
      </section>
    </div>
  )
}
