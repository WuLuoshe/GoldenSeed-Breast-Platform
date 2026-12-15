# V1.0 任务书对照与联调

| 任务书验收项 | 已实现的后端能力 | 联调边界 |
|---|---|---|
| 统一身份、病例关联与授权文件 | 管理员为模拟病例创建或吊销独立患者账号。患者可读取本人资料及获准的本人图片，医生使用原有专业权限。独立病灶 ID 可关联多次就诊的图像标注，同病灶比较只取该病灶标注。 | 正式医院账号及统一身份由对接方提供。 |
| 模型接入、医生复核与部署 | 现有统一推理适配器和错误码继续使用。已完成的任务可追加复核意见、状态及结构化修正，并保留原始模型结果。任务、复核、CT 操作使用事务审计。 | 推理适配器使用现有演示实现。修正结果供审核使用，自动分诊以其既有规则为准。分诊等级改判仍走专用接口。 |
| CT 重建与空间定位 | ZIP 内的 DICOM 序列按空间位置排序，经 HU 标定重建为三维 NPY 体数据。提供几何信息、三方向切片 PNG 和人工标记接口。合成样例可复现空间计算。 | 浏览器中的 3D 渲染交由前端通过体数据与几何接口接入。医院授权样例和临床定位误差由协作方验收。 |
| CT 自动分割 | 作为条件性增强登记。 | 开始前需确认授权影像与标注、目标结构、训练算力、固定评估集及评价指标。 |

## 公共接口

- `POST /v1/patients/{pid}/portal-account` 由管理员提交至少 12 字符的密码。响应返回生成的用户名，密码以加盐 scrypt 哈希保存。患者通过原有 `/v1/auth/token` 登录，再访问 `GET /v1/patients/me`。管理员通过 `DELETE /v1/patients/{pid}/portal-account` 吊销账号，现有令牌随即失效。
- `POST /v1/patients/{pid}/lesions` 创建病灶。医生可调用 `POST /v1/lesions/{lid}/observations` 绑定同一患者、同一部位的图像标注。病灶详情返回标注、图像和就诊 ID。纵向比较可额外指定 `lesion_id`，此时两张图均需已绑定该病灶。
- `GET/POST /v1/tasks/{tid}/reviews` 供医生和管理员查询或追加意见。已成功的任务在首次复核前为 `pending`，之后状态取最近一次决定。修正需匹配任务结果契约，模拟标识和纵向图像 ID 保持原值。分诊修正使用 `/v1/triage-assessments/{aid}/override`。
- 复核意见是模拟病例数据，联调时使用模拟文本。运行日志可用 `docker compose logs api worker` 查看，业务审计可按目标 ID 从 `/v1/audit` 查询。

## CT 导入和坐标

- 医生或管理员用 `POST /v1/encounters/{eid}/ct-studies?consent_id=...` 上传 `application/zip`。摘要必须在 `APPROVED_CT_ARCHIVE_SHA256` 中，且同一模拟患者须有有效同意。服务校验单序列、单帧、未压缩小端 CT，拒绝身份字段、烧录标记未声明清除、混合序列、重复层和不规则或倾斜栈。服务只保存重建体数据、空间参数和授权引用。
- `GET /v1/encounters/{eid}/ct-studies` 列出仍获准访问的研究。研究详情为 `GET /v1/ct-studies/{sid}`，`/volume` 返回 little-endian float32 NPY，数组顺序为 `[z,y,x]`，数值单位为 HU。
- `/slices/{axial|coronal|sagittal}?index=1&center=40&width=400` 返回 PNG。三个方向分别固定体数组的 z、y、x，索引从 0 开始。切面沿原始重建网格，斜位数据由前端依据方向向量显示或重采样。
- `/markers` 接受 `space=voxel_xyz` 或 `space=lps_mm` 以及 `position`。返回两套坐标。可选 `lesion_id` 必须属于同一患者。患者撤回同意后，研究体数据、切片与标记接口关闭访问。

坐标使用 DICOM 患者坐标系 LPS，体素坐标 `[x,y,z]` 从首体素中心开始。令 `dX/dY/dZ` 为方向向量，`sX/sY/sZ` 为对应毫米间距，则 `LPS = origin + x*sX*dX + y*sY*dY + z*sZ*dZ`。层间距来自位置在法向量上的投影差。合成样例的 `[2,3,1]` 对应 `[7.6,21,32]` 毫米。

## 合成 CT 演示

安装 README 中的依赖后，在启动后端的同一个 PowerShell 环境生成样例并登记摘要。

```powershell
$env:APPROVED_CT_ARCHIVE_SHA256 = python -m scripts.ct_sample
python -m scripts.local
```

使用 Docker 时，把第二行换为 `docker compose up --build --wait`。另一个终端运行 `python -m scripts.ct_demo`。脚本创建模拟病例并输出三张切片、体数据、几何和标记到 `runtime/ct-preview`，同时验证审计。样例由本机生成和重建。

当前迁移号为 `0007`。同一就诊、同意和 CT 归档的重复提交会返回已有研究。升级前入库的研究仍可读取，升级后第一次重新导入旧归档会创建带去重标识的研究。协作交接所需的前端截图、真实授权样例、院内模型接入和正式上线验收由对应环境完成。
