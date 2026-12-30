import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it } from 'vitest'
import { SpecialtyPanel } from '../src/components/agent/PreferencesPanel'

it('shows the active role only and links to approved references', () => {
  const status = { enabled: true, backend: 'sqlite', readable_banks: [], writable_banks: [],
    specialty: { role: 'clinician', title: '乳腺肿瘤多学科复核助手', description: '核对证据',
      practices: [{ title: '标志物', guidance: '核对 HER2 记录', source: 'https://www.cancer.gov/types/breast/diagnosis' },
        { title: '标本', guidance: '对照日期', source: 'https://example.org/' }] } }
  const html = renderToStaticMarkup(<SpecialtyPanel role="clinician" status={status}/>)
  expect(html).toContain('核对 HER2 记录')
  expect(html).toContain('https://www.cancer.gov/')
  expect(html).not.toContain('example.org')
  expect(renderToStaticMarkup(<SpecialtyPanel role="patient" status={status}/>)).toBe('')
  expect(renderToStaticMarkup(<SpecialtyPanel role="clinician" status={{ ...status, enabled: false }}/>)).toBe('')
})
