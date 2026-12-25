@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "LOG=%~dp0setup.log"
echo ==== setup started %date% %time% ==== > "%LOG%"

if /I "%~1"=="--reset" (
    echo Removing the virtual environment, node_modules and the built site ...
    if exist "backend\.venv" rmdir /s /q "backend\.venv"
    if exist "frontend\node_modules" rmdir /s /q "frontend\node_modules"
    if exist "frontend\dist" rmdir /s /q "frontend\dist"
    echo Reset done. Continuing with a fresh setup.
    echo reset done >> "%LOG%"
)

echo.
echo [1/5] Checking Python ...
python --version >> "%LOG%" 2>&1
if errorlevel 1 goto :no_python
python -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >> "%LOG%" 2>&1
if errorlevel 1 goto :old_python
for /f "delims=" %%v in ('python --version') do echo       %%v found.

echo [2/5] Checking Node.js ...
node --version >> "%LOG%" 2>&1
if errorlevel 1 goto :no_node
call npm --version >> "%LOG%" 2>&1
if errorlevel 1 goto :no_node
for /f "delims=" %%v in ('node --version') do echo       Node %%v found.
where ffmpeg >nul 2>&1
if errorlevel 1 (
    echo       NOTE: ffmpeg was not found. Videos need it. Install it from https://ffmpeg.org/download.html and add it to PATH.
    echo       ffmpeg missing >> "%LOG%"
) else (
    echo       ffmpeg found.
)
where ollama >nul 2>&1
if errorlevel 1 (
    echo       NOTE: Ollama was not found. It is only needed for the offline model. Get it from https://ollama.com
    echo       ollama missing >> "%LOG%"
) else (
    echo       Ollama found. For the offline model run once: ollama pull llama3.2:3b
)

echo [3/5] Setting up the Python environment ...
if not exist "backend\.venv\Scripts\python.exe" (
    python -m venv "backend\.venv" >> "%LOG%" 2>&1
    if errorlevel 1 goto :venv_failed
)
set /a TRY=0
:pip_retry
set /a TRY+=1
"backend\.venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r "backend\requirements.txt" >> "%LOG%" 2>&1
if errorlevel 1 (
    if %TRY% lss 3 (
        echo       Download problem, trying again ^(%TRY% of 3^) ...
        ping -n 6 127.0.0.1 >nul
        goto :pip_retry
    )
    goto :pip_failed
)
echo       Python packages installed.

echo [4/5] Preparing the settings file ...
if not exist ".env" copy /y ".env.example" ".env" >nul
set "KEYARG="
set "GEMINI_KEY_INPUT="
"backend\.venv\Scripts\python.exe" setup_env.py > "%TEMP%\ptv_env.txt" 2>> "%LOG%"
set /p ENVSTATE=<"%TEMP%\ptv_env.txt"
if "%ENVSTATE%"=="KEY_MISSING" (
    echo.
    echo       The Gemini API key is not set yet. Get a free one at https://aistudio.google.com/apikey
    set /p GEMINI_KEY_INPUT="      Paste the key here and press Enter (or just press Enter to add it later): "
    if defined GEMINI_KEY_INPUT "backend\.venv\Scripts\python.exe" setup_env.py "%GEMINI_KEY_INPUT%" > "%TEMP%\ptv_env.txt" 2>> "%LOG%"
    set "GEMINI_KEY_INPUT="
    set /p ENVSTATE=<"%TEMP%\ptv_env.txt"
)
if "%ENVSTATE%"=="KEY_MISSING" (
    echo       No key saved. Open the file .env in this folder, write your key after GEMINI_API_KEY= and save it.
) else (
    echo       Settings file is ready.
)

echo [5/5] Building the web pages ...
pushd frontend
set /a TRY=0
:npm_retry
set /a TRY+=1
call npm install --no-audit --no-fund >> "%LOG%" 2>&1
if errorlevel 1 (
    if %TRY% lss 3 (
        echo       Download problem, trying again ^(%TRY% of 3^) ...
        ping -n 6 127.0.0.1 >nul
        goto :npm_retry
    )
    popd
    goto :npm_failed
)
call npm run build >> "%LOG%" 2>&1
if errorlevel 1 (
    popd
    goto :build_failed
)
popd
echo       Web pages built.

echo.
echo ============================================================
echo  SETUP FINISHED. Now double-click run.bat to start the app.
echo ============================================================
echo setup finished OK >> "%LOG%"
goto :end

:no_python
echo.
echo  PROBLEM: Python was not found.
echo  FIX: Install Python 3.11 from https://www.python.org/downloads/ , tick "Add python.exe to PATH" on the first screen,
echo       then double-click setup.bat again.
goto :failed
:old_python
echo.
echo  PROBLEM: Your Python is older than 3.10.
echo  FIX: Install Python 3.11 from https://www.python.org/downloads/ , tick "Add python.exe to PATH", then run setup.bat again.
goto :failed
:no_node
echo.
echo  PROBLEM: Node.js was not found.
echo  FIX: Install the LTS version from https://nodejs.org , accept the defaults, then run setup.bat again.
goto :failed
:venv_failed
echo.
echo  PROBLEM: The Python environment could not be created.
echo  FIX: Run setup.bat --reset to start clean. If it fails again, keep the file setup.log and ask whoever gave you the app for help.
goto :failed
:pip_failed
echo.
echo  PROBLEM: The Python packages could not be installed (3 tries).
echo  FIX: Check the internet connection and run setup.bat again. If it fails again, keep the file setup.log and ask whoever gave you the app for help.
goto :failed
:npm_failed
echo.
echo  PROBLEM: The web packages could not be installed (3 tries).
echo  FIX: Check the internet connection and run setup.bat again. To start clean, run setup.bat --reset.
goto :failed
:build_failed
echo.
echo  PROBLEM: The web pages could not be built.
echo  FIX: Run setup.bat --reset. If it fails again, keep the file setup.log and ask whoever gave you the app for help.
goto :failed

:failed
echo setup FAILED >> "%LOG%"
echo.
echo ============================================================
echo  SETUP DID NOT FINISH. Read the message above, fix it, and run setup.bat again.
echo ============================================================
:end
echo.
pause
endlocal
