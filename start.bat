@echo off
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
