@echo off
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /r /c:"127.0.0.1:8770 .*LISTENING"') do (
  taskkill /PID %%p /F >nul 2>&1
  echo stopped PID %%p
)
