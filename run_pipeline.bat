@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
title PIPELINE
.venv\Scripts\python.exe -m pipeline.runner --loop
pause
