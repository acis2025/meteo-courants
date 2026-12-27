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

title Fabrication Google Play - Meteo Marine Tunisie
echo ================================================================
echo   Meteo Marine Tunisie - version GOOGLE PLAY (fichier .aab)
echo   L'APK habituel (build_android.bat) ne change pas.
echo ================================================================
if not exist "%CLE%" (
  echo ERREUR : cle Play absente. Lancez d'abord creer_cle_play.bat
  pause & exit /b 1
)
set PY=
for %%v in (3.12 3.13 3.11) do (
  if not defined PY ( py -%%v-64 -c "import sys" >nul 2>&1 && set "PY=py -%%v-64" )
)
rem Python installe sans le lanceur "py" (cas du Dell : Python313 dans AppData) : chemin direct
if not defined PY for %%v in (312 313 311) do (
  if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python%%v\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python%%v\python.exe"
)
if not defined PY for %%v in (312 313 311) do (
  if not defined PY if exist "%ProgramFiles%\Python%%v\python.exe" set PY="%ProgramFiles%\Python%%v\python.exe"
)
if not defined PY (
  echo ERREUR : Python 3.11 a 3.13 absent. Lancez d'abord build_android.bat une fois.
  pause & exit /b 1
)
echo Python utilise : %PY%
rem Briefcase 0.4.7 + toga-android 0.5.7 : versions de la fabrication reussie des 20-21/11 sur le Dell
rem (Briefcase 0.4.8 : modele qui exige Material Components -> « attr/colorOnPrimary not found »)
%PY% -m pip install "briefcase==0.4.7" || (echo ERREUR pip & pause & exit /b 1)
pushd "%PROJET%"
%PY% android\preparer_android.py play || (popd & pause & exit /b 1)
%PY% "%ICI%preparer_play.py" "%PROJET%" || (popd & pause & exit /b 1)
cd android_play_build
taskkill /f /im java.exe >nul 2>&1
%PY% -m briefcase create android || (echo ERREUR creation & popd & pause & exit /b 1)
%PY% patch_retour.py build
%PY% -m briefcase build android || (echo ERREUR compilation & popd & pause & exit /b 1)
%PY% -m briefcase package android -p aab || (echo ERREUR paquet & popd & pause & exit /b 1)
set "AAB="
for %%f in (dist\*.aab) do set "AAB=%%~ff"
if not defined AAB (
  echo ERREUR : aucun fichier .aab dans android_play_build\dist
  popd & pause & exit /b 1
)
if not defined JBIN (
  echo ERREUR : jarsigner introuvable.
  popd & pause & exit /b 1
)
echo.
echo Signature avec la cle Play : tapez le MOT DE PASSE de la cle quand il est demande.
"%JBIN%jarsigner.exe" -sigalg SHA256withRSA -digestalg SHA-256 -keystore "%CLE%" "%AAB%" "%ALIAS%" || (echo ERREUR signature : le fichier est fabrique mais pas signe. Relancez seulement android_play\signer_play.bat & popd & pause & exit /b 1)
"%JBIN%jarsigner.exe" -verify "%AAB%" >nul || (echo ERREUR : signature non valide & popd & pause & exit /b 1)
popd
if not exist "%PROJET%\PLAY" mkdir "%PROJET%\PLAY"
copy /y "%AAB%" "%PROJET%\PLAY\MeteoMarineTN_Play.aab" >nul
type "%PROJET%\android_play_build\PLAY.txt"
echo.
echo ================================================================
echo   OK : %PROJET%\PLAY\MeteoMarineTN_Play.aab
echo   A envoyer dans Google Play Console (Test ferme, puis Production).
echo   Ce fichier n'est pas a donner aux clients : ils installent depuis le Play Store.
echo ================================================================
pause
