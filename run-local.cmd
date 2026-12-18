@echo off
setlocal
if not defined CAPTION_PYTHON set "CAPTION_PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%CAPTION_PYTHON%" (
  echo Python not found at "%CAPTION_PYTHON%". See README.md.
  pause
  exit /b 1
)
if not defined HF_HOME set "HF_HOME=%~dp0.cache\huggingface"
set "npm_config_cache=%~dp0.cache\npm"
set "electron_config_cache=%~dp0.cache\electron"
call "%~dp0run-desktop.cmd"
exit /b %errorlevel%
