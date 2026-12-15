// 公共门户顶部导航的「当前栏目」判定（FE-01）。
//
// 这里是纯函数：不读 DOM、不依赖 React，因此可以被 Vitest 在 node 环境直接测试。
// 组件只负责测量区块位置、监听滚动与把结果写回 state，判定规则全部集中在这里，
// 这样高亮才是可预测的：同一个滚动位置永远得到同一个栏目。

import { navigation } from '../data/content'

/** 参与高亮判定的栏目 id，顺序与顶部导航一致。 */
export const sectionIds: readonly string[] = navigation.map(item => item.id)

/**
 * 判定线相对粘性头部底边再往下的余量。
 * 没有这段余量时，下一个区块刚露出头部就会抢走高亮，滚动过程中会来回跳。
 *
 * 必须明显大于 html 的 scroll-padding-top 余量（16px）：锚点跳转停稳后目标区块顶部
 * 只比判定线高出「本余量 - 16px」，余量太窄时字体加载或 1px 取整就能把高亮判给上一个栏目。
 */
export const HIGHLIGHT_LINE_OFFSET = 48

/** 距文档底部多少像素内视为「已经滚到底」，此时高亮最后一个栏目。 */
export const BOTTOM_THRESHOLD = 2

export type SectionBox = {
  readonly id: string
  /** 区块顶部到文档起点的距离，不是到视口顶部的距离。 */
  readonly top: number
}

export type ScrollMetrics = {
  readonly scrollY: number
  readonly viewportHeight: number
  readonly documentHeight: number
  readonly headerHeight: number
}

export function isAtBottom(metrics: ScrollMetrics): boolean {
  return metrics.scrollY + metrics.viewportHeight >= metrics.documentHeight - BOTTOM_THRESHOLD
}

/**
 * 返回当前应高亮的栏目 id；没有任何已知区块时返回 null（调用方保持原状）。
 *
 * 规则按优先级：
 * 1. 已经滚到文档底部 → 最后一个栏目。收尾区块没有 id，不做这一步的话滚到底会停在过时的高亮上。
 * 2. 否则取「顶部已越过判定线的最后一个区块」。判定线 = scrollY + 头部高度 + 余量。
 * 3. 判定线之上一个区块都没有（例如页面顶部）→ 第一个栏目。
 *
 * 传入顺序不影响结果：一律按导航顺序重新排列后再判定。
 */
export function pickCurrentSectionId(
  sections: readonly SectionBox[],
  metrics: ScrollMetrics,
  order: readonly string[] = sectionIds
): string | null {
  const byId = new Map<string, SectionBox>()
  for (const section of sections) byId.set(section.id, section)
  const ordered: SectionBox[] = []
  for (const id of order) {
    const section = byId.get(id)
    if (section) ordered.push(section)
  }
  if (ordered.length === 0) return null
  if (isAtBottom(metrics)) return ordered[ordered.length - 1].id

  const line = metrics.scrollY + metrics.headerHeight + HIGHLIGHT_LINE_OFFSET
  let current = ordered[0].id
  for (const section of ordered) {
    if (section.top <= line) current = section.id
  }
  return current
}
