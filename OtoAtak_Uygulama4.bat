@echo off
chcp 65001 >nul
rem DORDUNCU OYUN (Oto Atak 4, port 9225): oyunu "uygulama" gorunumunde (sekmesiz, adres cubugu olmadan) arka planda da tus alabilen pencerede acar.
rem Ayri profil kullanir: oyuna bu pencerede bir kez yeniden giris yapman gerekir.
set PROFIL=%LOCALAPPDATA%\OtoAtakTarayici4
set ADRES=https://coreoflife.net
set BAYRAK=--remote-debugging-port=9225 --remote-allow-origins=* --user-data-dir="%PROFIL%" --disable-backgrounding-occluded-windows --disable-renderer-backgrounding --disable-background-timer-throttling --disable-features=CalculateNativeWinOcclusion,Translate,MediaRouter,OptimizationHints,AutofillServerCommunication --disable-extensions --disable-sync --disable-background-networking --disable-component-update --disable-default-apps --no-first-run
set T=
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set T="%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if not defined T if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" set T="%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if not defined T if exist "%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe" set T="%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"
if not defined T if exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" set T="%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
if not defined T if exist "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" set T="%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
if not defined T (echo Chrome ya da Edge bulunamadi. & pause & exit /b)
start "" %T% %BAYRAK% --app=%ADRES%
