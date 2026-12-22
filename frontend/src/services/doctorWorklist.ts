import { breastApi, readBreastSession } from './breastApi'
import { cancelledPlanIds } from './followupModel'
import type { Workflow, WorkflowEvent } from './breastApi'

export type DoctorRecord = { id: string; record: Workflow }
export function hasDocuments(record: Workflow) {
  return record.events.some(event => event.kind === 'document')
}

export function doctorPending(record: Workflow) {
  const reviews = new Set(record.events.filter(e => e.kind === 'task_complete').map(e => e.detail.related_id))
  const cancelled = cancelledPlanIds(record.events)
  const feedback = record.events.filter(e => e.kind === 'feedback' && !reviews.has(e.id) && !cancelled.has(e.detail.related_id))
  const messages = record.events.filter(e => e.kind === 'message').slice().sort((a,b) => Date.parse(b.created_at) - Date.parse(a.created_at))
  return { feedback, awaitingReply: messages[0]?.role === 'patient' ? messages[0] : undefined }
}
export function doctorAppointments(record: Workflow): WorkflowEvent[] {
  const cancelled = new Set(record.events.filter(e => e.kind === 'appointment_cancel').map(e => e.detail.related_id))
  return record.events.filter(e => e.kind === 'appointment' && !cancelled.has(e.id))
}

export function doctorSchedule(record: Workflow) {
  const cancelled = cancelledPlanIds(record.events)
  return [...doctorAppointments(record), ...record.events.filter(e => e.kind === 'followup_plan' && !cancelled.has(e.id))]
}

export function doctorTasks(rows: DoctorRecord[]) {
  return rows.flatMap(({ id, record }) => {
    const { feedback, awaitingReply } = doctorPending(record)
    return [
      ...feedback.map(e => ({ id, type: '反馈复评', path: record.profile.management_stage === 'stage3_followup' ? 'stage3' : 'followup', event: e })),
      ...(awaitingReply ? [{ id, type: '留言回复', path: 'messages', event: awaitingReply }] : []),
      ...(record.profile.lesion_nature === 'pending' ? [{ id, type: '诊断评估', path: 'screening', event: undefined }] : [])
    ]
  })
}

// Several retained directory views may request the same authorized record in
// one render. Share only concurrent reads, scoped to the current access token.
const inFlight = new Map<string, Promise<Workflow>>()
export function loadDoctorRecord(id: string) {
  const key = (readBreastSession()?.access_token || '') + ':' + id
  let request = inFlight.get(key)
  if (!request) {
    request = breastApi<Workflow>('/workflow/patients/' + id).finally(()=>inFlight.delete(key))
    inFlight.set(key, request)
  }
  return request
}
