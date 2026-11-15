@echo off
chcp 65001 >nul
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"

set "PY=C:\Users\zxzmw\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
if not exist "%PY%" (
  where python >nul 2>nul && set "PY=python" || (
    echo [ERROR] 找不到 Python
    pause & exit /b 1
  )
)

echo ============================================
echo  公告解析回归测试
echo ============================================
"%PY%" -m unittest discover -s tests -v
if errorlevel 1 (
  echo.
  echo 有测试失败：改动解析逻辑后请先修这里，再重新采集。
  pause
  exit /b 1
)
echo.
echo 全部通过。
pause
