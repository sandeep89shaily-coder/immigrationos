@echo off
setlocal
rem Experimental IMM5476 native XFA check - fictional data only.
rem Uses a process-scoped script bypass. Does not change system policy.
rem If a file is dragged onto this .cmd, use that exact path; otherwise
rem PowerShell looks in the user's common local folders for a SHA-matched PDF.
cd /d "%~dp0.."
where dotnet >nul 2>&1
if errorlevel 1 (
  echo ERROR: .NET SDK not found. Install .NET 8 SDK, then retry.
  pause
  exit /b 2
)
where python >nul 2>&1
if errorlevel 1 (
  echo ERROR: Python not found. Install Python 3.12, then retry.
  pause
  exit /b 2
)
if "%~1"=="" (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_imm5476_native_trial.ps1"
) else (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_imm5476_native_trial.ps1" -OfficialBlank "%~1"
)
set "RESULT=%ERRORLEVEL%"
echo.
if "%RESULT%"=="0" (
  echo Technical subset completed. Adobe and IRCC compatibility remain unverified.
) else (
  echo Test did not pass. Copy the error and any JSON diagnostic report.
)
pause
exit /b %RESULT%
