@echo off
title The Last Firewall
rem --- le dossier du jeu : C:\TLF, sinon le dossier de ce .bat ---
if exist "C:\TLF\the_last_firewall.py" ( cd /d "C:\TLF" ) else ( cd /d "%~dp0" )
if not exist "the_last_firewall.py" (
    echo.
    echo   Fichier introuvable : the_last_firewall.py
    echo   Il doit etre dans C:\TLF ou dans le meme dossier que ce .bat
    echo   Dossier actuel : %CD%
    echo.
    pause
    exit /b 1
)

rem --- droits administrateur : on les demande nous-memes (fenetre UAC) ---
net session >nul 2>&1
if %errorlevel% NEQ 0 (
    echo   Demande des droits administrateur...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

where py >nul 2>&1
if %errorlevel%==0 ( py the_last_firewall.py  ) else ( python the_last_firewall.py  )
if errorlevel 1 pause
