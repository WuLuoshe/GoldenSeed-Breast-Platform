import type { BreastProfile, WorkflowEvent } from './breastApi'

export type RecurrenceRisk = 'LOW' | 'MEDIUM' | 'HIGH' | 'UNKNOWN'

export type PlanRequest = { signature: string; id: string }

export function planRequest(
  previous: PlanRequest | null,
  patientId: string,
  payload: Record<string, unknown>
): PlanRequest {
  const signature = JSON.stringify([patientId, payload])
  return previous?.signature === signature
    ? previous
    : { signature, id: crypto.randomUUID() }
}

export type FollowupPlan = {
  id: string
  title: string
  scheduledAt?: string | null
  notes: string
  source: 'doctor'
}

export type PatientFeedback = {
  id: string
  patientId: string
  task: string
  symptoms: string
  createdAt: string
  review?: string
  reviewedAt?: string
}

export const recurrenceRiskLabels: Record<RecurrenceRisk, string> = {
  LOW: '低风险',
  MEDIUM: '中风险',
  HIGH: '高风险',
  UNKNOWN: '待评估'
}

export function recurrenceRiskOf(profile: BreastProfile): RecurrenceRisk {
  if (profile.recurrence_risk_level === 'high') return 'HIGH'
  if (profile.recurrence_risk_level === 'medium') return 'MEDIUM'
  if (profile.recurrence_risk_level === 'low') return 'LOW'
  return 'UNKNOWN'
}

export function followupPlansFromEvents(
  events: WorkflowEvent[]
): FollowupPlan[] {
  return events
    .filter((item) => item.kind === 'followup_plan')
    .map((item) => ({
      id: item.id,
      title: item.title,
      scheduledAt: item.detail.date,
      notes: item.detail.notes,
      source: 'doctor' as const
    }))
    .reverse()
}

export function patientFeedbackFromEvents(events: WorkflowEvent[]): PatientFeedback[] {
  const reviews = new Map(
    events
      .filter((item) => item.kind === 'task_complete')
      .map((item) => [item.detail.related_id, item])
  )

  return events
    .filter((item) => item.kind === 'feedback')
    .map((item) => {
      const review = reviews.get(item.id)
      return {
        id: item.id,
        patientId: item.patient_id,
        task: item.title,
        symptoms: item.detail.notes,
        createdAt: item.created_at,
        review: review?.detail.notes,
        reviewedAt: review?.created_at
      }
    })
    .reverse()
}
