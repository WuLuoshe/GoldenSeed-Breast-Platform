import { useState } from 'react'

type Hotspot = {
  id: string
  label: string
  desc: string
  left: string
  top: string
}

// 坐标已校准定稿，均为相对图片宽高的百分比。
export const anatomyHotspots: Hotspot[] = [
  { id: 'muscle', label: '胸大肌', desc: '覆盖在胸廓前部的肌肉', left: '63.1%', top: '21.1%' },
  { id: 'cancer', label: '乳腺癌', desc: '原发恶性肿瘤区域', left: '55.3%', top: '18.5%' },
  { id: 'ligament', label: '悬韧带', desc: '支撑乳房的结缔组织', left: '40.1%', top: '35.1%' },
  { id: 'duct', label: '输乳管', desc: '输送乳汁的管道', left: '30.7%', top: '54.2%' },
  { id: 'sinus', label: '输乳管窦', desc: '输乳管膨大处', left: '35.2%', top: '58.0%' },
  { id: 'lobule', label: '乳腺小叶', desc: '分泌乳汁的腺体结构', left: '46.3%', top: '76.6%' },
  { id: 'fat', label: '脂肪', desc: '包裹乳腺的脂肪组织', left: '58.6%', top: '92.5%' }
]

// 贴近左右边缘的热区，Tooltip 改为左/右对齐，避免在小屏溢出。
function alignOf(left: string) {
  const x = Number.parseFloat(left)
  if (x >= 70) return ' is-right'
  if (x <= 30) return ' is-left'
  return ''
}

export default function AnatomyHotspot() {
  const [openId, setOpenId] = useState<string | null>(null)

  return (
    <figure className="anatomy-figure">
      <div className="anatomy-canvas">
        <img
          src="/assets/breast-anatomy.jpg"
          width={2048}
          height={1152}
          alt="乳腺剖面解剖示意，标注胸大肌、乳腺癌、悬韧带、输乳管、输乳管窦、乳腺小叶与脂肪组织"
        />
        {anatomyHotspots.map((item) => {
          const open = openId === item.id
          return (
            <button
              key={item.id}
              type="button"
              className={
                'anatomy-hotspot' + (open ? ' is-open' : '') + alignOf(item.left)
              }
              style={{ left: item.left, top: item.top }}
              aria-label={`${item.label}：${item.desc}`}
              aria-expanded={open}
              aria-describedby={`hotspot-${item.id}`}
              onClick={() => setOpenId(open ? null : item.id)}
              onMouseEnter={() => setOpenId(item.id)}
              onMouseLeave={() =>
                setOpenId((current) => (current === item.id ? null : current))
              }
              onFocus={() => setOpenId(item.id)}
              onBlur={() =>
                setOpenId((current) => (current === item.id ? null : current))
              }
            >
              <span className="anatomy-hotspot-dot" aria-hidden="true" />
              <span
                className="anatomy-tooltip"
                id={`hotspot-${item.id}`}
                role="tooltip"
              >
                <strong>{item.label}</strong>
                <span>{item.desc}</span>
              </span>
            </button>
          )
        })}
      </div>
      <figcaption>
        乳腺解剖结构教育示意 · 悬浮或点击标记查看说明 · 非真实病例影像
      </figcaption>
    </figure>
  )
}
