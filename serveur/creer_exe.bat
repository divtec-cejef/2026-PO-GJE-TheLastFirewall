@echo off
setlocal
title Creation de TheLastFirewall.exe
rem ===========================================================================
rem  Fabrique TheLastFirewall.exe a partir de the_last_firewall.py.
rem  A lancer sur un PC Windows avec Python et Internet.
rem  L'exe est une VERSION DEMO : il ne modifie RIEN sur l'ordinateur ou on
rem  le lance (aucune commande, aucun port, pas besoin d'administrateur).
rem  Le vrai jeu du serveur reste lance par lancer.bat.
rem  (aucune parenthese dans les messages : elles cassent les blocs IF de cmd)
rem ===========================================================================
cd /d "%~dp0"
if not exist "the_last_firewall.py" if exist "C:\TLF\the_last_firewall.py" cd /d "C:\TLF"
if not exist "the_last_firewall.py" goto :pas_de_jeu

rem --- quel Python ? py.exe d'abord, sinon python.exe ---
set "PY="
where py >nul 2>&1 && set "PY=py"
if not defined PY where python >nul 2>&1 && set "PY=python"
if not defined PY goto :pas_de_python
echo.
echo   Python utilise :
%PY% --version

echo.
echo   1/4  Verification de pip...
%PY% -m pip --version >nul 2>&1
if errorlevel 1 %PY% -m ensurepip --upgrade
%PY% -m pip --version >nul 2>&1
if errorlevel 1 goto :pas_de_pip

echo.
echo   2/4  Installation de PyInstaller, Internet requis...
%PY% -m pip install --upgrade --disable-pip-version-check pyinstaller
if errorlevel 1 %PY% -m pip install --user --upgrade --disable-pip-version-check pyinstaller
%PY% -m PyInstaller --version >nul 2>&1
if errorlevel 1 goto :pas_de_pyinstaller

echo.
echo   3/4  Compilation, 1 a 3 minutes...
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --name TheLastFirewall --add-data "fond_accueil.png;." the_last_firewall.py
if not exist "dist\TheLastFirewall.exe" goto :echec_compilation

echo.
echo   4/4  Copie de l'exe a cote du jeu...
copy /y "dist\TheLastFirewall.exe" "TheLastFirewall.exe" >nul
rmdir /s /q build >nul 2>&1
rmdir /s /q dist >nul 2>&1
del /q TheLastFirewall.spec >nul 2>&1
echo.
echo   [OK] TheLastFirewall.exe est pret dans %CD%
echo   Double-clic dessus : version demo, rien n'est modifie sur le PC,
echo   pas besoin d'administrateur. Copiable sur n'importe quel PC Windows.
echo   Les scores et les votes restent dans ce dossier.
echo.
pause
exit /b 0

:pas_de_jeu
echo.
echo   [KO] the_last_firewall.py introuvable : mettez ce .bat dans C:\TLF
goto :fin_ko

:pas_de_python
echo.
echo   [KO] Python est introuvable : installez Python 3 depuis python.org,
echo        en cochant "Add python.exe to PATH", puis relancez.
goto :fin_ko

:pas_de_pip
echo.
echo   [KO] pip est absent et n'a pas pu etre installe.
echo        Reinstallez Python depuis python.org en gardant l'option pip.
goto :fin_ko

:pas_de_pyinstaller
echo.
echo   [KO] PyInstaller n'a pas pu etre installe : pas d'Internet ?
echo        Si le jeu a ete coupe sans passer par Quitter, le serveur garde
echo        le faux DNS du jeu : lancez d'abord restaurer_reseau.bat,
echo        puis relancez ce fichier.
goto :fin_ko

:echec_compilation
echo.
echo   [KO] La compilation a echoue : lisez les lignes rouges ci-dessus.
echo        Si l'antivirus a supprime l'exe, autorisez le dossier C:\TLF.
goto :fin_ko

:fin_ko
echo.
echo   Le jeu reste utilisable normalement avec lancer.bat.
echo.
pause
exit /b 1
