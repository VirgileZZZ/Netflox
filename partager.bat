@echo off
rem ======================================================================
rem  Netflox - partage de la bibliotheque
rem
rem  Double-clic : choisis "local" (ta box) ou "internet" (un lien public).
rem  Ou directement :  partager.bat local   /   partager.bat internet
rem
rem  Tout l'affichage (logo, etapes, lien, QR code, ligne en direct) est
rem  dessine par outils\partager.py. Ce fichier trouve Python, prepare la
rem  fenetre, et garde le message final lisible avant de se fermer.
rem ======================================================================
setlocal EnableExtensions
chcp 65001 >nul
title Netflox - Partage
cd /d "%~dp0"

rem le caractere ESC, pour les couleurs (Windows 10 et plus)
for /f %%e in ('echo prompt $E^| cmd') do set "ESC=%%e"

rem un python.exe pose dans ce dossier ne doit jamais passer pour le vrai
set "NoDefaultCurrentDirectoryInExePath=1"

rem Python : celui du PATH s'il marche vraiment (l'alias du Microsoft Store
rem ne fait qu'ouvrir le Store), sinon le lanceur py.
set "PY="
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>&1 && set "PY=python"
if not defined PY py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>&1 && set "PY=py -3"
if not defined PY goto sans_python

%PY% -X utf8 "outils\partager.py" %*
set "CODE=%ERRORLEVEL%"

echo.
if not "%CODE%"=="0" goto erreur
echo    %ESC%[90mPartage termine. Une touche pour fermer cette fenetre.%ESC%[0m
pause >nul
exit /b 0

:erreur
echo    %ESC%[93m!%ESC%[0m  %ESC%[1mLe partage s'est arrete sur une erreur%ESC%[0m %ESC%[90m(code %CODE%)%ESC%[0m
echo       %ESC%[90mLe detail est juste au-dessus. Une touche pour fermer.%ESC%[0m
pause >nul
exit /b %CODE%

:sans_python
echo.
echo    %ESC%[1;38;2;255;77;141mnetflo%ESC%[38;2;124;92;255mx%ESC%[0m  %ESC%[90mpartage de la bibliotheque%ESC%[0m
echo.
echo    %ESC%[93m!%ESC%[0m  %ESC%[1mPython est introuvable sur ce PC.%ESC%[0m
echo.
echo       Installe-le en une ligne, dans un terminal :
echo          %ESC%[96mwinget install Python.Python.3.13%ESC%[0m
echo       ou depuis %ESC%[96mpython.org%ESC%[0m %ESC%[90m(coche "Add python.exe to PATH")%ESC%[0m,
echo       puis relance partager.bat.
echo.
echo    %ESC%[90mUne touche pour fermer.%ESC%[0m
pause >nul
exit /b 1
