@echo off
setlocal

cd /d %~dp0

if exist .venv\Scripts\python.exe (
  set PYTHON_EXE=.venv\Scripts\python.exe
) else (
  set PYTHON_EXE=python
)

if "%BROWSER_TYPE%"=="" set BROWSER_TYPE=edge
if "%NOT_HEADLESS%"=="" set NOT_HEADLESS=True
if "%GATHER.BROWSER_PROFILE_DIR%"=="" set "GATHER.BROWSER_PROFILE_DIR=E:\Projects\GovNewsDigest\apps\we-mp-rss\data\browser_profile_edge"

echo Using Python: %PYTHON_EXE%
echo BROWSER_TYPE=%BROWSER_TYPE%
echo NOT_HEADLESS=%NOT_HEADLESS%
echo GATHER.BROWSER_PROFILE_DIR=%GATHER.BROWSER_PROFILE_DIR%

if /I "%BROWSER_TYPE%"=="edge" (
  echo Using system Edge channel, skipping playwright browser install.
) else (
  %PYTHON_EXE% -m playwright install %BROWSER_TYPE%
  if errorlevel 1 exit /b 1
)

%PYTHON_EXE% main.py -job True -init True
