import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it } from 'vitest'
import HomeBackdrop from '../src/components/home/HomeBackdrop'

it('renders a non-interactive decorative backdrop canvas', () => {
  const html = renderToStaticMarkup(<HomeBackdrop/>)
  expect(html).toContain('class="home-backdrop"')
  expect(html).toContain('aria-hidden="true"')
  expect(html).not.toContain('tabindex')
})
