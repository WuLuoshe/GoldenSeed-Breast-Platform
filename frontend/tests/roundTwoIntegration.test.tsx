import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { restoreLauncher } from '../src/components/agent/CareCopilot'
import { launcherMargin } from '../src/components/agent/agentModel'
import { menuIndex } from '../src/components/agent/CopilotMenu'
import { breastApi, BREAST_SESSION } from '../src/services/breastApi'
import { uploadKbFiles } from '../src/services/kbApi'
import { MOCK_BENIGN_PATIENT_ID } from '../src/services/mockDemoData'

const last = 'breastcare.lastPatientId'
beforeEach(() => {
  const data = new Map<string, string>()
  vi.stubGlobal('sessionStorage', {
    get length() { return data.size },
    key: (i: number) => [...data.keys()][i],
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => data.set(k, v),
    removeItem: (k: string) => data.delete(k)
  })
  sessionStorage.setItem(BREAST_SESSION, JSON.stringify({ access_token: 'valid', role: 'patient', patient_id: MOCK_BENIGN_PATIENT_ID }))
  sessionStorage.setItem(last, 'old')
})
afterEach(() => { vi.unstubAllGlobals() })

it('clamps a hidden launcher after shrink and again when actual dimensions return', () => {
  vi.stubGlobal('window', { innerWidth: 360, innerHeight: 320 })
  const anchor = { x: 1, y: 1 }
  expect(restoreLauncher(anchor, null)).toEqual({ left: 292 - launcherMargin, top: 252 - launcherMargin })
  const button = { offsetWidth: 90, offsetHeight: 80 } as HTMLButtonElement
  expect(restoreLauncher(anchor, button)).toEqual({ left: 270 - launcherMargin, top: 240 - launcherMargin })
})

it.each([['/auth/token', '/'], ['/demo-session', '/'], ['/workflow/me', '/staff/login/']])(
  'preserves the existing session on 401 for %s at %s', async (path, pathname) => {
    const dispatchEvent = vi.fn()
    vi.stubGlobal('window', { location: { pathname }, dispatchEvent })
    vi.stubGlobal('fetch', async () => Response.json({}, { status: 401 }))
    await expect(breastApi(path)).rejects.toMatchObject({ status: 401 })
    expect(sessionStorage.getItem(BREAST_SESSION)).toContain('valid')
    expect(sessionStorage.getItem(last)).toBe('old')
    expect(dispatchEvent).not.toHaveBeenCalled()
  }
)

it('clears the last patient on expiry of the active session', async () => {
  sessionStorage.setItem(last, 'active')
  vi.stubGlobal('window', { location: { pathname: '/doctor/workspace' }, dispatchEvent: vi.fn() })
  vi.stubGlobal('fetch', async () => Response.json({}, { status: 401 }))
  await expect(breastApi('/workflow/me')).rejects.toMatchObject({ status: 401 })
  expect(sessionStorage.getItem(last)).toBeNull()
})

it('cycles menu buttons and jumps to the first and last item', () => {
  expect(menuIndex('ArrowDown', 0, 3)).toBe(1)
  expect(menuIndex('ArrowDown', 2, 3)).toBe(0)
  expect(menuIndex('ArrowUp', 0, 3)).toBe(2)
  expect(menuIndex('Home', 1, 3)).toBe(0)
  expect(menuIndex('End', 1, 3)).toBe(2)
})

it('aborts the active reader and reports cancellation without an auth warning', async () => {
  const abort = vi.fn()
  vi.stubGlobal('FileReader', class {
    onabort = () => {}
    readAsDataURL() {}
    abort() { abort(); this.onabort() }
  })
  const controller = new AbortController()
  const pending = uploadKbFiles([new File(['a'], 'a.txt')],
    { scope: 'public', tags: [], confirm_no_phi: true }, controller.signal)
  controller.abort()
  await expect(pending).resolves.toEqual({ success: 0, notice: '已取消上传' })
  expect(abort).toHaveBeenCalledOnce()
})
