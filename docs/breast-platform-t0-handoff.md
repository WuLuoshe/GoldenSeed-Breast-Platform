# 乳腺肿瘤全程管理平台 · 第 1 棒（T0）总控交接与口径边界说明

> 日期：2026-12-02｜主责任人：项目总控（接管后端底座）
> 集成开发分支：`feature/breast-platform-v1`（基于 `origin/feature/v1-backend-integration`，已合入 `patient-portal` 前端并弃用临时 Node 小后端）

---

## 一、代码底座与本地无 Docker 启动指引

### 1. 分支与目录变更
- 新建独立工作区：`D:\Project\Chat GPT\AI+Cancer\GoldenSeed-Breast-Platform`（分支 `feature/breast-platform-v1`）。
- 已合入 `origin/feature/patient-portal-and-3d-20261128` 中的 **患者端前端页面与样式**（`frontend/src/pages/patient/*`、`frontend/src/components/patient/*`、`frontend/src/services/patientApi.ts`、`frontend/src/styles/patient-portal.css` 等）。
- **已彻底移除临时 Node 小后端**（`backend/patient/*`、`scripts/dev-patient.mjs`、`scripts/start-patient.bat`），前端 `vite.config.ts` 代理统一指向 Python 后端 `http://127.0.0.1:8000`。

### 2. 本地无 Docker 启动 Python 后端（Python 3.14）
```powershell
cd "D:\Project\Chat GPT\AI+Cancer\GoldenSeed-Breast-Platform\backend"
.\.venv\Scripts\python.exe -m scripts.configure
.\.venv\Scripts\python.exe -m scripts.local
```
新开终端运行验收与导入 1 良 1 恶演示病例：
```powershell
cd "D:\Project\Chat GPT\AI+Cancer\GoldenSeed-Breast-Platform\backend"
.\.venv\Scripts\python.exe -m scripts.demo --expect-provider local_stub
.\.venv\Scripts\python.exe -m scripts.seed_breast_demo
.\.venv\Scripts\python.exe -m pytest --basetemp .\runtime\pytest-tmp -q
```

---

## 二、后端新增乳腺肿瘤核心字段与接口契约（Alembic 迁移 `0008`）

新增数据表 `breast_clinical_profile`（与 `patient.id` 一对一关联），支持以下核心字段：

| 业务字段 | API 字段名 | 允许值 / 类型 | 说明 |
|---|---|---|---|
| **病变性质** | `lesion_nature` | `pending` / `benign` / `malignant` / `excluded` | 对应“诊断待定 / 确诊良性肿瘤 / 确诊恶性肿瘤 / 排除肿瘤” |
| **管理阶段** | `management_stage` | `stage1_assessment` / `stage2_benign` / `stage2_malignant` / `stage3_followup` / `closed` | 对应前/中（良、恶双路径）/后全周期阶段 |
| **ER** | `er_status` / `er_percent` | `positive`/`negative`/`unknown`；`0~100` | 雌激素受体状态与阳性比例 |
| **PR** | `pr_status` / `pr_percent` | `positive`/`negative`/`unknown`；`0~100` | 孕激素受体状态与阳性比例 |
| **HER2** | `her2_status` | `0`/`1+`/`2+`/`3+`/`positive`/`negative`/`equivocal`/`unknown` | HER2 免疫组化状态 |
| **Ki-67** | `ki67_percent` | `0~100` | 增殖指数百分比 |
| **分子分型** | `molecular_subtype` | 字符串（如 `Luminal A` / `Luminal B` / `HER2+` / `TNBC`） | 辅助分型摘要 |
| **pCR 疗效** | `pcr_response` | `not_applicable` / `pending` / `pCR` / `non_pCR` | 新辅助病理完全缓解评估 |
| **复发风险值** | `recurrence_risk_score` / `recurrence_risk_level` | `0.0~1.0`；`low`/`medium`/`high`/`unknown` | 静态复发风险提示分值与档位 |
| **临床摘要** | `clinical_summary` | 最长 1000 字文本 | 医生复核摘要 |

### 新增与更新接口
- `GET /v1/patients/{pid}/breast-profile`（`screener`/`clinician`/`admin` 可读；未填写时返回默认 `pending` / `stage1_assessment` 且 `is_initialized=false`）
- `PUT /v1/patients/{pid}/breast-profile`（**仅 `clinician`/`admin` 可写**，强制写入审计日志 `breast_profile_upserted`，禁止 AI 自动覆盖医生复核结论）
- `GET /v1/patients/me/breast-profile`（患者门户读取本人档案）
- `GET /v1/patients` 返回项 `PatientSummary` 新增 `lesion_nature` 与 `management_stage`

---

## 三、发群里通知稿（直接复制发送，划清各组 AI vs 界面演示边界）

> 【总控 T0 交接通知｜乳腺肿瘤全程管理平台全员开工】
>
> 大家按新时间线图进入第 2 棒（T1），代码底座分支 `feature/breast-platform-v1` 已建好并本地跑通 Python 后端（弃用临时 Node 小后端），后端已补齐 `病变性质 / 管理阶段 / ER / PR / HER2 / Ki-67 / pCR 疗效 / 复发风险值` 字段与接口，1 良 1 恶演示病例见 `docs/demo-cases-breast-v1.json`。
>
> **全员口径红线（严禁混淆、严禁瞎编）：**
> 1. **真 AI 指标模块（各报各的独立指标，必须留国内外外部测试集，严禁混测）**
>    - **张斌（前期视觉）**：用 `Camelyon16 修正版 + Camelyon17` 训 HE 癌灶识别模型，留国内 `BCNB` 做外部测试集防域偏移；
>    - **杨人杰（前期分流）**：病理特征 + `CBIS-DDSM` / `CMMD(国内)` 做良恶性分流规则与模型；
>    - **朱益铮（中期 pCR）**：重心转到 pCR（117+333 例，待确认脱敏授权或公开集兜底）疗效评估 + 报告字段对比，**不吹多时点图像 AI**；
> 2. **半 AI 模块（英文真跑 + 中文模板）**
>    - **刘佳旋（病例/OCR）**：`REG2025` 跑英文病理报告提取 + 自建 100~200 张中文仿真报告模板；`ACROBAT / IHC4BC` 补分子分型；
> 3. **真数据展示模块**
>    - **王斌（WSI 浏览）**：用 `Camelyon / ACROBAT / BCNB` 做 WSI 多倍率浏览与病灶框选标注；
> 4. **静态提示 + 软件界面闭环（明示软件闭环，不吹纵向时序大模型）**
>    - **王慧欣（后期随访）**：用 248 例做静态复发风险提示（如私有未获授权则改用公开集）；良/恶性随访时间线做成软件界面闭环；
>    - **曾静怡（公共前端）**：全站“口腔癌”文字与图片 100% 清零改为乳腺肿瘤；患者端/时间线做成手工录入与界面闭环演示，对接 Python 后端 `/v1/*`。
>
> **合规底线**：私有医院数据必须确认脱敏授权，未获授权一律改用公开集；AI 只输出辅助提示，确诊与分流由医生复核落库。

---

## 四、公开数据集 3 档拉取状态与入口清单（存放在仓库外 `datasets-public/`）

本地目录：`D:\Project\Chat GPT\AI+Cancer\datasets-public`（**严禁将大型原始数据提交进 Git 仓库**）

| 档位 | 数据集 | 本机当前状态 | 硬盘/权限说明与官方入口 |
|---|---|---|---|
| 第 1 档 | **Camelyon16 修正版 (Camelyon+) / Camelyon17** | 已克隆 `camelyon-plus-benchmark`；已下载 `camelyon16-mil` 的 `splits.csv`、`labels.tar.gz`、`patch_labels.tar.gz`、`coords.tar.gz` | 修正版全量在 ScienceDB (`scidb.cn/en/detail?dataSetId=cc1f911b75ca4610bd02ac33a51898a9`)；HuggingFace 预提特征 `torchmil/Camelyon16_MIL` (`features_UNI.tar.gz` 约 13.7GB) 与 `owkin/camelyon16-features` (约 1.2GB) 可按需直下 |
| 第 1 档 | **REG2025** | 已克隆参考库 `reg2025-ref`（含 `train_data_example.json` 结构示例） | 正式 WSI+JSON 数据需注册登录 Grand Challenge：`https://reg2025.grand-challenge.org/data-description/` |
| 第 1 档 | **IHC4BC** | 已核验官方入口 | 压缩版 9 万对图在 Kaggle（需登录）：`https://www.kaggle.com/datasets/amirhosseinhosseiniakbarnejad/ihc4bc-ihc-for-breast-cancer-compressed`；项目页：`https://ihc4bc.github.io/` |
| 第 2 档 | **CMMD (国内乳腺钼靶)** | **已直连下载**全量 `series_index.json`（1,775 例）+ 3 套真实 DICOM 及 PNG 预览（`D1-0860`、`D2-0140`、`D2-0205`） | 公开免登录，可用 `datasets-public/download_samples.py` 按需续下；临床表 `CMMD_clinicaldata_revision.xlsx` 见 `https://www.cancerimagingarchive.net/collection/cmmd/` |
| 第 2 档 | **CBIS-DDSM** | **已直连下载**全量 `series_index.json`（6,775 序列）+ 3 套真实全乳钼靶 DICOM 及 PNG 预览 | 公开免登录；全量原始 DICOM 超 1TB，建议用 Kaggle 轻量 PNG 版或 `idc-index` 按需筛选下载 |
| 第 2 档 | **BCNB (国内穿刺 WSI)** | **已克隆官方库 `bcnb-ref`**，内含真实公开 WSI 肿瘤区域样本图（`WSI Samples/N0`, `N+(1~2)`, `N+(>2)`）与下载说明 `download_dataset.md` | 官方网盘（含阿里云盘/百度网盘密码 `n7cs`/Google Drive/OneDrive）已在 `bcnb-ref/download_dataset.md`；如走官网协议表见 `https://bupt-ai-cz.github.io/BCNB/` |
| 第 2 档 | **ACROBAT** | 已核验存储需求（**约 400GB**） | 本机当前剩余空间：C 盘 ~96GB、D 盘 ~252GB、E 盘 ~269GB，**单盘均不足以装下全量 400GB**，需先规划移动硬盘/实验室服务器或仅按需下载 `valid.zip` / 单分卷；入口：`https://researchdata.se/` |
| 第 3 档 | **1 良 1 恶演示病例** | **已自建完成** `docs/demo-cases-breast-v1.json` + 一键导入脚本 `backend/scripts/seed_breast_demo.py` | 含仿真中文报告 + 公开样例图引用 + 完整 `breast_profile` 字段 |
