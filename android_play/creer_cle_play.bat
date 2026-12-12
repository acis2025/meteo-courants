@echo off
chcp 65001 >nul
setlocal EnableExtensions
set "ICI=%~dp0"
rem --- dossier du projet MeteoMarineTN (celui qui contient android\preparer_android.py)
set "PROJET=%~1"
if not defined PROJET for %%d in ("%USERPROFILE%\Desktop\MeteoMarineTN_complet\MeteoMarineTN" "%USERPROFILE%\Bureau\MeteoMarineTN_complet\MeteoMarineTN" "%USERPROFILE%\Documents\MeteoMarineTN" "%USERPROFILE%\Desktop\MeteoMarineTN" "%USERPROFILE%\Bureau\MeteoMarineTN" "%USERPROFILE%\OneDrive\Documents\MeteoMarineTN" "%USERPROFILE%\OneDrive\Bureau\MeteoMarineTN" "C:\MeteoMarineTN") do (
  if not defined PROJET if exist "%%~d\admin\debug.keystore" if exist "%%~d\android\preparer_android.py" set "PROJET=%%~d"
)
if not defined PROJET for %%d in ("%USERPROFILE%\Desktop\MeteoMarineTN_complet\MeteoMarineTN" "%USERPROFILE%\Documents\MeteoMarineTN" "%USERPROFILE%\Desktop\MeteoMarineTN") do (
  if not defined PROJET if exist "%%~d\android\preparer_android.py" set "PROJET=%%~d"
)
if not defined PROJET set /p "PROJET=Chemin du dossier MeteoMarineTN : "
if not exist "%PROJET%\android\preparer_android.py" (
  echo ERREUR : projet MeteoMarineTN introuvable : %PROJET%
  pause & exit /b 1
)
rem --- cle Google Play : admin\cle_google_play.jks (creee le 12/12 ; l'ancienne cle_publication_play.jks du 21/11
rem     n'est plus utilisee : mot de passe oublie, jamais envoyee a Google ; gardee sans l'effacer)
set "CLE=%PROJET%\admin\cle_google_play.jks"
set "ALIAS=upload"
rem --- outils Java (keytool, jarsigner) : JAVA_HOME, sinon le Java installe par Briefcase, sinon le PATH
set "JBIN="
if defined JAVA_HOME if exist "%JAVA_HOME%\bin\jarsigner.exe" set "JBIN=%JAVA_HOME%\bin\"
if not defined JBIN for /d %%d in ("C:\jdk-*" "%ProgramFiles%\Java\jdk*" "%ProgramFiles%\Eclipse Adoptium\jdk*" "%ProgramFiles%\Microsoft\jdk*") do if exist "%%~d\bin\jarsigner.exe" set "JBIN=%%~d\bin\"
if not defined JBIN if exist "%LOCALAPPDATA%\BeeWare\briefcase\Cache\tools" for /r "%LOCALAPPDATA%\BeeWare\briefcase\Cache\tools" %%j in (jarsigner.exe) do (
  if not defined JBIN if exist "%%~j" set "JBIN=%%~dpj"
)
if not defined JBIN for /f "delims=" %%j in ('where jarsigner 2^>nul') do (
  if not defined JBIN set "JBIN=%%~dpj"
)

title Cle de signature Google Play - Meteo Marine Tunisie
echo ================================================================
echo   Creation de la cle de signature GOOGLE PLAY (une seule fois)
echo   Autorisee par l'utilisateur le 11/12/2026, pour le Play Store SEULEMENT.
echo   Les cles des codes et des mises a jour en ligne ne changent pas.
echo ================================================================
if exist "%CLE%" (
  echo La cle Play existe deja : %CLE%
  echo Elle n'est JAMAIS remplacee. Rien a faire.
  pause & exit /b 0
)
if not defined JBIN (
  echo ERREUR : Java introuvable. Lancez d'abord build_android.bat une fois ^(il installe Java^).
  pause & exit /b 1
)
if not exist "%PROJET%\admin" mkdir "%PROJET%\admin"
echo.
echo Choisissez un MOT DE PASSE (au moins 8 caracteres).
echo ECRIVEZ-LE SUR PAPIER MAINTENANT : sans lui, plus aucune mise a jour sur Google Play.
echo Il est demande 2 fois ; les caracteres ne s'affichent pas, c'est normal.
echo Il sera demande a chaque envoi sur Google Play. Ne l'envoyez a personne.
echo.
"%JBIN%keytool.exe" -genkeypair -v -keystore "%CLE%" -storetype PKCS12 -alias "%ALIAS%" -keyalg RSA -keysize 4096 -validity 10000 -dname "CN=A.C.I.S Marine, OU=Meteo Marine, O=A.C.I.S Marine, L=Sfax, C=TN"
if not exist "%CLE%" (
  echo ERREUR : la cle n'a pas ete creee.
  pause & exit /b 1
)
echo.
echo ================================================================
echo   OK : %CLE%
echo   1. COPIEZ-LA TOUT DE SUITE sur une cle USB (avec admin\debug.keystore).
echo   2. Ne la mettez JAMAIS sur GitHub, WhatsApp ou chez un client.
echo   3. Sans elle ou sans son mot de passe : plus de mise a jour sur Google Play
echo      (il faudrait demander a Google de la changer).
echo ================================================================
pause
