import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter, Outlet, Route, Routes } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import { ReportReader } from '../src/layouts/PatientLayout'
import WorkflowLayout from '../src/layouts/WorkflowLayout'
import { workflowTabs } from '../src/layouts/workflowConfig'
import Ocr, { OcrError } from '../src/pages/doctor/Ocr'
import Reports from '../src/pages/doctor/Reports'
import { mockDemoSession } from '../src/services/mockDemoData'

afterEach(() => { vi.unstubAllGlobals() })

const patient = mockDemoSession({ role: 'patient' })
function layout(base: string, path: string, session = patient) {
  vi.stubGlobal('sessionStorage', { getItem: (key: string) =>
    key.endsWith('session') ? JSON.stringify(session) : null })
  return renderToStaticMarkup(
    <MemoryRouter initialEntries={[base + path]}>
      <Routes>
        <Route element={<WorkflowLayout base={base} navigation={workflowTabs} />}>
          <Route path="*" element={<div>访问成功</div>} />
        </Route>
      </Routes>
    </MemoryRouter>
  )
}

it('本地会话持续提示保存位置，患者仅能进入自己的工作台和档案', () => {
  const html = layout('/patient/', 'patient/' + patient.patient_id + '/reports')
  expect(html).toContain('本地模拟演示数据，未连接后端')
  expect(html).toContain('未保存到服务器')
  expect(html).toContain('访问成功')
  expect(html).not.toContain('患者欢迎区')
  for (const denied of [
    layout('/doctor/', 'workspace'), layout('/imaging/', 'workspace'),
    layout('/patient/', 'patient/' + patient.patient_id + '/ocr'),
    layout('/patient/', 'patient/other/profile'), layout('/patient/', 'patients'),
    layout('/doctor/', 'workspace', mockDemoSession({ role: 'screener' }))
  ]) {
    expect(denied).toContain('无权限')
    expect(denied).not.toContain('访问成功')
  }
  expect(layout('/doctor/', 'workspace', mockDemoSession({ role: 'clinician' }))).toContain('访问成功')
})

it('重新选择、移除、切换患者和卸载时取消读取，丢弃迟到回调', () => {
  const reads: Reader[] = []
  class Reader {
    constructor() { reads.push(this) }
    abort = vi.fn()
    readAsDataURL = vi.fn()
    result = 'data:test;base64,QQ=='
    onload = vi.fn()
    onerror = vi.fn()
  }
  vi.stubGlobal('FileReader', Reader)
  const reader = new ReportReader()
  const finish = vi.fn()
  const file = { name: 'report.pdf', type: 'application/pdf' } as File
  reader.bind('a')
  reader.read('a', file, finish)
  reader.read('a', file, finish)
  reader.cancel()
  reader.read('a', file, finish)
  reader.bind('b')
  reader.read('b', file, finish)
  reader.cancel()
  for (const read of reads) {
    expect(read.abort).toHaveBeenCalledOnce()
    read.onload()
    read.onerror()
  }
  expect(finish).not.toHaveBeenCalled()
  reader.read('b', file, finish)
  reads[4].onload()
  expect(finish).toHaveBeenCalledWith({ filename: file.name, mime: file.type, content: 'QQ==' })
})

function page(element: React.ReactElement, role: string) {
  const context = { session: { role }, reading: true, events: [], eventCard: vi.fn(),
    eventForm: (_kind: string, _title: string, children: React.ReactNode) => children }
  return renderToStaticMarkup(<MemoryRouter><Routes>
    <Route element={<Outlet context={context} />}><Route index element={element} /></Route>
  </Routes></MemoryRouter>)
}

it('资料读取显示移除操作，报告文字解析仅向医务人员开放', () => {
  const reports = page(<Reports />, 'patient')
  expect(reports).toContain('正在读取文件')
  expect(reports).toContain('移除文件')
  expect(page(<Ocr />, 'patient')).toContain('无权限')
  const html = page(<Ocr />, 'clinician')
  expect(html).toContain('填入示例文本')
  expect(html).toContain('不会上传图片识别')
  expect(renderToStaticMarkup(<OcrError error="解析失败" />)).toContain('role="alert" class="pt-error"')
})
