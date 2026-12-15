# 乳腺智护

<!-- impeccable:product-schema 1 -->

## Platform
web

## Stack
用户于 2026-11-05 确认 React + TypeScript + Vite。原仓库 frontend 只有 .gitkeep，无既有前端栈。

## Users
大型医院乳腺肿瘤科医生、医学影像工作人员、患者；第一阶段也面向竞赛评审展示。

## Product Purpose
以医学为基础，以 AI 为驱动，连接乳腺癌筛查、辅助诊疗与康复管理。

## Capabilities and Constraints
第一阶段仅产品门户、详情介绍、工作人员/患者登录原型、三角色演示入口、工作台占位、患者资料确认及无权限状态。完整工作台在第二阶段。
不接入后端，不定义正式 API，不把模拟身份视为安全控制，不保存密码。不虚构模型成果、临床结论、指标、团队姓名。生命周期不是强制就诊顺序。

## Brand Commitments
高端医疗平台，医疗蓝与白色，左文右图的医学三维示意，轻动效，统一品牌与组件。

## Evidence on Hand
用户任务书及设计选项备份保存在 ../docs/。已检查用户指定 feature/v1-backend-security 分支，前端为空，后端已有代码但不纳入本次修改。医学模型来自 HRA / NIH 3D，采用明确授权并记录署名的教育素材，非患者影像。

## Accessibility & Inclusion
1440/1024/768/390px；键盘可操作，明确标签，WCAG AA 对比度，支持 reduced-motion。

## Workflow decision
图片生成服务失败后，用户明确授权跳过三张图片选稿，直接实现，再审核真实页面。该决定适用于本轮。
