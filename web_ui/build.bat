@echo off
setlocal

set "DIST_DIR=dist"
set "TARGET_DIR=..\static"

if not exist "node_modules\.bin\vite.cmd" (
    echo [ERROR] Missing node_modules\.bin\vite.cmd
    echo [ERROR] Install dependencies in Windows CMD or PowerShell first:
    echo         npm install
    exit /b 1
)

call npm run build
if errorlevel 1 (
    echo [ERROR] Frontend build failed.
    exit /b 1
)

echo Copying build output to %TARGET_DIR%...
if exist "%TARGET_DIR%" rmdir /s /q "%TARGET_DIR%"
if not exist "%TARGET_DIR%" mkdir "%TARGET_DIR%"
xcopy "%DIST_DIR%\*" "%TARGET_DIR%" /E /Y /I >nul
if errorlevel 1 (
    echo [ERROR] Copy failed.
    exit /b 1
)

echo Build completed.
endlocal
