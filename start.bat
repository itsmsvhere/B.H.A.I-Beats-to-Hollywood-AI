@echo off
rem B.H.A.I launcher for Windows: double-click this file.
rem First run: creates a private Python environment in .venv and installs the packages (about a minute).
rem Later runs: start straight away. Packages are reinstalled only when requirements.txt changes.
setlocal EnableExtensions
title B.H.A.I
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PY=py -3"
if defined PY goto :havepython
where python >nul 2>nul && python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PY=python"
if defined PY goto :havepython
goto :nopython

:havepython
if exist ".venv\Scripts\python.exe" goto :venvready
echo.
echo   Setting up B.H.A.I for the first time. This takes about a minute...
%PY% -m venv .venv
if errorlevel 1 goto :venvfail

:venvready
fc /b requirements.txt ".venv\bhai-requirements.txt" >nul 2>nul
if not errorlevel 1 goto :run
echo   Installing packages...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 goto :pipfail
copy /y requirements.txt ".venv\bhai-requirements.txt" >nul

:run
".venv\Scripts\python.exe" run.py %*
if errorlevel 1 pause
exit /b

:nopython
echo.
echo   B.H.A.I needs Python 3.10 or newer.
echo   Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH",
echo   then double-click start.bat again.
echo.
pause
exit /b 1

:venvfail
echo.
echo   Could not create the Python environment in the .venv folder.
echo   Delete the .venv folder if it exists, then double-click start.bat again.
echo.
pause
exit /b 1

:pipfail
echo.
echo   Installing packages failed. Check your internet connection, then double-click start.bat again.
echo   (Behind a proxy? Set HTTPS_PROXY first.)
echo.
pause
exit /b 1
