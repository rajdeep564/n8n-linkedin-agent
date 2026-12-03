@echo off
setlocal
set "BUNDLE=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies"
set "NODE_PATH=%BUNDLE%\node\node_modules"
set "JOURNAL_PYTHON=%BUNDLE%\python\python.exe"
"%BUNDLE%\node\bin\node.exe" "%~dp0export-final.cjs"
exit /b %errorlevel%
