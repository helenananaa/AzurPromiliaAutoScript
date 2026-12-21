@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PY=.venv-console\Scripts\python.exe"
if not exist "%PY%" goto setup
if not exist "webui\dist\index.html" goto setup
echo APAS live farming. Start MuMu first and close the game.
echo Entering an instance number starts the game with null rendering.
echo Saved tasks may use seeds and collect all hut rewards. Press Ctrl+C to stop.
"%PY%" -B -m apas.console --mumu --null-render --goal home --farm-actions --settings-dir .farm-console.local --open
if errorlevel 1 goto failed
popd
exit /b 0
:setup
echo Install the console first. See docs\console.zh-CN.md
:failed
popd
pause
exit /b 1
