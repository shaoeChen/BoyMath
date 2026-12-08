@echo off
rem BoyMath FastAPI 服務啟動（開機自啟，由 Startup\BoyMath.vbs 呼叫）
cd /d D:\python\BoyMath
if not exist logs mkdir logs
echo [%date% %time%] BoyMath service starting (port 8001) >> logs\startup.log
uv run uvicorn app.main:app --host 0.0.0.0 --port 8001 >> logs\uvicorn.log 2>&1
echo [%date% %time%] BoyMath service exited with code %ERRORLEVEL% >> logs\startup.log
