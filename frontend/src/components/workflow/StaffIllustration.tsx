import { useId } from 'react'
import type { Icon } from '@phosphor-icons/react'

// A decorative stack of case files or glass slides. It never represents a result.
export default function StaffIllustration({ symbol: Symbol, slides = false }: {
  symbol: Icon
  slides?: boolean
}) {
  const id = useId()
  return (
    <svg className="staff-art" aria-hidden="true" focusable="false" viewBox="0 0 168 100">
      <defs>
        <linearGradient id={id} x2=".75" y2="1">
          <stop stopColor="#fff" />
          <stop offset="1" stopColor="var(--staff-light)" />
        </linearGradient>
        <linearGradient id={id+'base'} x2=".8" y2="1">
          <stop stopColor="var(--staff-secondary)" />
          <stop offset="1" stopColor="var(--staff-ink)" />
        </linearGradient>
      </defs>
      <ellipse cx="84" cy="52" rx="78" ry="28" transform="rotate(-18 84 52)" stroke="white" fill="none" />
      <circle cx="22" cy="32" r="4" fill="white" />
      <circle cx="142" cy="64" r="4" fill="var(--staff-secondary)" />
      <g className="staff-layers">
        {slides ? <>
          {[20, 10, 0].map(offset =>
            <g key={offset} transform={'translate(0 '+offset+')'}>
              <path d="M29 39L77 10Q83 6 90 10L139 39Q145 43 139 47L90 75Q84 79 77 75L29 47Q22 43 29 39"
                fill={offset ? 'url(#'+id+'base)' : 'url(#'+id+')'} stroke="#fff" opacity={offset ? .76 : 1} />
            </g>)}
          <Symbol x="63" y="21" size={42} weight="duotone" />
        </> : <>
          <rect x="55" y="16" width="70" height="74" rx="13" transform="rotate(10 90 53)" fill={'url(#'+id+'base)'} />
          <g transform="rotate(-9 80 48)">
            <rect x="42" y="10" width="73" height="76" rx="12" fill={'url(#'+id+')'} stroke="white" strokeWidth="2"/>
            <rect x="61" y="6" width="35" height="10" rx="5" fill="var(--staff-ink)"/>
            <Symbol x="54" y="25" size={49} weight="duotone" />
          </g>
          <circle cx="119" cy="73" r="16" fill="#219d9a" stroke="#eaffff" strokeWidth="2"/>
          <path d="M111 73H127M119 65V81" stroke="white" strokeWidth="5" strokeLinecap="round" />
        </>}
      </g>
    </svg>
  )
}
