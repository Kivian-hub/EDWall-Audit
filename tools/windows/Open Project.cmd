@echo off
setlocal
pushd "%~dp0..\app" || exit /b 1
"%~dp0..\runtime\python.exe" -X utf8 -B -u -m tectum.audit.windows_projects Open
set "result=%errorlevel%"
popd
if not "%result%"=="0" pause
exit /b %result%
