import { useState } from 'react'
import { Link } from 'react-router-dom'
import { FirstAid } from '@phosphor-icons/react'

export default function Brand({ compact = false }: { compact?: boolean }) {
  const [failed, setFailed] = useState(false)
  return (
    <Link className="brand" to="/" aria-label="MammoAxis · 乳衡智枢，返回首页">
      <span className="brand-mark">
        {failed
          ? <FirstAid size={28} weight="bold" aria-hidden="true"/>
          : <img className="brand-logo" src="/brand-logo.png" alt="" onError={() => setFailed(true)}/>}
      </span>
      <span><strong>乳衡智枢</strong>{!compact && <small>MammoAxis</small>}</span>
    </Link>
  )
}
