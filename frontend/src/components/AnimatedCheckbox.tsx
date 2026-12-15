import type { ComponentProps } from 'react'
import '../styles/checkbox-motion.css'

export default function AnimatedCheckbox(props: Omit<ComponentProps<'input'>, 'type'>) {
  return <span className="animated-checkbox">
    <input {...props} type="checkbox" />
    <span className="animated-checkbox__box" aria-hidden="true">
      <svg viewBox="0 0 20 20" fill="none"><path d="m4 10 4 4 8-8" pathLength="1" /></svg>
    </span>
  </span>
}
