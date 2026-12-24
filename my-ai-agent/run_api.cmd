@echo off
title AI Agent Client
cd /d "%~dp0"
set AGENT_API_URL=http://127.0.0.1:8000/v1/agent
set AGENT_API_KEY=mening-kalitim
py client\agent.py
pause
