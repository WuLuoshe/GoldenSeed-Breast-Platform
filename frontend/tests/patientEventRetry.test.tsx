import { expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { submitWorkflowEvent } from '../src/layouts/PatientLayout'
import PatientAppointments, { appointmentSelection } from '../src/pages/patient/PatientAppointments'
import type { Doctor } from '../src/services/patientApi'

vi.mock('../src/services/PatientContext', () => ({
  usePatient: () => ({ data: { appointments: [] }, catalog: { doctors: [], slots: [] } })
}))

it('handles an empty appointment catalog without displaying a booking form', () => {
  const html = renderToStaticMarkup(<MemoryRouter><PatientAppointments /></MemoryRouter>)
  expect(html).toContain('暂无匹配科室')
  expect(html).not.toContain('确认演示预约')
})

it('limits the active doctor to visible results', () => {
  const doctors = [
    { id: 'a', hospital: 'east', department: 'one' },
    { id: 'b', hospital: 'west', department: 'two' }
  ] as Doctor[]
  expect(appointmentSelection(doctors, 'west', 'all', 'a').doctor?.id).toBe('b')
  expect(appointmentSelection(doctors, 'all', 'two', 'a').doctor?.id).toBe('b')
  expect(appointmentSelection(doctors, 'east', 'two', 'a').doctor).toBeUndefined()
})

it.each(['message', 'appointment', 'feedback', 'followup_plan', 'symptom', 'document', 'treatment'])(
  'reuses only an unacknowledged %s request', async kind => {
    const pending = { current: null }
    const payload = { kind, notes: 'test' }
    const post = vi.fn().mockRejectedValueOnce(new Error('lost')).mockResolvedValue(undefined)
    await expect(submitWorkflowEvent(pending, 'a', payload, post)).rejects.toThrow('lost')
    await submitWorkflowEvent(pending, 'a', { ...payload }, post)
    await submitWorkflowEvent(pending, 'a', payload, post)
    const ids = post.mock.calls.map(([body]) => body.request_id)
    expect(ids[0]).toBeTruthy()
    expect(ids[1]).toBe(ids[0])
    expect(ids[2]).not.toBe(ids[0])
  })

it.each([
  [{ kind: 'treatment' }, { kind: 'followup_plan' }],
  [{ kind: 'task_complete', related_id: 'first' }, { kind: 'task_complete', related_id: 'second' }]
])('keeps an unacknowledged request across another form saving and refreshing', async (a, b) => {
  const pending = { current: null }
  const post = vi.fn().mockRejectedValueOnce(new Error('lost')).mockResolvedValue(undefined)
  await expect(submitWorkflowEvent(pending, 'patient', a, post)).rejects.toThrow('lost')
  await submitWorkflowEvent(pending, 'patient', b, post)
  await submitWorkflowEvent(pending, 'patient', { ...a }, post)
  await submitWorkflowEvent(pending, 'patient', { ...a }, post)
  const [first, other, retry, fresh] = post.mock.calls.map(([body]) => body.request_id)
  expect(other).not.toBe(first)
  expect(retry).toBe(first)
  expect(fresh).not.toBe(first)
})

it('isolates changed attachments and patients after failed saves', async () => {
  const pending = { current: null }
  const post = vi.fn().mockRejectedValue(new Error('lost'))
  for (const [patient, content] of [['a', 'first'], ['a', 'second'], ['b', 'second']]) {
    await expect(submitWorkflowEvent(pending, patient, { kind: 'document', content }, post)).rejects.toThrow('lost')
  }
  expect(new Set(post.mock.calls.map(([body]) => body.request_id)).size).toBe(3)
})
