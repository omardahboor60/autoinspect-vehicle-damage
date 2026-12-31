@echo off
title AutoInspect AI
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\site.ps1" stop
set RESULT=%ERRORLEVEL%
echo.
pause
exit /b %RESULT%
