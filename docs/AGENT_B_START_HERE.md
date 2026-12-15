# Agent B：口腔智护 V1.0 第一阶段 UI 优化专项

用户由主Agent手动转交此工作区，不需要跨聊天通信。请只在以下独立Worktree工作：

`C:/Users/LoOUuKe/.codex/worktrees/oralcare-ui-agent-b/GoldenSeed-OralCancer-AI`

feature分支：`feature/v1-portal-ui-round2`。主Agent交接消息提供基线完整SHA；接手先用`git branch --show-current`、`git rev-parse HEAD`、`git status --short`确认一致且干净。不要在主工作区开发。

## 已完成与验证
第一阶段React/TypeScript/Vite前端及第二轮登录优化已包含在本地基线。16项测试、类型检查和生产构建通过。登录入口为`/login`，工作人员`/staff/login`，患者`/patient/login`。两类密码帮助、首次资料确认、邀请激活及六种跨角色提示已实际操作验证。

## 本轮只做公共门户
可改：Home.tsx、Details.tsx、Layout.tsx、MedicalVisual.tsx、data/content.ts，以及公共CSS、公共配图和署名。
重点：首屏能力为研发/概念状态；辅助文字及模型浮卡可读性；三业务配图辨识度；公共详情标题；四尺寸响应式；公共页面文案真实性。
所有通用“登录入口/进入系统/进入演示体验”链接统一`/login`，让用户明确选择工作人员或患者；明确指定角色的入口可保留对应登录路径。

不可改：App.tsx、Login.tsx、LoginEntry.tsx、DemoPages.tsx、AuthPageEffects.tsx、AuthSiteLayout.tsx、authRoutes.ts、SessionContext.tsx、demoAdapter.ts、data/demoProfile.ts、auth-round2.css、登录测试及后端。完整文件归属见《口腔智护-第二轮分工与实施计划.md》。
Header/Footer命名导出及MedicalVisual的compact接口保持兼容。公共PageEffects只负责公共页面；登录相关页面已有独立标题组件。公共CSS内的既有登录/确认/工作台基础规则保留，勿改动；登录专属覆盖由auth-round2.css管理。

## 验证与交付
在frontend内`npm ci`后使用`npm run dev -- --port 5174`（主工作区已占用5173，勿停止其他服务）；`npm test`、`npm run typecheck`、`npm run build`。
交付文档写到`docs/agent-b-ui-round2-delivery.md`：修改/新增/删除文件清单、对应P1/P2/P3项、实际验证、截图与未完成项。主Agent收到成果后按基线核对并整合，再做全站回归。
不要提交、推送、Git合并或清理任何工作区。用户仅授权主Agent建立一次本地基线提交；没有授权Agent B提交或发布。

本原型没有真实认证、短信、模型或完整工作台；不得虚构医学成果、指标、团队资料或来源授权。
