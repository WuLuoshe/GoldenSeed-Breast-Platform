---
name: 乳腺智护
description: 医疗蓝白、清晰克制的乳腺癌全周期健康管理科研原型
colors:
  blue: "#165dd8"
  blue-hover: "#104baF"
  blue-light: "#edf4ff"
  ink: "#17314f"
  muted: "#52677e"
  subtle: "#5b7087"
  line: "#dce5ef"
  surface: "#f4f8fc"
  white: "#fff"
  error: "#b42335"
typography:
  display:
    fontFamily: "'Noto Sans SC Variable', 'Microsoft YaHei', sans-serif"
    fontSize: "clamp(37px, 3.6vw, 56px)"
    fontWeight: 600
    lineHeight: 1.5
    letterSpacing: "-.035em"
  headline:
    fontFamily: "'Noto Sans SC Variable', 'Microsoft YaHei', sans-serif"
    fontSize: "32px"
    fontWeight: 600
    lineHeight: 1.4
    letterSpacing: "-.025em"
  title:
    fontFamily: "'Noto Sans SC Variable', 'Microsoft YaHei', sans-serif"
    fontSize: "20px"
    fontWeight: 600
    lineHeight: 1.4
    letterSpacing: "-.01em"
  body:
    fontFamily: "'Noto Sans SC Variable', 'Microsoft YaHei', sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.8
  label:
    fontFamily: "'Noto Sans SC Variable', 'Microsoft YaHei', sans-serif"
    fontSize: "15px"
    fontWeight: 500
    lineHeight: 1.8
rounded:
  radius: "14px"
  radius-small: "9px"
spacing:
  compact: "8px"
  action-gap: "14px"
  field-gap: "18px"
  card-padding: "24px"
  section: "88px"
components:
  button-primary:
    backgroundColor: "{colors.blue}"
    textColor: "{colors.white}"
    typography: "{typography.label}"
    rounded: "{rounded.radius-small}"
    padding: "12px 24px"
  button-primary-hover:
    backgroundColor: "{colors.blue-hover}"
    textColor: "{colors.white}"
  button-secondary:
    backgroundColor: "{colors.white}"
    textColor: "{colors.ink}"
    rounded: "{rounded.radius-small}"
    padding: "12px 24px"
  button-small:
    backgroundColor: "{colors.blue}"
    textColor: "{colors.white}"
    rounded: "{rounded.radius-small}"
    padding: "9px 19px"
  input-field:
    textColor: "{colors.ink}"
    rounded: "8px"
    padding: "0 14px"
  status-badge:
    backgroundColor: "#f8fbff"
    textColor: "#405f85"
    rounded: "6px"
    padding: "3px 10px"
  care-card:
    backgroundColor: "{colors.white}"
    rounded: "{rounded.radius}"
  navigation-link:
    textColor: "#485f77"
    padding: "28px 0"
---

# Design System: 乳腺智护

## Overview

**Creative North Star: "清晰的医疗协同入口"**

医疗蓝与白色构成可信、安静、专业的基础。深海军蓝承担标题与主体信息，浅蓝灰组织区块，清晰的文字层级、留白和克制的边框支持快速理解。这里记录当前 React + TypeScript + Vite 前端已经实现的视觉系统；北极星是对既定品牌与现有代码的描述性归纳。

医学教育素材承担解释作用，持续显示教育、演示与科研原型标记。视觉不将公开解剖素材包装为患者影像或 AI 输出，也不将演示角色和前端路由状态包装为真实身份认证或权限控制。页面目标及具体构图保留在 `.impeccable/surfaces/portal.md`：首页 Persuade、登录与角色演示 Operate、详情 Read。

**Key Characteristics:**
- 医疗蓝白与深海军蓝文字。
- 本地中文无衬线字体，标题稳重，正文舒展。
- 顶部常驻导航、明确按钮与统一反馈。
- 可手动旋转的教育模型与低强度状态动效。

## Colors

前置 token 是颜色的规范来源；CSS 原始定义见 `src/styles/tokens.css`，组件局部色见全局及页面样式。

### Primary
- **医疗蓝**（`blue`）：主操作、链接、当前导航、图标和焦点轮廓。
- **沉静医疗蓝**（`blue-hover`）：主按钮悬停反馈。
- **淡蓝提示底**（`blue-light`）：图标底色及轻量提示面。

### Neutral
- **深海军蓝**（`ink`）：标题和主要文字。
- **蓝灰正文**（`muted`）：描述、段落和辅助内容。
- **蓝灰注释**（`subtle`）：署名、说明和英文标签。
- **冷灰分隔**（`line`）：分隔线与结构边界。
- **浅蓝灰底**（`surface`）：次级容器与资料区。
- **医疗白**（`white`）：页面、卡片和表单底色。
- **错误红**（`error`）：登录错误消息，必须伴随可读文字。

不强加独立的次级或第三品牌色。侧车中的色阶仅用于设计面板展示，生成色阶不表示新增业务状态或已实现的 CSS token。

## Typography

**Display Font / Body Font:** 本地 `Noto Sans SC Variable`，回退到 `Microsoft YaHei` 与系统 sans-serif。入口通过 `@fontsource-variable/noto-sans-sc` 加载，不依赖远端字体服务。公开演示账号使用系统等宽字体。

标题以中等偏厚字重建立稳定感，正文靠行距与宽度保持中文阅读节奏。前置 typography 记录宽屏公共角色；页面局部字号以源码为准。

- **Display**：首页双行主标题，首行深色、第二行医疗蓝；超宽屏另设（58px）。
- **Headline**：公共区块标题；中屏缩至（28px）、手机缩至（25px）。
- **Title**：公共三级标题；业务卡与登录标题采用各自局部层级。
- **Body**：桌面基础正文；手机基础字号为（14px）。详情段落行高为（2），最大行宽为（64ch）。
- **Label**：主要按钮文字；导航为（14px），英文眉题为（10px）、字距为（.13em）。这些小标签不承担关键操作说明。

## Layout

公共容器上限为（1248px），默认两侧总留白为（96px）；超宽屏容器增至（1320px）。正文最小视口为（320px）。首页宽屏首区为左文右图双列，之后以交替浅底区块组织业务、技术、科研和项目介绍。登录宽屏为品牌示意与表单双栏，表单内容最大宽度为（405px）；详情以受限宽度、编号分节和返回路径支持阅读。

实际媒体查询如下；不得仅按设备名称假定列数：
- `min-width: 1600px`：扩大容器、首区与模型尺寸。
- `max-width: 1150px`：容器左右各（32px），收紧导航、首区与卡片密度。
- `max-width: 950px`：导航折叠为菜单；头部（74px）；公共区块上下间距（64px），部分双栏仍保留。
- `max-width: 700px`：首页首区、业务卡、技术区及主要说明区切为单列；登录隐藏侧栏内容与三维模型，保留品牌与返回首页；详情和工作区重排。
- `max-width: 600px`：容器左右各（20px），头部（69px），区块上下间距（50px），公共按钮缩至最小高度（48px）。

宽屏常用 section 上下间距采用前置 spacing；卡片通常内距（24px），中屏收紧，手机恢复舒适阅读间距。按钮组可折行，避免窄屏操作挤压。

## Elevation & Depth

以白色与浅蓝灰的色调分层为主，细边框建立边界，阴影只支持少量悬浮信息与展开导航。没有全局玻璃、发光或连续浮动背景。

### Shadow Vocabulary
- **轻量悬浮信息**（`0 16px 44px -20px rgb(25 66 121 / 25%)`）：教育模型业务浮卡与移动展开导航。
- **当前入口选项**（`0 2px 7px rgb(22 61 109 / 7%)`）：登录入口切换项的轻微抬升。
- **字段焦点**（`0 0 0 2px #e7efff`）：输入容器聚焦的辅助光晕，搭配医疗蓝边框。

## Shapes

大容器采用柔和矩形（`radius`），按钮与次级容器采用较紧凑矩形（`radius-small`）。这些是公共形状角色，不能将所有局部形状强行统一。

品牌与教育模型保留真实例外：品牌图标桌面圆角（12px）、手机（10px）；模型背景采用非对称轮廓（24px 24px 80px 24px），中屏为（20px 20px 60px 20px），单列为（18px 18px 55px 18px）。浮卡圆角（12px）、输入框（8px）、状态标记（6px）、主题标签（5px）、图标按钮（7px）与圆点各有自身角色。状态页图标底容器为（20px）圆角。

## Components

### Buttons

明确、温和而有方向。主按钮采用医疗蓝底与白字，次按钮采用白底深色文字及冷蓝灰描边。桌面公共按钮最小高度（50px），小按钮（42px），手机公共按钮（48px）；登录提交另设最小高度（49px）。

悬停主按钮加深并上移（1px），次按钮以浅蓝底与描边变化反馈。过渡时间（.18s）；禁用透明度（.58），显示不可操作光标。全局键盘焦点为医疗蓝（3px）轮廓、偏移（5px）。图标按钮使用有名称的原生 button。

### Chips

状态标记采用细边框、浅底与圆点，主题标签采用更轻的底色。它们表达“科研原型”“方向待确认”“演示”等可读状态；当前标签不是筛选控件，不添加虚构的选择行为。

### Cards / Containers

业务卡是白色、柔和圆角的信息容器，顶部为教育图片、底部为分层文案与链接。默认不加投影，悬停上移（4px）。技术项以底部分隔线组成开放列表。模型业务浮卡采用轻量阴影并悬停上移（3px），持续保留演示标识。

### Inputs / Fields

登录字段使用白底、冷蓝灰描边、左侧图标和外部明确标签；容器最小高度（49px），焦点时边框变蓝并显示辅助光晕。错误以错误红文字及 `role="alert"` 展示，字段同步 `aria-invalid`。密码显示切换带可访问名称及按下状态。提交忙碌时按钮禁用并显示文字和加载图标。演示身份不构成真实权限校验。

### Navigation

门户顶部导航采用 `position: sticky; top: 0` 常驻，宽屏高度（85px），白色近不透明背景与细底边。当前链接以蓝色文字和短底线标识；首页根据可见区块更新。折叠菜单按钮提供展开状态及受控导航标识，路由或锚点变化后关闭。所有页面保留返回路径，键盘可用跳转链接进入主要内容。

### Education Model

乳腺三维教育模型为 HRA / NIH 3D 公开授权素材，提供署名与许可页面。两侧旋转按钮每次调整水平角度（.3 弧度）；仅加载、窗口调整或用户旋转时重绘，无持续自动旋转。加载有状态文字，失败显示教育解剖图替代。模型区域有可访问说明，canvas 隐藏于辅助技术。前端未接入真实患者影像、AI 预测或临床成果。

当前页面仅首页文案有一次（.65s）轻量进场，卡片和按钮有短悬停反馈，加载图标在等待时旋转；`prefers-reduced-motion: reduce` 关闭 CSS 动画与过渡，滚动回到即时行为。勿将单次进场扩写成尚未实现的滚动动画系统。

## Do's and Don'ts

### Do:
- **Do** 以现有 token 维护医疗蓝、深色正文和浅蓝灰层次，使用本地中文字体。
- **Do** 保留键盘焦点、可读标签、明确返回路径和 reduced-motion 支持。
- **Do** 保留教育素材、演示状态和科研原型说明，沿用素材署名与许可入口。
- **Do** 按实际断点调整列数和密度，保留品牌与模型背景的形状例外。

### Don't:
- **Don't** 将教育模型、业务浮卡或演示角色包装为患者影像、AI 输出、临床结果或真实权限控制。
- **Don't** 添加持续自动旋转、装饰性长循环动画或远程字体依赖。
- **Don't** 将主题标签误作已实现的筛选器，或以完整工作台外观掩盖占位状态。
- **Don't** 虚构批准的设计图片稿、视觉一致性评分、模型指标或团队身份。
