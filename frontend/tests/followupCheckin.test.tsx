import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it, vi } from 'vitest'
import FollowupCheckin from '../src/pages/patient/FollowupCheckin'
import { getMockWorkflow, MOCK_BENIGN_PATIENT_ID } from '../src/services/mockDemoData'

const record = vi.hoisted(() => vi.fn())
const restoredDraft = vi.hoisted(() => vi.fn())
vi.mock('react', async importOriginal => {
  const react = await importOriginal<typeof import('react')>()
  return {
    ...react,
    useState(initial: unknown) {
      const isDraft = initial && typeof initial === 'object' && 'taskId' in initial && 'symptoms' in initial
      return react.useState(isDraft ? restoredDraft() ?? initial : initial)
    }
  }
})
vi.mock('../src/hooks/usePatientRecord', () => ({ usePatientRecord: record }))
vi.mock('../src/layouts/WorkflowLayout', () => ({
  useRoleWorkflow: () => ({ session: { patient_id: MOCK_BENIGN_PATIENT_ID } })
}))

it('does not render another patient’s history while the active record changes', () => {
  const data = getMockWorkflow(MOCK_BENIGN_PATIENT_ID)
  record.mockReturnValue({ data: { ...data, patient: { ...data.patient, id: 'previous' } }, loading: false })
  const html = renderToStaticMarkup(<FollowupCheckin />)
  expect(html).toContain('正在读取随访档案')
  expect(html).not.toContain('我的打卡记录')
})

it.each([true, false])('keeps feedback controls in sync with refresh state (%s)', loading => {
  record.mockReturnValue({ data: getMockWorkflow(MOCK_BENIGN_PATIENT_ID), loading })
  const html = renderToStaticMarkup(<FollowupCheckin />)
  for (const tag of ['select', 'textarea']) {
    const field = html.match(new RegExp('<' + tag + '[^>]*>'))?.[0]
    expect(field).toBeDefined()
    expect(field?.includes('disabled')).toBe(loading)
  }
})

it.each(['feedback', 'followup_cancelled'])('requires an explicit new choice after refresh reports %s', kind => {
  const data = getMockWorkflow(MOCK_BENIGN_PATIENT_ID)
  const task = { ...data.events[0], id: 'original', kind: 'followup_plan', detail: { notes: '' } }
  const update = { ...task, id: 'update', kind, detail: { related_id: task.id } }
  record.mockReturnValue({ data: { ...data, events: [task, update] }, loading: false })
  const draft = { taskId: task.id, symptoms: '保留草稿' }
  restoredDraft.mockReturnValueOnce(draft)
  const html = renderToStaticMarkup(<FollowupCheckin />)
  expect(html).toContain('保留草稿')
  expect(html).toContain('请先核对下方打卡记录')
  expect(html).toMatch(/<option[^>]*value="original"[^>]*selected/)
  expect(html).toMatch(/<button[^>]*patient-feedback-submit[^>]*disabled/)

  restoredDraft.mockReturnValueOnce({ ...draft, taskId: '' })
  const reselected = renderToStaticMarkup(<FollowupCheckin />)
  expect(reselected).toContain('保留草稿')
  expect(reselected).not.toMatch(/<button[^>]*patient-feedback-submit[^>]*disabled/)
})
