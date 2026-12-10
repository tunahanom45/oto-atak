@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Python'u bul: once "python", sonra "py" baslaticisi, sonra olagan kurulum klasorleri
rem (yeni "Python install manager" kurulumlari %LOCALAPPDATA%\Python\pythoncore-3.x klasorundedir;
rem  Windows'un Store kisayolu "python" calismaz; PATH'e eklenmemis kurulumlar da bulunur)
set PY=
set PYW=
python -c "import sys" >nul 2>nul && set PY=python
if defined PY where pythonw >nul 2>nul && set PYW=pythonw
if not defined PY py -3 -c "import sys" >nul 2>nul && set PY=py -3
if defined PY if not defined PYW where pyw >nul 2>nul && set PYW=pyw -3
if not defined PY for /d %%D in ("%LOCALAPPDATA%\Python\pythoncore-3*" "%LOCALAPPDATA%\Programs\Python\Python3*" "%ProgramFiles%\Python3*" "C:\Python3*") do if exist "%%~D\python.exe" (
  set PY="%%~D\python.exe"
  set PYW="%%~D\pythonw.exe"
)
if not defined PY (
  echo Python bulunamadi.
  echo Acilan sayfadan Python'u indir, kurarken ilk ekrandaki "Add python.exe to PATH" kutusunu isaretle.
  echo Kurulum bitince bu dosyayi yeniden ac.
  start "" https://www.python.org/downloads/
  pause
  exit /b
)
%PY% -m pip install --quiet --disable-pip-version-check pynput websocket-client
if defined PYW (
  start "" %PYW% oto_atak.py --kopya=4
) else (
  start "" %PY% oto_atak.py --kopya=4
)
