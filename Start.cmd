@echo off
setlocal
cd /d "%~dp0"
set "runtime=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if exist "%runtime%" (
    "%runtime%" -X utf8 app.py
) else (
    where py.exe >nul 2>nul
    if errorlevel 1 (
        python -X utf8 app.py
    ) else (
        py -3 -X utf8 app.py
    )
)
if errorlevel 1 (
  echo Unable to start the lab. Python 3.10 or later is required.
  pause
)
