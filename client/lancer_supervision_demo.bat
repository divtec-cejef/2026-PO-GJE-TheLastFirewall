@echo off
title Centre de controle - DEMO sans serveur
rem  Meme ecran vitrine, mais avec une partie simulee : pour tester l'ecran
rem  ou animer le stand si le serveur est eteint.
if exist "C:\TLF\supervision.py" ( cd /d "C:\TLF" ) else ( cd /d "%~dp0" )
if not exist "supervision.py" (
    echo   Fichier introuvable : supervision.py
    pause
    exit /b 1
)
where py >nul 2>&1
if %errorlevel%==0 ( py supervision.py --demo ) else ( python supervision.py --demo )
if errorlevel 1 pause
