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
rem Ilk acilista masaustune kisayol koy
if not exist "%~dp0kisayol_tamam.txt" (
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut([Environment]::GetFolderPath('Desktop')+'\PC Fish.lnk'); $s.TargetPath='%~f0'; $s.WorkingDirectory='%~dp0'; $s.WindowStyle=7; $s.Save()" >nul 2>nul
  echo ok> "%~dp0kisayol_tamam.txt"
)
%PY% -m pip install --quiet --disable-pip-version-check pynput pillow numpy opencv-python
if defined PYW (
  start "" %PYW% pc_fish.py
) else (
  start "" %PY% pc_fish.py
)
