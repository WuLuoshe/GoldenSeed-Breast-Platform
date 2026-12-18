import { expect, it } from 'vitest'
import { adjacentDirectory, swipeDirection } from '../src/hooks/useDirectorySwipe'
import { doctorTabs, patientTabs } from '../src/layouts/workflowConfig'

it('只接受明确的短时纵向手势', () => {
  expect(swipeDirection(10,-90,200)).toBe(1)
  expect(swipeDirection(10,90,200)).toBe(-1)
  for (const [x,y,t] of [[60,90,200],[0,79,200],[0,100,701],[0,100,59]]) expect(swipeDirection(x,y,t)).toBe(0)
})
it('使用角色配置顺序并在两端停止，不从未知页面跳转', () => {
  for (const tabs of [doctorTabs,patientTabs]) {
    const entries=tabs.map(t=>({path:t.path,href:'/'+t.path}))
    expect(adjacentDirectory(entries,entries[0].path,-1)).toBeUndefined()
    expect(adjacentDirectory(entries,entries.at(-1)!.path,1)).toBeUndefined()
    expect(adjacentDirectory(entries,'unknown',1)).toBeUndefined()
    entries.forEach((entry,i)=>expect(adjacentDirectory(entries,entry.path,1)).toBe(entries[i+1]?.href))
  }
})
