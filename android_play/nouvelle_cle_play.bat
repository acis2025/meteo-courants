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
set "CLE=%PROJET%\admin\cle_google_play_2.jks"
set "PEM=%PROJET%\PLAY\certificat_nouvelle_cle.pem"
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

title Nouvelle cle Google Play - Meteo Marine Tunisie
echo ================================================================
echo   NOUVELLE cle d'importation Google Play (mot de passe oublie)
echo   Les anciennes cles sont gardees. Les codes clients ne changent pas.
echo ================================================================
if not defined JBIN (
  echo ERREUR : Java introuvable.
  pause & exit /b 1
)
if not exist "%PROJET%\PLAY" mkdir "%PROJET%\PLAY"
if exist "%CLE%" goto export
echo.
echo 1. ECRIVEZ D'ABORD le nouveau mot de passe SUR PAPIER (8 caracteres ou plus, sans accent).
echo 2. Tapez-le ensuite ici en le LISANT sur le papier.
echo    Les caracteres ne s'affichent pas, c'est normal. Ne l'envoyez a personne.
echo.
choice /c O /m "Mot de passe ecrit sur papier ? Appuyez sur O"
echo.
"%JBIN%keytool.exe" -genkeypair -v -keystore "%CLE%" -storetype PKCS12 -alias "%ALIAS%" -keyalg RSA -keysize 4096 -validity 10000 -dname "CN=A.C.I.S Marine, OU=Meteo Marine, O=A.C.I.S Marine, L=Sfax, C=TN"
if not exist "%CLE%" (
  echo ERREUR : la cle n'a pas ete creee. Relancez ce fichier.
  pause & exit /b 1
)
:export
echo.
echo ---- Verification : retapez le mot de passe (certificat pour Google) ----
if exist "%PEM%" del "%PEM%"
"%JBIN%keytool.exe" -exportcert -rfc -keystore "%CLE%" -alias "%ALIAS%" -file "%PEM%"
if errorlevel 1 goto rate
if not exist "%PEM%" goto rate
echo.
echo ---- Signature de l'appli deja fabriquee : encore une fois le mot de passe ----
set "AAB="
for %%f in ("%PROJET%\android_play_build\dist\*.aab") do set "AAB=%%~ff"
if not defined AAB (
  echo ERREUR : appli fabriquee introuvable. La cle et le certificat sont bons.
  pause & exit /b 1
)
"%JBIN%jarsigner.exe" -sigalg SHA256withRSA -digestalg SHA-256 -keystore "%CLE%" "%AAB%" "%ALIAS%"
if errorlevel 1 goto rate
copy /y "%AAB%" "%PROJET%\PLAY\MeteoMarineTN_Play.aab" >nul
echo.
echo ================================================================
echo   OK - nouvelle cle : %CLE%
echo   Certificat pour Google : %PEM%
echo   Appli signee : %PROJET%\PLAY\MeteoMarineTN_Play.aab
echo.
echo   COPIEZ cle_google_play_2.jks SUR UNE CLE USB et gardez le papier ailleurs.
echo ================================================================
pause
exit /b 0
:rate
echo.
choice /c ON /m "Mot de passe refuse. Reessayer ? O = oui, N = non"
if errorlevel 2 exit /b 1
goto export
