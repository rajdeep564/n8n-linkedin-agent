@echo off
setlocal
set "PY_BUNDLE=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if exist "%PY_BUNDLE%" (
  "%PY_BUNDLE%" -B "%~dp0replay_test.py"
) else (
  py -3 -B "%~dp0replay_test.py"
)
exit /b %errorlevel%
