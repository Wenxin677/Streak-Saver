@echo off
rem Double-click on Windows, once. Sets everything up: the laptop packages,
rem starting the helper at every login, the screenshots the bot needs, and opens
rem the Settings page so its Connect button works. Run it again to repair.
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 (
  echo uv is not installed. See https://docs.astral.sh/uv/ and try again.
  pause
  exit /b 1
)
uv run --group laptop python laptop/helper.py install
pause
