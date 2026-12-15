# 乳腺新辅助疗效评估模块（pCR）

**负责人：朱益铮 ｜ 中期组 · 恶性路径 · 新辅助疗效对比**

对新辅助治疗后的乳腺病例做病理完全缓解（pCR vs non_pCR）二分类评估，并对基线与术后报告的结构化字段做前后对比。**只提供辅助提示与字段对比，不下诊断结论、不定分诊等级；AI 不自动写库，结论由医生复核落库。**

## 两块产出

1. **pCR 二分类评估**（真 AI / 表格主干）
   - 标签：`non_pCR`=0（未达完全缓解）、`pCR`=1（病理完全缓解）。
   - 输入主干：治疗前基线结构化字段（ER/PR/HER2、Ki-67、分子分型、年龄等）。
   - 模型：逻辑回归（LR）、HistGradientBoosting（HGB）为内置基线；预留 LightGBM / XGBoost。
   - 输出：缓解概率、预测类别、AUROC、F1、敏感度、特异度、混淆矩阵、特征重要性。
2. **报告字段前后对比**（软件闭环演示）
   - 基线与术后/复查字段前后对照，标注缩小/增大/转阴/转阳/HER2 分级升降/降级等变化；术后独有字段单列展示。

## 与后端契约对齐（feature/breast-followup-backend，schema_v8/v9）

- 后端落库字段为 `breast_clinical_profile.pcr_response`，枚举 `not_applicable / pending / pCR / non_pCR`；其中 `not_applicable`、`pending` 是业务流状态，**不进训练与评测**。
- 后端已建模基线字段：`er_status/er_percent`、`pr_status/pr_percent`、`her2_status`、`ki67_percent`、`molecular_subtype`；`age` 在 `patient` 表（demo 中位于 `patient.age`）。
- 枚举口径：ER/PR 用 `positive/negative/unknown`；HER2 用 `0/1+/2+/3+/positive/negative/equivocal/unknown`；分子分型如 `Luminal A / Luminal B / HER2+ / TNBC`。适配器已做中英文归一化，避免“阳性/positive”被拆成两类。
- `ct_stage / cn_stage / grade / neoadjuvant_regimen` 后端 profile 暂未建模，作为原始 117+333 数据集的**可选特征**保留，缺列自动兜底。
- 后端 `PUT /v1/patients/{pid}/breast-profile` 仅 `clinician/admin` 可写。本模块只产出 `build_profile_suggestion()` 建议值与摘要草稿，**不自动 PUT 覆盖医生结论**。
- 记录格式兼容扁平表、CSV，以及后端导出的 `{"patient": {...}, "breast_profile": {...}}` 嵌套结构（含 `docs/demo-cases-breast-v1.json` 的 `{"cases":[...]}` 包裹）。

## 模态与泄露红线

- **主干只取治疗前基线表格字段**；先用表格模型把 Baseline 与独立评测跑通，可解释性强。
- **可选图像分支**：仅当 117+333 例确带治疗前超声/MRI/穿刺病理图且确认脱敏授权时再接入；适配器解耦，纯字段可独立跑，缺图不影响管线。
- **防泄露**：新辅助后/术后字段（ypT/ypN、MP、RCB、术后缓解评价等）只能用于规则对比展示，**绝对不能**作为预测 pCR 模型的输入。
- 本模块不做多时点前后图像自动对比 AI。

## 标签口径（ypT0/is ypN0）

- 仅残留原位癌（ypTis ypN0，无浸润癌）→ pCR(1)；淋巴结微转移/阳性 → non_pCR(0)；ITC 保守判 non_pCR(0)。
- MP：仅 G5 且 ypN0 判 pCR；RCB-0 = pCR，RCB-I/II/III = non_pCR；near-pCR/PR 统一 non_pCR。
- 标签缺失 / 未手术 / 未行新辅助者剔除出训练与评测。

## 目录结构（仓库内位置：`ai_models/breast-pcr/`）

```
ai_models/breast-pcr/
├── README.md
├── requirements.txt
├── docs/
│   └── 接口输出规范.md
└── src/
    ├── labels.py           # pCR 标签归一化、边界病例与剔除规则（兼容 pcr_response）
    ├── datasets.py         # 表格适配器：嵌套拍平、枚举归一化、仅基线特征
    ├── common.py           # 二分类指标、结果落盘、特征重要性导出
    ├── models.py           # 表格模型工厂（lr / hgb，预留 lightgbm / xgboost）
    ├── tabular_baseline.py # 表格模型训练 + 独立评测入口
    ├── report_compare.py   # 报告结构化字段前后对比（含 HER2 分级）
    └── contracts.py       # 评估块 / 对比块 / 医生复核建议 payload
```

## 复现（数据就绪后）

```powershell
# 依赖（内置模型仅需 sklearn/pandas/numpy/matplotlib/pyyaml）
pip install -r requirements.txt

# LR 基线
python src\tabular_baseline.py --data data\breast_cases.json --model lr --seed 0
# HGB 基线
python src\tabular_baseline.py --data data\breast_cases.json --model hgb --seed 0
```

- 数据可为 json（病例列表 / `{"cases":[...]}` / 后端嵌套格式）或 csv；字段键名见 `datasets.py` 注册表。
- 结果落盘 `runs/02/<model>/<seed>_<时间戳>/`：`metrics.json`、`preds.csv`、`confusion_matrix.png`、`feature_importance.csv`。

## 边界与红线

- 字段变化不等于肿瘤缓解；评估结论须经医生复核落库。
- 本模块不输出诊断结论、不写分诊等级（分诊由前期分流模块负责）。
- 不提交患者隐私、未授权影像、数据集、密钥与模型权重；`data/ outputs/ runs/` 已忽略。

## 当前状态

- 骨架已对齐 `feature/breast-followup-backend` 的 schema_v8/v9 与 `breast_routes.py`，编译通过，并用合成数据 + 后端 demo 嵌套格式自检通过（demo 中良性 not_applicable 正确剔除、恶性 non_pCR 正确保留）。
- 待总控下发：117+333 例 pCR 数据（来源/模态/标签划分/下载方式）、统一 JSON 字段规范最终版；数据到位后跑独立评测并补外部测试集。
