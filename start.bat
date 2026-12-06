@echo off
setlocal
cd /d "%~dp0" || goto failed

set "APP_PYTHON=.venv\Scripts\python.exe"
if not exist "%APP_PYTHON%" goto system_python
"%APP_PYTHON%" -c "import sys, sqlite3, pip; assert sys.version_info[:2] >= (3, 11) and sys.prefix != sys.base_prefix" >nul 2>nul
if not errorlevel 1 goto install_packages

:system_python
call :find_python
if not errorlevel 1 goto create_environment

echo Installing CPython 3.12 for the current Windows user with WinGet...
where winget >nul 2>nul
if errorlevel 1 (
    echo WinGet is unavailable. Install Microsoft App Installer or Python 3.11+ from python.org, then run this file again.
    goto failed
)
winget install --id Python.Python.3.12 --exact --source winget --scope user --accept-package-agreements --accept-source-agreements --disable-interactivity
if errorlevel 1 goto failed
call :find_python
if errorlevel 1 (
    echo Python could not be located. Open a new command window and run this file again.
    goto failed
)

:create_environment
echo Preparing the local virtual environment...
"%SYSTEM_PYTHON%" %SYSTEM_ARGS% -m venv .venv
if errorlevel 1 goto failed

:install_packages
"%APP_PYTHON%" -m pip --disable-pip-version-check --require-virtualenv install -r requirements.txt
if errorlevel 1 goto failed
"%APP_PYTHON%" -m pip --disable-pip-version-check check
if errorlevel 1 goto failed

echo Open http://127.0.0.1:5000/ in your browser. Press Ctrl+C to stop.
"%APP_PYTHON%" -m sales_app
if errorlevel 1 goto failed
exit /b 0

:find_python
set "SYSTEM_PYTHON=py"
set "SYSTEM_ARGS=-3"
call :check_python
if not errorlevel 1 exit /b 0
set "SYSTEM_PYTHON=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
set "SYSTEM_ARGS="
call :check_python
if not errorlevel 1 exit /b 0
set "SYSTEM_PYTHON=python"
call :check_python
exit /b %errorlevel%

:check_python
"%SYSTEM_PYTHON%" %SYSTEM_ARGS% -c "import sys, sqlite3, venv; assert sys.version_info[:2] >= (3, 11)" >nul 2>nul
exit /b %errorlevel%

:failed
echo Startup failed. See the error above.
pause
exit /b 1
