@echo off
title Installation du serveur
rem --- le dossier du jeu : C:\TLF, sinon le dossier de ce .bat ---
if exist "C:\TLF\setup_serveur.ps1" ( cd /d "C:\TLF" ) else ( cd /d "%~dp0" )
if not exist "setup_serveur.ps1" (
    echo.
    echo   Fichier introuvable : setup_serveur.ps1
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

powershell -NoProfile -ExecutionPolicy Bypass -File setup_serveur.ps1
