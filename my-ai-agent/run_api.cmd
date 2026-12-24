@echo off
title AI API Server
cd /d "%~dp0"
set MY_AI_API_KEY=mening-kalitim
py -m uvicorn api.server:app --host 127.0.0.1 --port 8000 --reload
pause
