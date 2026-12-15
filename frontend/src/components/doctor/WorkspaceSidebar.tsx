import { Link } from 'react-router-dom'
import { SidebarSimple } from '@phosphor-icons/react'
import { doctorNavGroups } from '../../data/doctorNav'
import { doctorNavPath } from '../../data/doctorNavMeta'
import type { DoctorNavKey } from '../../data/doctorNavMeta'

type Props = {
  activeKey: DoctorNavKey
  // rail：桌面/小桌面侧栏；drawer：移动抽屉（始终展开，无收起按钮）
  variant: 'rail' | 'drawer'
  collapsed?: boolean
  onToggleCollapsed?: () => void
  // 点击导航项之后触发（抽屉与覆盖层据此关闭）
  onNavigate?: () => void
}

export default function WorkspaceSidebar({ activeKey, variant, collapsed = false, onToggleCollapsed, onNavigate }: Props) {
  const compact = variant === 'rail' && collapsed
  const toggleLabel = collapsed ? '展开导航' : '收起导航'

  return (
    <div className={compact ? 'dw-sidebar-body is-collapsed' : 'dw-sidebar-body'}>
      <nav className="dw-nav" aria-label="医生工作台导航">
        {doctorNavGroups.map(group => {
          const headingId = `dw-nav-${variant}-${group.id}`
          return (
            <div key={group.id} className={group.pinnedBottom ? 'dw-nav-group is-bottom' : 'dw-nav-group'}>
              <p className="dw-nav-heading" id={headingId}>{group.label}</p>
              <ul aria-labelledby={headingId}>
                {group.items.map(item => {
                  const active = item.key === activeKey
                  const planned = item.status === 'planned'
                  const ItemIcon = item.icon
                  const tooltip = planned ? `${item.label}（规划中）` : item.label
                  return (
                    <li key={item.key}>
                      <Link
                        className="dw-nav-link"
                        to={doctorNavPath(item.key)}
                        aria-current={active ? 'page' : undefined}
                        data-tooltip={tooltip}
                        onClick={onNavigate}
                      >
                        <ItemIcon size={20} weight={active ? 'fill' : 'regular'} aria-hidden="true" />
                        <span className="dw-nav-label">{item.label}</span>
                        {planned && <span className="dw-nav-tag" aria-hidden="true">规划中</span>}
                        {planned && <span className="dw-sr-only">（规划中）</span>}
                      </Link>
                    </li>
                  )
                })}
              </ul>
            </div>
          )
        })}
      </nav>
      {variant === 'rail' && onToggleCollapsed && (
        <button
          type="button"
          className="dw-collapse-toggle"
          aria-expanded={!collapsed}
          data-tooltip={toggleLabel}
          onClick={onToggleCollapsed}
        >
          <SidebarSimple size={20} aria-hidden="true" />
          <span className="dw-nav-label">{toggleLabel}</span>
        </button>
      )}
    </div>
  )
}
