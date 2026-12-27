# -*- coding: utf-8 -*-
"""生成一键启动脚本 start.bat：纯 ASCII + CRLF，彻底规避 cmd.exe 中文编码问题。
中文提示由 run.py 输出（Python 自行处理 UTF-8），双击体验干净无乱码。
"""
import os

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "start.bat")

TEXT = """@echo off
chcp 65001 >nul
title Zhidao Auto Study - Guard Running
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1

echo ============================================
echo   Zhidao auto-play guard
echo   - auto answer video pop-up quizzes
echo   - app auto-plays next section
echo   - replug USB to auto-reconnect (--wait)
echo   - close this window to stop
echo ============================================
echo.

where python >nul 2>&1
if errorlevel 1 (
  echo [ERROR] python not found in PATH.
  echo.
  pause
  exit /b 1
)

echo [%time%] Starting guard...
echo.
python run.py --wait %*
set "EXITCODE=%ERRORLEVEL%"

echo.
echo [STOPPED] exit code %EXITCODE%. Press any key to close...
pause >nul
"""

if __name__ == "__main__":
    data = TEXT.replace("\n", "\r\n").encode("ascii")
    with open(OUT, "wb") as f:
        f.write(data)
    print("written", OUT, len(data), "bytes (pure ASCII + CRLF)")
