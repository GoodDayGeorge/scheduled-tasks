@echo off
chcp 65001 >nul
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"

set "PY=C:\Users\zxzmw\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
if not exist "%PY%" (
  where python >nul 2>nul && set "PY=python" || (
    echo [ERROR] 找不到 Python，请先安装或修改本文件里的 PY 路径
    pause & exit /b 1
  )
)

echo ============================================
echo  QDII 日报：采集 -^> 推送 -^> 两个页面 -^> 上传
echo  与 GitHub Actions 走同一套 qdii\pipeline.py
echo ============================================
"%PY%" qdii\pipeline.py --open
set "RC=%ERRORLEVEL%"

echo.
echo 完成。交互页 public\index.html 已打开；静态版 data\report_日期.html
echo 手机上要筛选/排序：配好 GH_REPO 后推送里会自动带 Pages 网址；
echo                    临时调试也可跑  "%PY%" qdii\serve.py  用手机连同一 Wi-Fi 打开
if not "%RC%"=="0" (
  echo.
  echo [告警] 有步骤失败，见上方 [warn] 行。
)
pause
exit /b %RC%
