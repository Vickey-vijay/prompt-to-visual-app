@echo off
setlocal EnableExtensions
cd /d "%~dp0"

if not exist "backend\.venv\Scripts\python.exe" goto :need_setup
if not exist "frontend\dist\index.html" goto :need_setup
if not exist ".env" goto :need_setup

findstr /b /c:"LLM_PROVIDER=ollama" ".env" >nul
if not errorlevel 1 (
    "backend\.venv\Scripts\python.exe" -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:11434',timeout=3)" >nul 2>&1
    if errorlevel 1 (
        echo NOTE: the offline model is selected but Ollama does not seem to be running. Start the Ollama app, then ask again.
        echo       The application starts anyway.
        echo.
    )
    goto :keyok
)
findstr /b /c:"GEMINI_API_KEY=" ".env" | findstr /v /c:"GEMINI_API_KEY=$" >nul
if errorlevel 1 (
    echo NOTE: no Gemini API key is saved in the .env file. You can log in, but drawing will fail until you add it.
    echo       To use the offline model instead, set LLM_PROVIDER=ollama in the .env file.
    echo.
)
:keyok

rem ---- free port: start from 8000, use the next free one if it is busy ----
set "PORT_WANTED=8000"
set "PORT=%PORT_WANTED%"
:findport
netstat -ano | findstr /R /C:":%PORT% .*LISTENING" >nul
if not errorlevel 1 (
    set /a PORT+=1
    if %PORT% LSS 8050 goto :findport
    echo.
    echo  No free port was found between %PORT_WANTED% and 8049. Run stop.bat and try again.
    echo.
    pause
    exit /b 1
)
if not "%PORT%"=="%PORT_WANTED%" (
    echo.
    echo  Port %PORT_WANTED% is busy, so the application uses port %PORT% instead.
    echo  To free port %PORT_WANTED% run stop.bat in the project that uses it.
)

echo.
echo  Prompt-to-Visual Chat App is starting at http://127.0.0.1:%PORT%
echo  Keep this window open while you use it. To stop the application close this window or double-click stop.bat.
echo.
if not defined NO_BROWSER start "" /b cmd /c "ping -n 4 127.0.0.1 >nul & start http://127.0.0.1:%PORT%"
set "STOP_WITH_WINDOW=1"
"backend\.venv\Scripts\python.exe" -m uvicorn app.main:app_factory --factory --app-dir "%~dp0backend" --host 127.0.0.1 --port %PORT%
echo.
echo  The application has stopped. If this was not expected, read data\app.log for the reason.
goto :end

:need_setup
echo.
echo  Setup has not been completed yet. Double-click setup.bat first, then run.bat again.
:end
echo.
pause
endlocal
