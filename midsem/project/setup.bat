@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"
set "LOG=setup.log"
set "PROBLEMS=0"
echo ==== Setup started %date% %time% ==== > "%LOG%"

if /i "%~1"=="--reset" (
  echo Reset: removing the old environment so it is built again from scratch...
  if exist ".venv" rmdir /s /q ".venv"
  if exist ".setup_ok" del /q ".setup_ok"
  echo Reset done. >> "%LOG%"
)
if exist ".setup_ok" del /q ".setup_ok"

echo.
echo [1/4] Checking Python 3.10 or newer...
set "PY="
python -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1 && set "PY=python"
if not defined PY (
  py -3 -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1 && set "PY=py -3"
)
if not defined PY goto :no_python
echo Python found: %PY% >> "%LOG%"
echo       OK

echo.
echo [2/4] Creating the environment and installing the packages...
if not exist ".venv\Scripts\python.exe" (
  %PY% -m venv .venv >> "%LOG%" 2>&1
  if errorlevel 1 goto :venv_failed
)
set /a TRIES=0
:pip_try
set /a TRIES+=1
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt >> "%LOG%" 2>&1
if errorlevel 1 (
  if !TRIES! lss 3 (
    echo       Download problem, trying again ^(!TRIES! of 3^)...
    timeout /t 5 /nobreak >nul
    goto :pip_try
  )
  goto :pip_failed
)
".venv\Scripts\python.exe" -c "import flask, docx, reportlab, requests, dotenv" >> "%LOG%" 2>&1
if errorlevel 1 goto :pip_failed
echo       OK

echo.
echo [3/4] Checking ffmpeg...
where ffmpeg >nul 2>&1
if errorlevel 1 (
  set /a PROBLEMS+=1
  echo       MISSING: ffmpeg is not installed.
  echo       Fix: open Command Prompt and run   winget install Gyan.FFmpeg
  echo            then close this window, open a new one and run setup.bat again.
  echo ffmpeg missing >> "%LOG%"
) else (
  echo       OK
)

echo.
echo [4/4] Checking the API key file...
if not exist ".env" copy /y ".env.example" ".env" >nul
findstr /r /c:"^GEMINI_API_KEY=..*" ".env" >nul 2>&1
if errorlevel 1 (
  set /a PROBLEMS+=1
  echo       MISSING: no Gemini key in the .env file.
  echo       Fix: open the file named .env in this folder with Notepad, put your key after
  echo            GEMINI_API_KEY=   save it, then run setup.bat again.
  echo Gemini key missing >> "%LOG%"
) else (
  echo       OK
)

echo.
if !PROBLEMS! gtr 0 (
  echo ==== Setup finished, but !PROBLEMS! thing^(s^) above must be fixed before the app works. ====
  echo ==== Details are in setup.log ====
  echo Setup finished with problems >> "%LOG%"
  pause
  exit /b 1
)
echo ok> ".setup_ok"
echo ==== Setup finished. Now double-click run.bat to start the app. ====
echo Setup finished OK >> "%LOG%"
pause
exit /b 0

:no_python
echo       MISSING: Python 3.10 or newer was not found.
echo       Fix: install Python from https://www.python.org/downloads/ and tick "Add python.exe to PATH"
echo            on the first screen, then run setup.bat again.
echo Python missing >> "%LOG%"
pause
exit /b 1

:venv_failed
echo       FAILED: could not create the Python environment.
echo       Fix: run   setup.bat --reset   to delete the half-built environment and build it again.
echo venv failed >> "%LOG%"
pause
exit /b 1

:pip_failed
echo       FAILED: the packages could not be installed after 3 tries.
echo       Fix: check the internet connection and run setup.bat again. If it keeps failing,
echo            run   setup.bat --reset   and send the file setup.log to your guide.
echo pip failed >> "%LOG%"
pause
exit /b 1
