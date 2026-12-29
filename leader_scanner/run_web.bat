@echo off
chcp 65001 >nul
set PYTHONUTF8=1
title 주도주 스캐너 웹

cd /d C:\myinvestapp\leader_scanner
if errorlevel 1 goto nofolder

python -c "import streamlit, plotly, FinanceDataReader" >nul 2>nul
if errorlevel 1 goto install
goto run

:install
echo 필요한 패키지를 설치합니다. 처음 한 번만 걸립니다.
python -m pip install -r requirements.txt

:run
echo 브라우저가 열립니다. 종료하려면 이 창에서 Ctrl+C 를 누르세요.
python -m streamlit run app.py
goto end

:nofolder
echo [오류] C:\myinvestapp\leader_scanner 폴더를 찾을 수 없습니다.

:end
echo.
pause
