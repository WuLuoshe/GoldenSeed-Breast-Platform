import { expect, it } from 'vitest'
import { clampLauncher, clampPanelBox, isDrag, launcherMargin, quickQuestions, resizePanelBox, resolveNavigation, scopeKey, isCurrent, statusLabel } from '../src/components/agent/agentModel'
import { agentError } from '../src/services/agentApi'

it('limits shortcuts by role', () => {
  expect(quickQuestions('patient').join()).not.toMatch(/病理|分型|冲突/)
  expect(quickQuestions('clinician')).toEqual(quickQuestions('admin'))
  expect(quickQuestions('screener')).not.toEqual(quickQuestions('admin'))
  expect(quickQuestions('patient')).toHaveLength(4)
})
it.each([
  ['clinician', 'profile', '/doctor/patient/p/profile'],
  ['patient', 'followup', '/patient/patient/p/followup'],
  ['screener', 'screening', '/imaging/patient/p/screening'],
  ['patient', 'viewer', null], ['screener', 'followup', null], ['admin', '../other', null]
])('resolves %s %s', (role, tab, expected) => expect(resolveNavigation(role, 'p', tab)).toBe(expected))
it('changes the React reset key and rejects late requests', () => {
  const scope = { role: 'admin', patientRole: false, patientId: 'p', localDemo: false }
  expect(scopeKey(scope)).not.toBe(scopeKey({ ...scope, patientId: 'q' }))
  expect(scopeKey(scope)).not.toBe(scopeKey({ ...scope, role: 'clinician' }))
  expect(isCurrent({ current: 2 }, 1)).toBe(false)
  expect(isCurrent({ current: 2 }, 2)).toBe(true)
})
it('labels modes and conflicts', () => {
  expect(statusLabel('deterministic')).toBe('离线规则')
  expect(statusLabel('llm_enhanced')).toBe('LLM 增强')
  expect(agentError({ status: 409, code: 'AGENT_SNAPSHOT_CHANGED' })).toBe('档案已更新，请刷新后重新提问')
})
it('treats movement within the threshold as a click', () => {
  expect(isDrag(0, 0)).toBe(false)
  expect(isDrag(4, 4)).toBe(false)
  expect(isDrag(6, 0)).toBe(false)
  expect(isDrag(5, 4)).toBe(true)
  expect(isDrag(0, -7)).toBe(true)
})
it('keeps the launcher inside the viewport', () => {
  expect(clampLauncher(-40, -40, 64, 64, 1024, 768)).toEqual({ left: launcherMargin, top: launcherMargin })
  expect(clampLauncher(5000, 5000, 64, 64, 1024, 768)).toEqual({ left: 1024 - 64 - launcherMargin, top: 768 - 64 - launcherMargin })
  expect(clampLauncher(300, 200, 64, 64, 390, 844)).toEqual({ left: 300, top: 200 })
  expect(clampLauncher(380, 800, 52, 52, 390, 844)).toEqual({ left: 390 - 52 - launcherMargin, top: 844 - 52 - launcherMargin })
})
it('clamps the floating window inside the viewport with minimum size', () => {
  expect(clampPanelBox({ left: -50, top: -50, width: 460, height: 640 }, 1200, 900))
    .toEqual({ left: 8, top: 8, width: 460, height: 640 })
  expect(clampPanelBox({ left: 0, top: 0, width: 2000, height: 2000 }, 1200, 900))
    .toEqual({ left: 8, top: 8, width: 1184, height: 884 })
  expect(clampPanelBox({ left: 10, top: 10, width: 100, height: 100 }, 1200, 900))
    .toEqual({ left: 10, top: 10, width: 360, height: 420 })
})
it('keeps a restored panel and both resize edges visible on short landscape screens', () => {
  const restored = clampPanelBox({ left: 900, top: 300, width: 460, height: 640 }, 844, 390)
  expect(restored).toEqual({ left: 376, top: 8, width: 460, height: 374 })
  for (const edge of ['n', 's'] as const) {
    expect(resizePanelBox(restored, edge, 0, 80, 844, 390)).toEqual(restored)
  }
})
it('resizes from an edge without moving the opposite side', () => {
  const base = { left: 200, top: 100, width: 460, height: 640 }
  const west = resizePanelBox(base, 'w', -60, 0, 1600, 1000)
  expect(west.left).toBe(140)
  expect(west.width).toBe(520)
  expect(west.left + west.width).toBe(base.left + base.width)
  const north = resizePanelBox(base, 'n', 0, -40, 1600, 1000)
  expect(north.top).toBe(60)
  expect(north.height).toBe(680)
  expect(north.top + north.height).toBe(base.top + base.height)
  const southEast = resizePanelBox(base, 'se', 120, 80, 1600, 1000)
  expect(southEast.width).toBe(580)
  expect(southEast.height).toBe(720)
  expect(southEast.left).toBe(200)
  expect(southEast.top).toBe(100)
})
it('stops at the minimum size and never leaves the viewport', () => {
  const base = { left: 300, top: 200, width: 400, height: 500 }
  const narrow = resizePanelBox(base, 'w', 300, 0, 1600, 1000)
  expect(narrow.width).toBe(360)
  expect(narrow.left).toBe(base.left + base.width - 360)
  const short = resizePanelBox(base, 'n', 0, 400, 1600, 1000)
  expect(short.height).toBe(420)
  expect(short.top).toBe(base.top + base.height - 420)
  const huge = resizePanelBox(base, 'se', 5000, 5000, 1600, 1000)
  expect(huge.left + huge.width).toBeLessThanOrEqual(1600 - 8)
  expect(huge.top + huge.height).toBeLessThanOrEqual(1000 - 8)
})
