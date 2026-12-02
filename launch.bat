@echo off
rem Takken 2027 study app - local server (close this window to stop)
title Takken 2027 study app
chcp 65001 >nul
cd /d "%~dp0"
set "PY="
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PY for %%P in (python.exe py.exe) do if not defined PY set "PY=%%~$PATH:P"
if not defined PY (
  echo Python was not found.
  pause
  exit /b 1
)
"%PY%" "%~dp0tools\serve.py"
if errorlevel 1 pause
