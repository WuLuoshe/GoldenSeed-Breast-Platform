import { useState } from 'react'
import type { ComponentType } from 'react'
import { Heart, Stethoscope } from '@phosphor-icons/react'
import type { LoginAudience } from '../services/demoAdapter'

type IllustrationCopy = {
  readonly src: string
  readonly width: number
  readonly height: number
  readonly alt: string
  readonly caption: string
  readonly icon: ComponentType<{ size?: number; 'aria-hidden'?: boolean }>
}

// 两张插画为本项目原创生成（同一渲染风格、同一光影与蓝白配色），
// 背景已压成与 .auth-brand-panel 相同的 #f0f6ff，因此边缘与面板融为一体。
const COPY: Record<LoginAudience, IllustrationCopy> = {
  staff: {
    src: '/assets/login-doctor.jpg',
    width: 900,
    height: 985,
    alt: '微笑的医生角色插画：白大褂与听诊器。虚构形象，非真实人物照片。',
    caption: '医生与医学影像工作人员 · 虚构角色插画',
    icon: Stethoscope
  },
  patient: {
    src: '/assets/login-patient.jpg',
    width: 900,
    height: 822,
    alt: '微笑的就诊者角色插画：日常着装，轻松友好。虚构形象，非真实人物照片。',
    caption: '患者与家属 · 虚构角色插画',
    icon: Heart
  }
}

// 角色化登录左侧视觉（FE-05）。这里只负责展示：认证逻辑、表单字段、
// 校验、身份判断与跳转全部留在 Login.tsx，一行都没有搬进来。
export default function AuthRoleIllustration({ audience }: { audience: LoginAudience }) {
  const [failed, setFailed] = useState(false)
  const copy = COPY[audience]
  const Icon = copy.icon
  return (
    <figure className="auth-role-illustration">
      {failed ? (
        <div className="auth-role-fallback" role="img" aria-label={copy.alt}>
          <Icon size={34} aria-hidden={true} />
          <span>角色插画暂不可用</span>
        </div>
      ) : (
        <img
          src={copy.src}
          alt={copy.alt}
          width={copy.width}
          height={copy.height}
          onError={() => setFailed(true)}
        />
      )}
      <figcaption>{copy.caption}</figcaption>
    </figure>
  )
}
