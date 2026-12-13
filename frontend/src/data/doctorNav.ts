import { Bell, Cube, FileImage, GearSix, Heartbeat, House, Scan, Users } from '@phosphor-icons/react'
import type { Icon } from '@phosphor-icons/react'
import { doctorModuleLabel, DOCTOR_HOME_LABEL } from './doctorNavMeta'
import type { DoctorNavKey } from './doctorNavMeta'

// 八个一级导航的分组、图标与状态。名称取自 doctorNavMeta，保证与页面标题一致。
// 患者中心自第三批、检查与诊断评估自第四批开放为真实路由；其余五个模块仍为规划中占位。
// 本阶段不设二级导航（总控决议 R10）。

export type DoctorNavItem = {
  key: DoctorNavKey
  label: string
  icon: Icon
  status: 'open' | 'planned'
}

export type DoctorNavGroup = {
  id: string
  label: string
  items: DoctorNavItem[]
  pinnedBottom?: boolean
}

export const doctorNavGroups: DoctorNavGroup[] = [
  {
    id: 'workspace',
    label: '工作区',
    items: [
      { key: 'home', label: DOCTOR_HOME_LABEL, icon: House, status: 'open' },
      { key: 'patients', label: doctorModuleLabel('patients'), icon: Users, status: 'open' }
    ]
  },
  {
    id: 'lifecycle',
    label: '全周期业务',
    items: [
      { key: 'screening', label: doctorModuleLabel('screening'), icon: Scan, status: 'open' },
      { key: 'diagnosis', label: doctorModuleLabel('diagnosis'), icon: Cube, status: 'planned' },
      { key: 'rehabilitation', label: doctorModuleLabel('rehabilitation'), icon: Heartbeat, status: 'planned' }
    ]
  },
  {
    id: 'collaboration',
    label: '协作',
    items: [
      { key: 'imaging-reports', label: doctorModuleLabel('imaging-reports'), icon: FileImage, status: 'planned' },
      { key: 'messages', label: doctorModuleLabel('messages'), icon: Bell, status: 'planned' }
    ]
  },
  {
    id: 'system',
    label: '系统',
    pinnedBottom: true,
    items: [{ key: 'settings', label: doctorModuleLabel('settings'), icon: GearSix, status: 'planned' }]
  }
]
