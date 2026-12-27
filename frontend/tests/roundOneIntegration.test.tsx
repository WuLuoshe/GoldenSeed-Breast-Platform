import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import PatientPortalLayout from '../src/layouts/PatientPortalLayout'
import ImagingLayout from '../src/layouts/ImagingLayout'
import { authenticate, rippleAt } from '../src/pages/BreastLogin'
import { breastApi, BREAST_SESSION, readArticleFavorites } from '../src/services/breastApi'
import { uploadKbFiles } from '../src/services/kbApi'

const storage = new Map<string, string>()
beforeEach(() => {
  storage.clear()
  const api = {
    getItem: (key: string) => storage.get(key) ?? null,
    setItem: vi.fn((key: string, value: string) => storage.set(key, value)),
    removeItem: (key: string) => storage.delete(key)
  }
  vi.stubGlobal('sessionStorage', api)
  vi.stubGlobal('localStorage', api)
})
afterEach(() => { vi.unstubAllGlobals() })

it.each([
  ['patient', '/patient/', PatientPortalLayout],
  ['screener', '/imaging/', ImagingLayout]
] as const)('restores hidden assistant from %s settings without a patient record', (role, base, Layout) => {
  sessionStorage.setItem(BREAST_SESSION, JSON.stringify({ role, access_token: 'token' }))
  localStorage.setItem('breastcare.copilot.hidden', '1')
  const html = renderToStaticMarkup(<MemoryRouter initialEntries={[base + 'account']}>
    <Routes><Route path={base} element={<Layout />}>
      <Route path="*" element={<div>unexpected fallback</div>} />
    </Route></Routes>
  </MemoryRouter>)
  expect(html).toContain('role="switch" aria-checked="false"')
  expect(html).toContain('href="' + base + 'workspace"')
  expect(html).not.toContain('unexpected fallback')
})

it('aborts the active KB request and skips the rest of the batch', async () => {
  sessionStorage.setItem(BREAST_SESSION, JSON.stringify({ access_token: 'token' }))
  vi.stubGlobal('FileReader', class {
    result = 'data:text/plain;base64,YQ=='
    onload = () => {}
    readAsDataURL() { this.onload() }
  })
  const controller = new AbortController()
  const remove = vi.spyOn(controller.signal, 'removeEventListener')
  const fetchMock = vi.fn((_url, { signal }) => new Promise((_resolve, reject) => {
    signal.addEventListener('abort', () => reject(signal.reason))
    controller.abort()
  }))
  vi.stubGlobal('fetch', fetchMock)
  const result = await uploadKbFiles(['a.txt', 'b.txt'].map(name => new File(['a'], name)),
    { scope: 'public', tags: [], confirm_no_phi: true }, controller.signal)
  expect(result.success).toBe(0)
  expect(fetchMock).toHaveBeenCalledTimes(1)
  expect(fetchMock.mock.calls[0][1].signal.aborted).toBe(true)
  expect(remove).toHaveBeenCalledWith('abort', expect.any(Function))
})

it('only expires the matching session once on concurrent 401 responses', async () => {
  const expired = vi.fn()
  const target = Object.assign(new EventTarget(), { location: { pathname: '/patient/workspace' } })
  target.addEventListener('breastcare:unauthorized', expired)
  vi.stubGlobal('window', target)
  vi.stubGlobal('fetch', async () => Response.json({}, { status: 401 }))
  sessionStorage.setItem(BREAST_SESSION, JSON.stringify({ access_token: 'old' }))
  const stale = breastApi('/workflow/me')
  sessionStorage.setItem(BREAST_SESSION, JSON.stringify({ access_token: 'new' }))
  await expect(stale).rejects.toMatchObject({ status: 401 })
  expect(expired).not.toHaveBeenCalled()
  await Promise.allSettled([breastApi('/workflow/me'), breastApi('/workflow/me')])
  expect(expired).toHaveBeenCalledTimes(1)
  expect(sessionStorage.getItem(BREAST_SESSION)).toBeNull()
})

it('verifies the new bearer token without persisting an incomplete login', async () => {
  const fetchMock = vi.fn().mockResolvedValueOnce(Response.json({ access_token: 'new' }))
    .mockResolvedValueOnce(Response.json({}, { status: 503 }))
  vi.stubGlobal('fetch', fetchMock)
  await expect(authenticate({})).rejects.toMatchObject({ status: 503 })
  expect(fetchMock.mock.calls[1][1].headers.Authorization).toBe('Bearer new')
  expect(sessionStorage.setItem).not.toHaveBeenCalled()
})

it('skips ripple creation for reduced motion', () => {
  vi.stubGlobal('window', { matchMedia: (query: string) => ({ matches: query === '(prefers-reduced-motion: reduce)' }) })
  const closest = vi.fn()
  rippleAt({ target: { closest } } as unknown as Parameters<typeof rippleAt>[0])
  expect(closest).not.toHaveBeenCalled()
})

it.each(['{}', 'null', 'invalid', '["valid",42,null]'])('handles favorites %s', raw => {
  localStorage.setItem('breastcare.article-favorites', raw)
  expect(readArticleFavorites()).toEqual(raw.startsWith('[') ? ['valid'] : [])
})
