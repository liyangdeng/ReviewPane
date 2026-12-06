@echo off
setlocal
cd /d "%~dp0"
if defined VIRTUAL_ENV (
  set "selected_python=%VIRTUAL_ENV%\Scripts\python.exe"
  goto selected
)
if defined CONDA_PREFIX (
  set "selected_python=%CONDA_PREFIX%\python.exe"
  goto selected
)
if exist ".venv" (
  set "selected_python=%CD%\.venv\Scripts\python.exe"
  goto selected
)
echo Set up a venv or Conda environment first using the commands in README.md.
pause
exit /b 1
:selected
"%selected_python%" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
if errorlevel 1 (
  echo The selected environment is invalid or uses Python older than 3.10. Recreate it as described in README.md.
  pause
  exit /b 1
)
"%selected_python%" app.py %*
:done
set "result=%errorlevel%"
pause
exit /b %result%
