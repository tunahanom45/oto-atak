@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Python gercekten kurulu mu? (Windows'un Store kisayolu "python" calismaz, hata verir)
python -c "import sys" >nul 2>nul
if errorlevel 1 (
  echo Python kurulu degil.
  echo Acilan sayfadan Python'u indir, kurarken ilk ekrandaki "Add python.exe to PATH" kutusunu isaretle.
  echo Kurulum bitince bu dosyayi yeniden ac.
  start "" https://www.python.org/downloads/
  pause
  exit /b
)
python -m pip install --quiet --disable-pip-version-check pynput websocket-client
where pythonw >nul 2>nul
if errorlevel 1 (
  start "" python oto_atak.py --ikinci
) else (
  start "" pythonw oto_atak.py --ikinci
)
