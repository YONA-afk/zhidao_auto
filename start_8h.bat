@echo off
chcp 65001 >nul
title 知到自动刷课 - 8小时
cd /d "%~dp0"
python run.py --wait --hours 8
echo.
echo [完成] 8 小时守护已结束，按任意键关闭...
pause >nul
