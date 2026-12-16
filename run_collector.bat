@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
title COLLECTOR
.venv\Scripts\python.exe -m collector.bot_fallback
pause
