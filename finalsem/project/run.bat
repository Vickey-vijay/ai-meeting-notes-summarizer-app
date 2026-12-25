@echo off
cd /d "%~dp0"
if not exist ".setup_ok" goto :not_ready
if not exist ".venv\Scripts\python.exe" goto :not_ready

rem Ollama normally starts with Windows. If it is not answering, start it and wait a moment.
curl -s -m 3 http://127.0.0.1:11434/api/tags >nul 2>&1
if errorlevel 1 (
  if exist "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe" (
    echo Starting Ollama...
    start "" "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe"
    timeout /t 8 /nobreak >nul
  )
)

rem ---- free port: start from the documented port, use the next free one if it is busy ----
set "PORT_WANTED=5000"
set "PORT=%PORT_WANTED%"
:findport
netstat -ano | findstr /R /C:":%PORT% .*LISTENING" >nul
if not errorlevel 1 (
  set /a PORT+=1
  if %PORT% LSS 5050 goto :findport
  echo.
  echo No free port was found between %PORT_WANTED% and 5049. Run stop.bat and try again.
  echo.
  pause
  exit /b 1
)
if not "%PORT%"=="%PORT_WANTED%" (
  echo.
  echo Port %PORT_WANTED% is busy, so the application uses port %PORT% instead.
  echo To free port %PORT_WANTED% run stop.bat in the project that uses it.
)

echo.
echo Starting Meeting Notes at http://127.0.0.1:%PORT%
echo Keep this window open while you use the app. To stop it close this window or double-click stop.bat.
echo.
set "STOP_WITH_WINDOW=1"
".venv\Scripts\python.exe" "%~dp0app.py"
if errorlevel 1 (
  echo.
  echo The app stopped with an error. Details are in app.log.
)
pause
exit /b 0

:not_ready
echo Setup has not been completed on this computer. Please double-click setup.bat first.
pause
exit /b 1
