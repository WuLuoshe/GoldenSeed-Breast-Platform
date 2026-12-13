import { describe, expect, it } from 'vitest'
import {
  MOCK_MALIGNANT_PATIENT_ID,
  MOCK_PENDING_PATIENT_ID,
  applyMockEvent,
  getMockWorkflow,
  mockDemoSession,
  resolveMockResponse
} from '../src/services/mockDemoData'

describe('答辩演示兜底数据', () => {
  it('提供完整的演示患者与病例档案', () => {
    const cases = resolveMockResponse('/workflow/patients') as {
      id: string
    }[]
    expect(cases.length).toBeGreaterThanOrEqual(3)

    const workflow = getMockWorkflow(MOCK_MALIGNANT_PATIENT_ID)
    expect(workflow.profile.management_stage).toBe('stage3_followup')
    expect(workflow.events.length).toBeGreaterThan(0)
    expect(workflow.timeline.followups.length).toBeGreaterThan(0)
  })

  it('未登记的患者 id 也能继续走通页面', () => {
    const workflow = getMockWorkflow('unknown-demo-id')
    expect(workflow.patient.id).toBe('unknown-demo-id')
    expect(workflow.profile.patient_id).toBe('unknown-demo-id')
    expect(workflow.events.every((item) => item.patient_id === 'unknown-demo-id')).toBe(
      true
    )
  })

  it('新增流程记录与档案更新可被后续读取', () => {
    const created = applyMockEvent(MOCK_PENDING_PATIENT_ID, {
      kind: 'review',
      title: '演示复评',
      notes: '兜底环境下的复评记录'
    })
    expect(created.patient_id).toBe(MOCK_PENDING_PATIENT_ID)

    const afterEvent = getMockWorkflow(MOCK_PENDING_PATIENT_ID)
    expect(afterEvent.events.some((item) => item.id === created.id)).toBe(true)

    const profile = resolveMockResponse(
      `/patients/${MOCK_PENDING_PATIENT_ID}/breast-profile`,
      'PUT',
      { lesion_nature: 'malignant', management_stage: 'stage2_malignant' }
    ) as { lesion_nature: string; management_stage: string }
    expect(profile.lesion_nature).toBe('malignant')
    expect(getMockWorkflow(MOCK_PENDING_PATIENT_ID).profile.management_stage).toBe(
      'stage2_malignant'
    )
  })

  it('患者演示会话映射到恶性病例', () => {
    const session = mockDemoSession({ role: 'patient', scenario: 'malignant' })
    expect(session.role).toBe('patient')
    expect(session.patient_id).toBe(MOCK_MALIGNANT_PATIENT_ID)
  })

  it('无兜底数据的接口仍返回 undefined', () => {
    expect(resolveMockResponse('/unknown-endpoint')).toBeUndefined()
  })
})
