import { Link } from 'react-router-dom'
import { FirstAid } from '@phosphor-icons/react'
export default function Brand({ compact = false }: { compact?: boolean }) {
  return <Link className="brand" to="/" aria-label="乳腺智护，返回首页"><span className="brand-mark"><FirstAid size={28} weight="bold" /></span><span><strong>乳腺智护</strong>{!compact && <small>BREASTCARE INTELLIGENCE</small>}</span></Link>
}

