@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PY=.venv-console\Scripts\python.exe"
if not exist "%PY%" goto setup
if not exist "webui\dist\index.html" goto setup
echo Connect to your running MuMu and game. This shortcut never shuts them down.
"%PY%" -B -m apas.console --mumu --goal world --open
if errorlevel 1 goto failed
popd
exit /b 0
:setup
echo Install the console first. See docs\console.zh-CN.md
:failed
popd
pause
exit /b 1
