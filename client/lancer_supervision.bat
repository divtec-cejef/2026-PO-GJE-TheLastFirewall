@echo off
title Centre de controle - ecran vitrine
rem ===========================================================================
rem  Ecran vitrine anime, a lancer sur le POSTE CLIENT (Windows 11, compte ATRE)
rem  face aux visiteurs. Il lit le jeu sur le serveur 192.168.100.51.
rem  Pas besoin de droits administrateur.  F11 : plein ecran / fenetre.
rem ===========================================================================
if exist "C:\TLF\supervision.py" ( cd /d "C:\TLF" ) else ( cd /d "%~dp0" )
if not exist "supervision.py" (
    echo.
    echo   Fichier introuvable : supervision.py
    echo   Il doit etre dans C:\TLF ou dans le meme dossier que ce .bat
    echo   Dossier actuel : %CD%
    echo.
    pause
    exit /b 1
)
where py >nul 2>&1
if %errorlevel%==0 ( py supervision.py ) else ( python supervision.py )
if errorlevel 1 pause
