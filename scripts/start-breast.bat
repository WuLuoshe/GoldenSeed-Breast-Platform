@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."
where node >nul 2>&1
if errorlevel 1 goto missing
if not exist "backend\.venv\Scripts\python.exe" (
  where python >nul 2>&1
  if errorlevel 1 goto missing
  python -m venv backend\.venv
  if errorlevel 1 goto failed
)
backend\.venv\Scripts\python.exe -c "import fastapi, sqlalchemy, alembic, httpx, openslide.deepzoom, PIL.Image" >nul 2>&1
if errorlevel 1 (
  backend\.venv\Scripts\python.exe -m pip --version >nul 2>&1
  if errorlevel 1 backend\.venv\Scripts\python.exe -m ensurepip
  if errorlevel 1 goto failed
  backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
  if errorlevel 1 goto failed
  backend\.venv\Scripts\python.exe -c "import openslide.deepzoom, PIL.Image"
  if errorlevel 1 goto failed
)
set "needsFrontend="
if not exist "frontend\node_modules\.bin\vite.cmd" set "needsFrontend=1"
if not exist "frontend\node_modules\openseadragon\package.json" set "needsFrontend=1"
if not exist "frontend\node_modules\@types\openseadragon\package.json" set "needsFrontend=1"
if defined needsFrontend (
  call npm --prefix frontend ci
  if errorlevel 1 goto failed
)
if not exist "backend\.env" (
  pushd backend
  .venv\Scripts\python.exe -m scripts.configure
  popd
  if errorlevel 1 goto failed
)
backend\.venv\Scripts\python.exe scripts\dev-breast.py
set "serviceExit=%errorlevel%"
if not "%serviceExit%"=="0" goto failed
exit /b 0
:missing
echo 请先安装 Node.js 24 和 Python 3.12 或更新版本，并启用 PATH。
pause
exit /b 1
:failed
if not defined serviceExit set "serviceExit=1"
echo 启动未完成，请保留上面的错误信息。请检查 5173 和 8000 端口。
pause
exit /b %serviceExit%
