@echo off
title Remise a zero du reseau
rem --- restaurer_reseau.ps1 : dans C:\TLF, sinon dans le dossier de ce .bat ---
if exist "C:\TLF\restaurer_reseau.ps1" ( cd /d "C:\TLF" ) else ( cd /d "%~dp0" )
if not exist "restaurer_reseau.ps1" (
    echo.
    echo   Fichier introuvable : restaurer_reseau.ps1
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

powershell -NoProfile -ExecutionPolicy Bypass -File "%CD%\restaurer_reseau.ps1"
