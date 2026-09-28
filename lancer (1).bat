@echo off
title The Last Firewall
cd /d "%~dp0"
net session >nul 2>&1
if %errorlevel% NEQ 0 (
    echo.
    echo   ATTENTION : clic droit ^> Executer en tant qu administrateur
    echo.
    pause
)
where py >nul 2>&1
if %errorlevel%==0 ( py the_last_firewall.py ) else ( python the_last_firewall.py )
pause
