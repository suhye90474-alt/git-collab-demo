@echo off
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
title 주도주 스캐너

cd /d C:\myinvestapp\leader_scanner
if errorlevel 1 goto nofolder

python scan.py %*
goto end

:nofolder
echo [오류] C:\myinvestapp\leader_scanner 폴더를 찾을 수 없습니다.
goto end

:end
echo.
pause
