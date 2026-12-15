import { describe, expect, it } from 'vitest'
import { navigation } from '../src/data/content'
import {
  BOTTOM_THRESHOLD,
  HIGHLIGHT_LINE_OFFSET,
  isAtBottom,
  pickCurrentSectionId,
  sectionIds
} from '../src/services/portalNavModel'
import type { SectionBox, ScrollMetrics } from '../src/services/portalNavModel'

// 区块位置取自 1440×900 下首页的实测值；html 的 scroll-padding-top 为头部高度 + 16px。
const SECTIONS: readonly SectionBox[] = [
  { id: 'overview', top: 85 },
  { id: 'care', top: 779 },
  { id: 'technology', top: 1691 },
  { id: 'research', top: 2475 },
  { id: 'about', top: 2927 }
]

const DESKTOP_HEADER = 85
const MOBILE_HEADER = 69
const ANCHOR_GAP = 16
const DOCUMENT_HEIGHT = 3800
const VIEWPORT_HEIGHT = 900

function metrics(scrollY: number, headerHeight = DESKTOP_HEADER): ScrollMetrics {
  return { scrollY, viewportHeight: VIEWPORT_HEIGHT, documentHeight: DOCUMENT_HEIGHT, headerHeight }
}

/** 锚点跳转停稳后的 scrollY：区块顶部贴到 scroll-padding-top 之下。 */
function anchoredScrollY(id: string, headerHeight = DESKTOP_HEADER): number {
  const section = SECTIONS.find(item => item.id === id)
  if (!section) throw new Error(`缺少区块 ${id}`)
  return Math.max(0, section.top - (headerHeight + ANCHOR_GAP))
}

function pick(scrollY: number, headerHeight = DESKTOP_HEADER): string | null {
  return pickCurrentSectionId(SECTIONS, metrics(scrollY, headerHeight))
}

describe('导航栏目与判定用的区块标识一致', () => {
  it('sectionIds 与顶部导航的 id 完全同序', () => {
    expect(sectionIds).toEqual(navigation.map(item => item.id))
    expect(sectionIds).toEqual(['overview', 'care', 'technology', 'research', 'about'])
  })

  it('判定线余量比锚点余量至少宽 24px，容得下字体加载造成的位置漂移', () => {
    expect(HIGHLIGHT_LINE_OFFSET - ANCHOR_GAP).toBeGreaterThanOrEqual(24)
  })

  // 中文字体在挂载后才就绪，区块位置会整体漂移；余量必须容得下这种漂移，
  // 否则锚点落点只差十几像素就会把高亮判给上一个栏目（实测复现过）。
  it('区块位置整体漂移 ±12px 时，锚点落点的高亮仍然正确', () => {
    for (const drift of [-12, -6, 0, 6, 12]) {
      const shifted = SECTIONS.map(section => ({ id: section.id, top: section.top + drift }))
      for (const section of shifted) {
        const scrollY = Math.max(0, section.top - (DESKTOP_HEADER + ANCHOR_GAP))
        expect(pickCurrentSectionId(shifted, metrics(scrollY)), `drift ${drift} / ${section.id}`).toBe(section.id)
      }
    }
  })
})

describe('当前栏目判定', () => {
  it('页面顶部高亮平台概览', () => {
    expect(pick(0)).toBe('overview')
  })

  // 回归：旧实现用 IntersectionObserver 取最大 intersectionRatio，
  // 平滑滚动停稳后不再触发回调，高亮会整整滞后一个栏目。
  it('锚点跳转停稳后，每个栏目高亮的都是自己', () => {
    for (const section of SECTIONS) {
      expect(pick(anchoredScrollY(section.id))).toBe(section.id)
    }
  })

  // 回归：旧实现在 scrollY 2600 处把高亮判给了「关于我们」，整段跳过「科研创新」。
  it('手动滚动到科研创新区间时不会跳过该栏目', () => {
    expect(pick(2600)).toBe('research')
    expect(pick(2500)).toBe('research')
    // 科研创新区块为 2475–2927；判定线越过 2927 才切换到「关于我们」。
    const switchToAbout = 2927 - DESKTOP_HEADER - HIGHLIGHT_LINE_OFFSET
    expect(pick(2700)).toBe('research')
    expect(pick(switchToAbout - 1)).toBe('research')
    expect(pick(switchToAbout)).toBe('about')
  })

  it('手动滚动逐段推进，高亮按导航顺序切换', () => {
    expect(pick(300)).toBe('overview')
    expect(pick(900)).toBe('care')
    expect(pick(1800)).toBe('technology')
    expect(pick(2600)).toBe('research')
  })

  it('区块顶部到达判定线即切换，差 1px 仍属上一个栏目', () => {
    // 判定规则是 section.top <= scrollY + headerHeight + HIGHLIGHT_LINE_OFFSET。
    const switchAt = 779 - DESKTOP_HEADER - HIGHLIGHT_LINE_OFFSET
    expect(pick(switchAt - 1)).toBe('overview')
    expect(pick(switchAt)).toBe('care')
  })

  // 收尾区块没有 id，不做底部特例的话滚到底会停在过时的高亮上。
  it('滚动到文档底部时高亮最后一个栏目', () => {
    const maxScroll = DOCUMENT_HEIGHT - VIEWPORT_HEIGHT
    expect(pick(maxScroll)).toBe('about')
    expect(isAtBottom(metrics(maxScroll))).toBe(true)
  })

  it('底部判定留有阈值余量，差一点到底时仍按位置判定', () => {
    const notBottom = DOCUMENT_HEIGHT - VIEWPORT_HEIGHT - BOTTOM_THRESHOLD - 1
    expect(isAtBottom(metrics(notBottom))).toBe(false)
  })

  it('判定线之上没有任何区块时回到第一个栏目', () => {
    const late: readonly SectionBox[] = [
      { id: 'care', top: 900 },
      { id: 'technology', top: 1800 }
    ]
    expect(pickCurrentSectionId(late, metrics(0))).toBe('care')
  })

  it('传入顺序被打乱时结果不变', () => {
    const shuffled = [SECTIONS[3], SECTIONS[0], SECTIONS[4], SECTIONS[1], SECTIONS[2]]
    for (const scrollY of [0, 900, 1800, 2600, DOCUMENT_HEIGHT - VIEWPORT_HEIGHT]) {
      expect(pickCurrentSectionId(shuffled, metrics(scrollY))).toBe(pick(scrollY))
    }
  })

  it('未知区块标识被忽略，不影响判定', () => {
    const withUnknown = [...SECTIONS, { id: 'closing', top: 3400 }, { id: 'main-content', top: 0 }]
    expect(pickCurrentSectionId(withUnknown, metrics(2600))).toBe('research')
    expect(pickCurrentSectionId(withUnknown, metrics(DOCUMENT_HEIGHT - VIEWPORT_HEIGHT))).toBe('about')
  })

  it('没有任何已知区块时返回 null，由调用方保持原状', () => {
    expect(pickCurrentSectionId([], metrics(500))).toBeNull()
    expect(pickCurrentSectionId([{ id: 'closing', top: 0 }], metrics(500))).toBeNull()
  })

  it('移动端头部更矮时，锚点落点仍然高亮自己', () => {
    for (const section of SECTIONS) {
      const scrollY = anchoredScrollY(section.id, MOBILE_HEADER)
      expect(pickCurrentSectionId(SECTIONS, metrics(scrollY, MOBILE_HEADER))).toBe(section.id)
    }
  })

  it('高亮随滚动单调前进，不会来回跳', () => {
    const order = [...sectionIds]
    let lastIndex = -1
    for (let scrollY = 0; scrollY <= DOCUMENT_HEIGHT - VIEWPORT_HEIGHT; scrollY += 25) {
      const id = pick(scrollY)
      expect(id).not.toBeNull()
      const index = order.indexOf(id as string)
      expect(index).toBeGreaterThanOrEqual(lastIndex)
      lastIndex = index
    }
  })
})
