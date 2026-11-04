@echo off
rem Double-click on Windows to start the laptop helper. Leave the window open.
rem The first time it asks for your site address, then remembers it.
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 (
  echo uv is not installed. See https://docs.astral.sh/uv/ and try again.
  pause
  exit /b 1
)
uv run --group laptop python laptop/helper.py
echo The helper has stopped.
pause
