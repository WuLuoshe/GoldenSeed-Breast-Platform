import type { Workflow, WorkflowEvent } from './breastApi'

export type DoctorRecord = { id: string; record: Workflow }
export function doctorPending(record: Workflow) {
  const reviews = new Set(record.events.filter(e => e.kind === 'task_complete').map(e => e.detail.related_id))
  const cancelled = new Set(record.events.filter(e => e.kind === 'followup_cancelled').flatMap(e => [e.id, e.detail.related_id]))
  const feedback = record.events.filter(e => e.kind === 'feedback' && !reviews.has(e.id) && !cancelled.has(e.detail.related_id))
  const messages = record.events.filter(e => e.kind === 'message').slice().sort((a,b) => Date.parse(b.created_at) - Date.parse(a.created_at))
  return { feedback, awaitingReply: messages[0]?.role === 'patient' ? messages[0] : undefined }
}
export function doctorAppointments(record: Workflow): WorkflowEvent[] {
  const cancelled = new Set(record.events.filter(e => e.kind === 'appointment_cancel').map(e => e.detail.related_id))
  return record.events.filter(e => e.kind === 'appointment' && !cancelled.has(e.id))
}
