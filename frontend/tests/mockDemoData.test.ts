import { describe, expect, it, vi } from 'vitest'
import {
  MOCK_BENIGN_PATIENT_ID,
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

  it('模拟档案使用后端的 pCR 枚举和 0 至 1 的复发风险评分', () => {
    expect(getMockWorkflow(MOCK_MALIGNANT_PATIENT_ID).profile).toMatchObject({
      pcr_response: 'non_pCR', recurrence_risk_score: 0.62
    })
    expect(getMockWorkflow(MOCK_BENIGN_PATIENT_ID).profile).toMatchObject({
      pcr_response: 'not_applicable', recurrence_risk_score: 0.18
    })
    expect(getMockWorkflow(MOCK_PENDING_PATIENT_ID).profile).toMatchObject({
      pcr_response: 'not_applicable', recurrence_risk_score: null
    })
  })

  it('拒绝未登记的患者 ID', () => {
    expect(() => getMockWorkflow('unknown-demo-id')).toThrow('模拟病例不存在')
    expect(() => getMockWorkflow('__proto__')).toThrow('模拟病例不存在')
  })

  it('本地患者仅能访问绑定病例', () => {
    const session = mockDemoSession({ role: 'patient' })
    expect(session.localDemo).toBe(true)
    vi.stubGlobal('sessionStorage', { getItem: () => JSON.stringify(session) })
    try {
      expect(resolveMockResponse('/workflow/patients')).toMatchObject([{ id: session.patient_id }])
      expect(getMockWorkflow(session.patient_id!).patient.id).toBe(session.patient_id)
      expect(() => resolveMockResponse('/workflow/patients/' + MOCK_PENDING_PATIENT_ID)).toThrow('无权')
      expect(() => applyMockEvent(MOCK_PENDING_PATIENT_ID, {})).toThrow('无权')
    } finally {
      vi.unstubAllGlobals()
    }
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

it('后端断连时显式标记本地会话，后续病例操作不发送到服务器', async () => {
  vi.stubEnv('VITE_DEMO_FALLBACK', 'true')
  vi.resetModules()
  const fetch = vi.fn().mockRejectedValue(new TypeError('offline'))
  vi.stubGlobal('fetch', fetch)
  let stored: string | null = null
  vi.stubGlobal('sessionStorage', { getItem: () => stored })
  const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
  try {
    const { breastApi } = await import('../src/services/breastApi')
    const session = await breastApi('/demo-session', 'POST', { role: 'patient' })
    expect(session).toMatchObject({ localDemo: true, role: 'patient' })
    stored = JSON.stringify(session)
    expect(await breastApi('/workflow/patients')).toMatchObject([{ id: MOCK_MALIGNANT_PATIENT_ID }])
    await expect(breastApi('/workflow/patients/' + MOCK_PENDING_PATIENT_ID)).rejects.toThrow('无权')
    expect(fetch).toHaveBeenCalledOnce()
  } finally {
    warn.mockRestore()
    vi.unstubAllGlobals()
    vi.unstubAllEnvs()
    vi.resetModules()
  }
})
