@echo off
cd /d "%~dp0"
wscript launch-hidden.vbs
for /l %%i in (1,1,30) do (
  curl -s -m 5 http://127.0.0.1:8770/health >nul 2>&1 && echo ok && exit /b 0
  powershell -NoProfile -Command "Start-Sleep -Seconds 2" >nul
)
echo "service not responding - check logs\service.log"
exit /b 1
