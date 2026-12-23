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
  const cancelled = cancelledPlanIds(events)
  return events
    .filter((item) => item.kind === 'followup_plan' && !cancelled.has(item.id))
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

export function cancelledPlanIds(events: WorkflowEvent[]) {
  return new Set(events.filter(e => e.kind === 'followup_cancelled').flatMap(e => [e.id, e.detail.related_id]).filter(Boolean))
}

export function followupStatus(events: WorkflowEvent[], now = Date.now()) {
  const done = new Set(events.filter(e => e.kind === 'feedback').map(e => e.detail.related_id))
  const plans = followupPlansFromEvents(events)
  const time = (date?: string | null) => date && Number.isFinite(Date.parse(date)) ? Date.parse(date) : Infinity
  const open = plans.filter(p => !done.has(p.id)).sort((a,b) => time(a.scheduledAt) - time(b.scheduledAt))
  const next = open.find(p => time(p.scheduledAt) >= now && time(p.scheduledAt) !== Infinity)
  const past = open.filter(p => time(p.scheduledAt) < now)
  return { plans, open, next, past }
}
