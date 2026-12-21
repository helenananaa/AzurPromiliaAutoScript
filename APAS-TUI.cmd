@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PY=.venv-console\Scripts\python.exe"
if not exist "%PY%" goto setup
"%PY%" -B -m apas.tui --connect 25560
if errorlevel 1 goto failed
popd
exit /b 0
:setup
echo Install requirements-tui.txt first. See docs\console.zh-CN.md
:failed
echo Start APAS.cmd before connecting. Keep its window open.
popd
pause
exit /b 1
