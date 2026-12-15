import { createElement } from 'react'
import type { ComponentProps } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import DoctorHome from '../src/components/doctor/DoctorHome'
import DoctorTaskPanel from '../src/components/doctor/home/DoctorTaskPanel'
import { doctorDemoTasks } from '../src/data/doctorHomeDemo'
import {
  advanceTask, canRedo, canUndo, computeSummary, countByKind, describeEntry,
  initialHistory, nextRedoEntry, nextUndoEntry, redoStep, resetAsTransaction,
  statusOf, undoStep, visibleTasks
} from '../src/services/doctorHomeModel'
import type { TaskFilter, TaskHistory } from '../src/services/doctorHomeModel'

const all: TaskFilter = { kind: 'all', status: 'all' }
function renderPanel(history: TaskHistory, filter: TaskFilter = all) {
  const props: ComponentProps<typeof DoctorTaskPanel> & { resetAvailable: boolean } = {
    tasks: visibleTasks(doctorDemoTasks, history.statuses, filter), statuses: history.statuses,
    filter, kindCounts: countByKind(), totalCount: doctorDemoTasks.length,
    undoneCount: computeSummary(doctorDemoTasks, history.statuses).total, announcement: '',
    undoAvailable: canUndo(history), redoAvailable: canRedo(history),
    resetAvailable: doctorDemoTasks.some(task => statusOf(task.id, history.statuses) !== task.initialStatus),
    undoDescription: describeEntry(nextUndoEntry(history)), redoDescription: describeEntry(nextRedoEntry(history)),
    onKindFilter: () => {}, onStatusFilter: () => {}, onAdvance: () => {},
    onUndo: () => {}, onRedo: () => {}, onReset: () => {}, onClearFilters: () => {}, panelRef: null
  }
  return renderToStaticMarkup(createElement(DoctorTaskPanel, props))
}
function button(html: string, text: string) {
  const found = html.match(/<button\b[^>]*>[\s\S]*?<\/button>/g)?.find(tag => tag.includes(text))
  expect(found, `必须保留「${text}」按钮`).toBeDefined()
  return found!
}
function completedHistory() {
  let history = initialHistory()
  for (const task of doctorDemoTasks) {
    while (statusOf(task.id, history.statuses) !== 'done') history = advanceTask(history, task.id)!
  }
  return history
}

describe('恢复演示数据与撤销入口不依赖筛选结果', () => {
  it('实际首页初始状态保留恢复按钮并禁用', () => {
    const html = renderToStaticMarkup(createElement(MemoryRouter, null, createElement(DoctorHome)))
    expect(button(html, '恢复演示数据')).toContain('disabled=""')
    expect(button(html, '撤销上一步')).toContain('disabled=""')
  })

  it.each([
    { kind: 'all', status: 'all' },
    { kind: 'all', status: 'pending' },
    { kind: 'screening', status: 'done' }
  ] as TaskFilter[])('全部完成，筛选 $kind/$status 时恢复与撤销均保留且可用', filter => {
    const html = renderPanel(completedHistory(), filter)
    expect(button(html, '恢复演示数据')).not.toContain('disabled=""')
    expect(button(html, '撤销上一步')).not.toContain('disabled=""')
    expect(html.match(/>恢复演示数据<|恢复演示数据<\/button>/g)).toHaveLength(1)
  })

  it('可撤销操作即使被筛选完全排除，恢复与撤销仍可用', () => {
    const history = advanceTask(initialHistory(), 'T01')!
    const html = renderPanel(history, { kind: 'screening', status: 'done' })
    expect(button(html, '恢复演示数据')).not.toContain('disabled=""')
    expect(button(html, '撤销上一步')).not.toContain('disabled=""')
  })

  it('撤销至初始状态后，恢复与撤销禁用，重做可用', () => {
    const history = undoStep(advanceTask(initialHistory(), 'T01')!)!
    const html = renderPanel(history)
    expect(history.statuses).toEqual(initialHistory().statuses)
    expect(button(html, '恢复演示数据')).toContain('disabled=""')
    expect(button(html, '撤销上一步')).toContain('disabled=""')
    expect(button(html, '重做上一步')).not.toContain('disabled=""')
    expect(undoStep(history)).toBeNull()
  })

  it('14项批量恢复后恢复按钮禁用，但撤销可用且一次还原整批', () => {
    const completed = completedHistory()
    const reset = resetAsTransaction(completed)!
    expect(nextUndoEntry(reset)?.changes).toHaveLength(14)
    expect(button(renderPanel(reset), '恢复演示数据')).toContain('disabled=""')
    expect(button(renderPanel(reset), '撤销上一步')).not.toContain('disabled=""')
    expect(resetAsTransaction(reset)).toBeNull()
    const undone = undoStep(reset)!
    expect(undone.statuses).toEqual(completed.statuses)
    expect(button(renderPanel(undone), '恢复演示数据')).not.toContain('disabled=""')
    expect(redoStep(undone)?.statuses).toEqual(initialHistory().statuses)
  })

  it('新操作清空重做并立即同步按钮状态', () => {
    const undone = undoStep(advanceTask(initialHistory(), 'T01')!)!
    const changed = advanceTask(undone, 'T05')!
    expect(button(renderPanel(changed), '重做上一步')).toContain('disabled=""')
    expect(button(renderPanel(changed), '撤销上一步')).not.toContain('disabled=""')
    expect(button(renderPanel(changed), '恢复演示数据')).not.toContain('disabled=""')
  })
})
