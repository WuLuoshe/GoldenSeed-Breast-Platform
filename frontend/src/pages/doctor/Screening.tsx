import { useState, useRef, useEffect } from 'react'
import { HealthProgress } from '../../components/RecordStats'
import TriageDecisionCard from '../../components/workflow/TriageDecisionCard'
import { Panel } from '../../components/patient/PatientUi'
import { useWorkflow } from '../../layouts/PatientLayout'

export default function Screening() {
  const { data, patientBase, eventForm, patientRole, clinician } = useWorkflow()
  return (
    <>
      {patientRole && <HealthProgress data={data} base={patientBase} />}
      <Panel title={patientRole ? "症状检查" : "第一阶段 · 检查与诊断评估"}>
        <p>
          {patientRole ? '记录近期的不适和既往健康情况，上传检查资料，供医生查看和评估。' : '登记患者自述症状，关联检查资料，由医生复核后确认病变性质。当前入口演示软件工作流。'}
        </p>
        {eventForm(
          'symptom',
          '乳腺症状与既往史记录',
          <PainPicker patientRole={patientRole} />
        )}
      </Panel>
      {clinician && <TriageDecisionCard />}
      {!patientRole && <Panel title="AI 与数据支持边界">
        <div className="bw-capabilities">
          <div>
            <h3>HE 癌灶识别</h3>
            <p>CAMELYON 淋巴结 H&E 辅助提示已接入「病理阅片与标注」工作台（GenBio-PathFM），须由医生复核。BCNB 外部验证仍待完成。</p>
          </div>
          <div>
            <h3>影像与病理分流</h3>
            <p>CBIS-DDSM / CMMD 与病理特征。良恶性分流由医生复核字段驱动。</p>
          </div>
          <div>
            <h3>报告提取与分型</h3>
            <p>REG2025、ACROBAT / IHC4BC 接入位置，已提供人工登记与只读展示。</p>
          </div>
        </div>
      </Panel>}
    </>
  )
}

function PainPicker({ patientRole }: { patientRole: boolean }) {
  const [value, setValue] = useState(0)
  const group = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const form = group.current?.closest('form')
    const reset = () => setValue(0)
    form?.addEventListener('reset', reset)
    return () => form?.removeEventListener('reset', reset)
  }, [])
  return (
    <div className="screening-pain" ref={group} role="group" aria-label="患者自述疼痛程度">
      <label>
        {patientRole ? "疼痛评分" : "疼痛程度（患者自述 0–10）"}
        <input type="number" name="pain" min={0} max={10} defaultValue={0} onChange={e => setValue(e.target.valueAsNumber)} />
      </label>
      {patientRole && <small className="pain-help">请按自己的感受选择 0–10 分</small>}
      <div className="pain-options">
        {Array.from({ length: 11 }, (_, score) => (
          <button key={score} aria-pressed={score === value} type="button" aria-label={`疼痛程度 ${score} 分`}
            onClick={event => {
              const input = event.currentTarget.form?.elements.namedItem('pain')
              if (input instanceof HTMLInputElement) {
                input.valueAsNumber = score
                setValue(score)
                input.focus()
              }
            }}>{score}</button>
        ))}
      </div>
    </div>
  )
}
