import type { BreastProfile, WorkflowEvent } from './breastApi'

export type RecurrenceRisk = 'LOW' | 'MEDIUM' | 'HIGH'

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

const STORAGE_KEY = 'breastcare.mock.feedback'
const CHECKIN_KEY = 'breastcare.mock.checkins'

type FeedbackStore = Record<string, PatientFeedback[]>
type CheckinStore = Record<string, string[]>

export const recurrenceRiskLabels: Record<RecurrenceRisk, string> = {
  LOW: '低风险',
  MEDIUM: '中风险',
  HIGH: '高风险'
}

export function recurrenceRiskOf(profile: BreastProfile): RecurrenceRisk {
  if (profile.recurrence_risk_level === 'high') return 'HIGH'
  if (profile.recurrence_risk_level === 'medium') return 'MEDIUM'
  if (profile.recurrence_risk_level === 'low') return 'LOW'
  return profile.lesion_nature === 'malignant' ? 'HIGH' : 'LOW'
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

function readStore(): FeedbackStore {
  try {
    const value = localStorage.getItem(STORAGE_KEY)
    return value ? (JSON.parse(value) as FeedbackStore) : {}
  } catch {
    return {}
  }
}

function writeStore(store: FeedbackStore) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(store))
}

export function readPatientFeedback(patientId: string): PatientFeedback[] {
  return (readStore()[patientId] || [])
    .slice()
    .sort((left, right) => right.createdAt.localeCompare(left.createdAt))
}

function readCheckinStore(): CheckinStore {
  try {
    const value = localStorage.getItem(CHECKIN_KEY)
    return value ? (JSON.parse(value) as CheckinStore) : {}
  } catch {
    return {}
  }
}

export function readCheckinTasks(patientId: string): string[] {
  return readCheckinStore()[patientId] || []
}

export function toggleCheckinTask(patientId: string, task: string): string[] {
  const store = readCheckinStore()
  const current = store[patientId] || []
  store[patientId] = current.includes(task)
    ? current.filter((item) => item !== task)
    : [...current, task]
  localStorage.setItem(CHECKIN_KEY, JSON.stringify(store))
  return store[patientId]
}

export function addPatientFeedback(
  patientId: string,
  input: { task: string; symptoms: string }
): PatientFeedback {
  const store = readStore()
  const feedback: PatientFeedback = {
    id:
      typeof crypto !== 'undefined' && 'randomUUID' in crypto
        ? crypto.randomUUID()
        : 'feedback-' + Date.now(),
    patientId,
    task: input.task,
    symptoms: input.symptoms,
    createdAt: new Date().toISOString()
  }
  store[patientId] = [feedback, ...(store[patientId] || [])]
  writeStore(store)
  return feedback
}

export function saveFeedbackReview(
  patientId: string,
  feedbackId: string,
  review: string
) {
  const store = readStore()
  store[patientId] = (store[patientId] || []).map((item) =>
    item.id === feedbackId
      ? { ...item, review, reviewedAt: new Date().toISOString() }
      : item
  )
  writeStore(store)
}
