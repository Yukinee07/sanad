@echo off
cd /d "%~dp0"
if not exist web\dist\index.html (
  call npm --prefix web install
  call npm --prefix web run build
)
uv run --no-dev python -m app %*
pause
