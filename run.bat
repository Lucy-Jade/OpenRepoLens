@echo off
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto launch
if exist "..\..\work\env\Scripts\python.exe" (
  set "PY=..\..\work\env\Scripts\python.exe"
  goto launch
)
py -3.11 -m venv .venv || goto fail
:launch
"%PY%" -c "import streamlit, pandas, plotly, graphviz, icontract, coverage" 2>nul || "%PY%" -m pip install -r requirements.txt || goto fail
"%PY%" -m streamlit run app.py --server.address 127.0.0.1 --browser.serverAddress localhost --browser.gatherUsageStats false
if errorlevel 1 goto fail
exit /b 0
:fail
echo Install Python 3.11 and check your network or see README.md.
pause
exit /b 1
