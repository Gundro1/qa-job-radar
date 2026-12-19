@echo off
REM QA Job Radar - collects QA / testing jobs and opens today's report (Windows).
cd /d "%~dp0"
python radar.py %*
set "OUT=%RADAR_OUT%"
if "%OUT%"=="" set "OUT=%~dp0reports"
for /f "delims=" %%f in ('dir /b /o-d "%OUT%\QA_Jobs_*.html" 2^>nul') do (
  start "" "%OUT%\%%f"
  goto :done
)
:done
