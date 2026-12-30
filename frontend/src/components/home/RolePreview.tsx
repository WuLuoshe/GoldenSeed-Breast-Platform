export default function RolePreview({ patient = false }: { patient?: boolean }) {
  return (
    <div className={`role-art ${patient ? 'role-phones' : 'role-desktop'}`}>
      {patient ? (
        <>
          <img loading="lazy" src="/assets/role-mobile-current.png" alt="患者端检查报告与随访入口预览" />
          <img loading="lazy" src="/assets/role-task-current.png" alt="患者端随访计划与症状反馈预览" />
        </>
      ) : (
        <img loading="lazy" src="/assets/role-desk-current.png" alt="医生工作台评估队列与检查复核预览" />
      )}
    </div>
  )
}
