@echo off
title Poste de supervision (poste client)
rem --- superviseur.py : dans C:\TLF, sinon dans le dossier de ce .bat ---
if exist "C:\TLF\superviseur.py" ( cd /d "C:\TLF" ) else ( cd /d "%~dp0" )
if not exist "superviseur.py" (
    echo.
    echo   Fichier introuvable : superviseur.py
    echo   Il doit etre dans C:\TLF ou dans le meme dossier que ce .bat
    echo   Dossier actuel : %CD%
    echo.
    pause
    exit /b 1
)

rem pas besoin de droits administrateur : ce poste ne fait que des tests reseau
where py >nul 2>&1
if %errorlevel%==0 ( py superviseur.py ) else ( python superviseur.py )
if errorlevel 1 pause
