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
echo  1/4  采集最新数据（约 30-60 秒）
echo ============================================
"%PY%" qdii\tracker.py
if errorlevel 1 (
  echo.
  echo [告警] 本次采集整体失败或失败率过高，见上方明细。
  echo        页面仍会生成，但可能不是最新数据。
)

echo.
echo ============================================
echo  2/4  生成每日播报文案
echo ============================================
"%PY%" qdii\daily.py --push

echo.
echo ============================================
echo  3/4  生成交互页 + 静态表
echo ============================================
"%PY%" qdii\render.py
"%PY%" qdii\site.py --open

echo.
echo ============================================
echo  4/5  上传公网页面（GitHub Pages，可选）
echo ============================================
"%PY%" qdii\publish.py

echo.
echo ============================================
echo  5/5  运行状态
echo ============================================
"%PY%" qdii\status.py

echo.
echo 完成。交互页 data\index.html 已打开；静态版 data\report_日期.html
echo 手机上要筛选/排序：配好 GH_REPO 后推送里会自动带 Pages 网址；
echo                    临时调试也可跑  "%PY%" qdii\serve.py  用手机连同一 Wi-Fi 打开
pause
exit /b 0
