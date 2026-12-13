# 乳腺智护病理阅片与人工标注

本地演示使用虚构患者档案和公开研究切片。人工框选用于演示阅片操作，不能据此判断病灶。阅片和保存标注无需模型权重。

## 准备切片

默认目录 `datasets-public` 与项目目录同级。切片请留在仓库外。已有文件时直接复用，避免重复下载。

```text
工作目录/
  GoldenSeed-Breast-Platform/
    scripts/start-breast.bat
  datasets-public/
    CAMELYON/normal_108.tif
```

可使用 CAMELYON16 的 [normal_108.tif](https://camelyon-dataset.s3.us-west-2.amazonaws.com/CAMELYON16/images/normal_108.tif)。[官方校验清单](https://camelyon-dataset.s3.us-west-2.amazonaws.com/CAMELYON16/checksums.md5)中该文件的 MD5 为 `3714c9bb0d83aa0702aa48526dc340c1`。在项目根目录运行以下命令核对已下载的文件。

```powershell
Get-FileHash -Algorithm MD5 -LiteralPath '..\datasets-public\CAMELYON\normal_108.tif'
```

如已有其他公开切片库，可在启动前指定包含 `CAMELYON`、`ACROBAT` 或 `BCNB` 子目录的根目录。显式配置优先，启动器不会将其他目录的切片合并进来。

```powershell
$env:WSI_DATA_DIR = 'D:\datasets-public'
.\scripts\start-breast.bat
```

后端读取各数据集子目录中的 `.tif`、`.tiff`、`.svs` 和 `.ndpi` 文件。请使用 OpenSlide 可读取的完整切片。[ACROBAT](https://researchdata.se/en/catalogue/dataset/2022-190-1/1) 和 [BCNB](https://bupt-ai-cz.github.io/BCNB/) 需按各自的数据使用条件准备。BCNB 仓库的局部 JPG 预览无法代替完整切片。本次验证只覆盖 CAMELYON16。

## 启动和复核

1. 使用默认目录时，双击项目内的 `scripts\start-breast.bat`。首次启动需要 Python、Node.js 和网络，以便安装依赖。控制台的 `Local WSI directory` 一行显示实际目录。若列表为空，在正确的子目录补齐切片后点击“刷新切片库”。修改环境变量后需重启后端。
2. 在[工作人员登录页](http://127.0.0.1:5173/staff/login)选择“病理 / 影像工作台演示”，依次打开“统一健康档案”和“打开病理阅片”。选择切片，放大并拖动查看组织区域。
3. 点击“框选”，拖出矩形并点击“保存框选”。使用“定位框选”返回该区域。坐标以原图左上角为原点，单位为像素。
4. 直接进入“诊疗时间线”，核对新增的“公开切片人工标注”。切换患者时，页面只显示所选患者在当前切片上的框选。切片标识包含数据集、文件名、大小及修改时间，替换文件可能改变标识。
5. 重新登录后，授权工作人员可查看已有框选。只有创建者或管理员能删除对应框选。删除成功后，时间线同步移除该记录。若操作已成功但档案同步失败，点击“重新刷新”只会重新读取档案。

## 接口和回归测试

阅片目录、图像信息和瓦片从 `/v1/wsi/slides` 及其子路径读取。标注接口为 `/v1/wsi/patients/{pid}/slides/{dataset}/{slide_id}/marks`。后端根据登录身份为每条标注计算 `can_delete`，请求正文只传框选 ID 和原图坐标。患者可查看本人共享时间线中的标注记录，不能直接打开工作人员阅片接口。

后端测试在 `backend` 目录运行 `.\.venv\Scripts\python.exe -m pytest tests/test_wsi_routes.py -q`。浏览器测试需要独立的空白演示库、Edge、Playwright 和默认示例切片。可用 `PLAYWRIGHT_MODULE_PATH` 指定已安装的 Playwright 模块。在项目根目录运行 `node frontend/e2e/wsi-workflow-checks.cjs`，测试会新增并删除一条测试标注。
