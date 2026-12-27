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
rem     27/12 : mot de passe oublie -> 2e cle cle_google_play_2.jks (reinitialisation demandee a Google)
if exist "%PROJET%\admin\cle_google_play_2.jks" set "CLE=%PROJET%\admin\cle_google_play_2.jks"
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

title Signature Google Play - Meteo Marine Tunisie
echo ================================================================
echo   Signature du fichier Google Play deja fabrique (sans refaire la fabrication)
echo ================================================================
if not exist "%CLE%" (
  echo ERREUR : cle absente : %CLE%
  echo Lancez d'abord android_play\creer_cle_play.bat
  pause & exit /b 1
)
if not defined JBIN (
  echo ERREUR : jarsigner introuvable.
  pause & exit /b 1
)
set "AAB="
for %%f in ("%PROJET%\android_play_build\dist\*.aab") do set "AAB=%%~ff"
if not defined AAB (
  echo ERREUR : aucun .aab dans android_play_build\dist : lancez android_play\build_play.bat
  pause & exit /b 1
)
echo Fichier : %AAB%
echo.
echo Tapez le MOT DE PASSE de la cle Google Play (les caracteres ne s'affichent pas), puis Entree.
"%JBIN%jarsigner.exe" -sigalg SHA256withRSA -digestalg SHA-256 -keystore "%CLE%" "%AAB%" "%ALIAS%" || (echo ERREUR signature & pause & exit /b 1)
"%JBIN%jarsigner.exe" -verify "%AAB%" >nul || (echo ERREUR : signature non valide & pause & exit /b 1)
if not exist "%PROJET%\PLAY" mkdir "%PROJET%\PLAY"
copy /y "%AAB%" "%PROJET%\PLAY\MeteoMarineTN_Play.aab" >nul
type "%PROJET%\android_play_build\PLAY.txt"
echo.
echo ================================================================
echo   OK : %PROJET%\PLAY\MeteoMarineTN_Play.aab
echo   A envoyer dans Google Play Console (Test ferme).
echo ================================================================
pause
