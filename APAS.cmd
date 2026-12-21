@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PY=.venv-console\Scripts\python.exe"
if not exist "%PY%" goto setup
if not exist "webui\dist\index.html" goto setup
if "%~1"=="" (
    echo APAS - connect to one running MuMu. The game will not be started.
    "%PY%" -B -m apas.console --watch-mumu --settings-dir .console.local --open
) else (
    "%PY%" -B -m apas.console --file "%~f1" --settings-dir .console.local --open
)
if errorlevel 1 goto failed
popd
exit /b 0
:setup
echo Install the console first. See docs\console.zh-CN.md
:failed
popd
pause
exit /b 1
