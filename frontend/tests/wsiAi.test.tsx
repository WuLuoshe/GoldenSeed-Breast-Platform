import type { ComponentProps } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import { checkWsiResponse, wsiErrorMessage } from '../src/services/breastApi'
import { AiPanel } from '../src/pages/WsiWorkspace'

vi.mock('openseadragon', () => ({ default: vi.fn() }))

type Props = ComponentProps<typeof AiPanel>
const candidate = { rank: 1, score: 2, x: 12, y: 34, width: 20, height: 20 }
const result = {
  width: 400, height: 300, coordinate_level: 0 as const, heatmap_url: '/v1/wsi/ai/heatmaps/test.jpg',
  low_fp: [], quick: [candidate], expanded: [candidate, { ...candidate, rank: 2 }]
}

function render(state: Partial<Props['ai']>, dataset: Props['slide']['dataset'] = 'CAMELYON', extension = '.tif', locked = false) {
  const ai: Props['ai'] = {
    available: true, healthStatus: 'ok', recheck: vi.fn(), busy: false, message: '', run: vi.fn(), result: undefined,
    mode: 'low_fp', setMode: vi.fn(), selected: undefined, select: vi.fn(),
    showHeat: false, setShowHeat: vi.fn(), heat: '', setHeat: vi.fn(),
    heatError: '', healthError: '', opacity: 0.45, setOpacity: vi.fn(), ...state
  }
  const adopt = vi.fn()
  const html = renderToStaticMarkup(<AiPanel ai={ai} slide={{ id: 'public', name: 'a', dataset, extension }}
    ready locked={locked} locate={vi.fn()} adopt={adopt}/>)
  expect(adopt).not.toHaveBeenCalled()
  expect(html).toContain('class="wsi-ai"')
  expect(html).not.toContain('wsi-marks')
  expect(html).toContain('须由医生复核确认')
  return html
}

describe('WSI AI panel', () => {
  it('keeps manual reading available when offline and supports recheck', () => {
    const html = render({ available: false, healthStatus: 'unavailable' })
    expect(html).toContain('可继续人工阅片与框选')
    expect(html).toContain('重新检查')
    expect(html).toContain('disabled')
    const disabledHtml = render({ available: false, healthStatus: 'disabled' })
    expect(disabledHtml).toContain('AI 服务未启用')
    expect(disabledHtml).not.toContain('重新检查')
  })

  it('disables run button while locked', () => {
    const html = render({}, 'CAMELYON', '.tif', true)
    expect(html).toContain('disabled')
  })

  it('disables unsupported datasets and extensions', () => {
    for (const html of [render({}, 'ACROBAT'), render({}, 'BCNB'), render({}, 'CAMELYON', '.tiff')]) {
      expect(html).toContain('仅支持 CAMELYON')
      expect(html).toContain('disabled')
    }
  })

  it('shows progress without a second submit', () => {
    const html = render({ busy: true, message: 'scoring · 1 / 3' })
    expect(html).toContain('scoring · 1 / 3')
    expect(html).toContain('disabled')
  })

  it('distinguishes empty low_fp from missing calibration', () => {
    expect(render({ result })).toContain('暂无达到阈值的疑似区域')
    expect(render({ result: { ...result, low_fp: null } })).toContain('未提供低误报校准结果')
    expect(render({ result })).not.toContain('采纳为人工标注')
  })

  it('separates candidate modes and shows opacity only for an enabled overlay', () => {
    const quick = render({ result, mode: 'quick', selected: candidate })
    expect(quick).toContain('aria-pressed="true"')
    expect(quick).toContain('定位 #1 · 12, 34')
    expect(quick).not.toContain('透明度')
    const expanded = render({ result, mode: 'expanded', showHeat: true })
    expect(expanded.match(/采纳为人工标注/g)).toHaveLength(2)
    expect(expanded).toContain('透明度')
  })
})

describe('WSI 请求错误', () => {
  it.each([
    [401, '', '登录已过期'], [403, '', '无权限'], [404, '', '切片不存在'],
    [422, '', '参数或切片格式不支持'], [503, '', '服务暂不可用'],
    [503, 'WSI_READER_UNAVAILABLE', 'OpenSlide'], [404, 'GENBIO_NOT_FOUND', 'AI 任务'],
    [422, 'GENBIO_UNSUPPORTED_SLIDE', 'AI 暂不支持'], [503, 'GENBIO_UNAVAILABLE', 'AI 服务']
  ] as const)('解析 HTTP %s 和 %s', async (status, code, label) => {
    const response = new Response(code ? JSON.stringify({ detail: { code } }) : 'non-json', { status })
    await expect(checkWsiResponse(response)).rejects.toThrow(label)
  })

  it('主动取消时不提示网络故障，热力图展示具体原因', () => {
    expect(wsiErrorMessage(new DOMException('', 'AbortError'))).toBe('')
    expect(wsiErrorMessage(new TypeError('fetch failed'))).toContain('网络连接失败')
    expect(render({ showHeat: true, result, heatError: '无权限' })).toContain('热力图加载失败，无权限')
    expect(render({ available: false, healthError: '登录已过期' })).toContain('登录已过期')
  })
})
