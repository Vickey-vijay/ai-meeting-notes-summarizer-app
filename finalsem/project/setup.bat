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
echo [1/6] Checking Python 3.10 or newer...
set "PY="
python -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1 && set "PY=python"
if not defined PY (
  py -3 -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1 && set "PY=py -3"
)
if not defined PY goto :no_python
echo Python found: %PY% >> "%LOG%"
echo       OK

echo.
echo [2/6] Creating the environment and installing the packages...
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
".venv\Scripts\python.exe" -c "import flask, docx, reportlab, requests, dotenv, faster_whisper" >> "%LOG%" 2>&1
if errorlevel 1 goto :pip_failed
echo       OK

echo.
echo [3/6] Checking for an NVIDIA graphics card...
where nvidia-smi >nul 2>&1
if errorlevel 1 (
  echo       No NVIDIA card found. The processor will be used, which is slower.
  echo No NVIDIA card >> "%LOG%"
) else (
  call :gpu_install
)

echo.
echo [4/6] Checking ffmpeg...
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
echo [5/6] Checking Ollama and the notes model...
set "OLLAMA_EXE="
where ollama >nul 2>&1 && set "OLLAMA_EXE=ollama"
if not defined OLLAMA_EXE if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA_EXE=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if not defined OLLAMA_EXE (
  set /a PROBLEMS+=1
  echo       MISSING: Ollama is not installed.
  echo       Fix: install Ollama from https://ollama.com/download then run setup.bat again.
  echo Ollama missing >> "%LOG%"
  goto :step6
)
curl -s -m 3 http://127.0.0.1:11434/api/tags >nul 2>&1
if not errorlevel 1 goto :ollama_up
echo       Ollama is not running. Starting it...
echo Starting Ollama >> "%LOG%"
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe" (
  start "" "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe"
) else (
  start "" /b "!OLLAMA_EXE!" serve
)
set /a WAITS=0
:wait_ollama
timeout /t 3 /nobreak >nul
curl -s -m 3 http://127.0.0.1:11434/api/tags >nul 2>&1
if not errorlevel 1 goto :ollama_up
set /a WAITS+=1
if !WAITS! lss 10 goto :wait_ollama
echo       WARNING: Ollama did not answer after 30 seconds. Setup continues, but the model download may fail.
echo Ollama not answering >> "%LOG%"
:ollama_up
for /f "tokens=1,* delims==" %%A in ('".venv\Scripts\python.exe" -m meetingnotes.hardware') do (
  if "%%A"=="OLLAMA" set "OLLAMA_MODEL=%%B"
  if "%%A"=="WHISPER" set "WHISPER_SIZE=%%B"
  if "%%A"=="NOTE" echo       %%B
)
echo       Notes model for this laptop: !OLLAMA_MODEL!
set /a TRIES=0
:pull_try
set /a TRIES+=1
"!OLLAMA_EXE!" pull !OLLAMA_MODEL! >> "%LOG%" 2>&1
if errorlevel 1 (
  if !TRIES! lss 3 (
    echo       Download problem, trying again ^(!TRIES! of 3^)...
    timeout /t 5 /nobreak >nul
    goto :pull_try
  )
  set /a PROBLEMS+=1
  echo       FAILED: the model !OLLAMA_MODEL! could not be downloaded.
  echo       Fix: check the internet connection, make sure Ollama is running, then run setup.bat again.
  echo Ollama pull failed >> "%LOG%"
) else (
  echo       OK
)

:step6
echo.
echo [6/6] Downloading the speech model...
".venv\Scripts\python.exe" scripts\prepare_models.py >> "%LOG%" 2>&1
if errorlevel 1 (
  set /a PROBLEMS+=1
  echo       FAILED: the speech model could not be downloaded.
  echo       Fix: check the internet connection and run setup.bat again. This needs the internet only once.
  echo Whisper download failed >> "%LOG%"
) else (
  echo       OK
)
if not exist ".env" copy /y ".env.example" ".env" >nul

echo.
if !PROBLEMS! gtr 0 (
  echo ==== Setup finished, but !PROBLEMS! thing^(s^) above must be fixed before the app works. ====
  echo ==== Details are in setup.log ====
  echo Setup finished with problems >> "%LOG%"
  pause
  exit /b 1
)
echo ok> ".setup_ok"
echo ==== Setup finished. No internet is needed from now on. Double-click run.bat to start the app. ====
echo Setup finished OK >> "%LOG%"
pause
exit /b 0

:gpu_install
set /a GTRIES=0
:gpu_try
set /a GTRIES+=1
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements-gpu.txt >> "%LOG%" 2>&1
if errorlevel 1 (
  if !GTRIES! lss 3 (
    echo       Download problem, trying again ^(!GTRIES! of 3^)...
    timeout /t 5 /nobreak >nul
    goto :gpu_try
  )
  echo       WARNING: the graphics card libraries could not be installed. The processor will be used.
  echo GPU libs failed >> "%LOG%"
  exit /b 0
)
echo       OK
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
