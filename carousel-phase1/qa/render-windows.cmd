@echo off
setlocal
set "BUNDLE=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies"
set "NODE_PATH=%BUNDLE%\node\node_modules"
"%BUNDLE%\python\python.exe" -B "%~dp0..\preview.py"
if errorlevel 1 exit /b 1
"%BUNDLE%\node\bin\node.exe" "%~dp0capture.cjs"
if errorlevel 1 exit /b 1
"%BUNDLE%\python\python.exe" -B "%~dp0pairs.py"
exit /b %errorlevel%
