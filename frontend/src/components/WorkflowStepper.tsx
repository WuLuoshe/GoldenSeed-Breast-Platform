import type { DiseaseStage } from '../services/breastApi'
import { diseaseStageLabels } from '../services/breastApi'

const steps: DiseaseStage[] = ['STAGE_1', 'STAGE_2', 'STAGE_3']

export default function WorkflowStepper({
  currentStage
}: {
  currentStage: DiseaseStage
}) {
  if (currentStage === 'CLOSED')
    return (
      <nav aria-label="诊疗阶段进度" className="workflow-stepper">
        <strong aria-current="step">{diseaseStageLabels.CLOSED}</strong>
      </nav>
    )
  const currentIndex = Math.max(steps.indexOf(currentStage), 0)
  return (
    <nav aria-label="诊疗阶段进度" className="workflow-stepper">
      <ol>
        {steps.map((stage, index) => {
          const status =
            index < currentIndex
              ? 'complete'
              : index === currentIndex
                ? 'current'
                : 'upcoming'
          const [title, description] = diseaseStageLabels[stage].split('：')
          return (
            <li
              key={stage}
              className={`workflow-step is-${status}`}
              aria-current={index === currentIndex ? 'step' : undefined}
            >
              <div className="workflow-step-head">
                <span className="workflow-step-node" aria-hidden="true">
                  {index < currentIndex ? '✓' : index + 1}
                </span>
                {index < steps.length - 1 && (
                  <span className="workflow-step-line" aria-hidden="true" />
                )}
              </div>
              <div className="workflow-step-copy">
                <strong>{description}</strong>
                <span>{title}{status === 'current' ? ' · 当前阶段' : status === 'complete' ? ' · 已完成' : ''}</span>
              </div>
            </li>
          )
        })}
      </ol>
    </nav>
  )
}
