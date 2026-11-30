@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ==========================================
echo   医院信息系统（门诊药房管理）一键启动
echo ==========================================

set "PY_CMD="
where python >nul 2>nul && set "PY_CMD=python"
if not defined PY_CMD (
    where py >nul 2>nul && set "PY_CMD=py -3"
)
if not defined PY_CMD (
    for /d %%D in ("%LOCALAPPDATA%\Python\pythoncore-*" "%LOCALAPPDATA%\Programs\Python\Python3*") do (
        if exist "%%~D\python.exe" set PY_CMD="%%~D\python.exe"
    )
)

if not defined PY_CMD (
    echo [错误] 未检测到 Python，请先安装 Python 3.10+ 并勾选 Add Python to PATH。
    pause
    exit /b 1
)

where npm >nul 2>nul
if errorlevel 1 (
    echo [错误] 未检测到 Node.js / npm，请先安装 Node.js 18+。
    pause
    exit /b 1
)

echo 使用 Python: %PY_CMD%
%PY_CMD% "%~dp0start_all.py"
if errorlevel 1 (
    echo.
    echo [提示] 启动过程中出现异常，请查看上方报错信息。
    pause
)
