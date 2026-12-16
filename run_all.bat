@echo off
chcp 65001 >nul
cd /d "%~dp0"
start "COLLECTOR" cmd /c run_collector.bat
timeout /t 3 >nul
start "ADMIN-BOT" cmd /c run_bot.bat
timeout /t 3 >nul
start "PIPELINE" cmd /c run_pipeline.bat
timeout /t 8 >nul
