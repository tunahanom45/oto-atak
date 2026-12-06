@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul || (echo Python bulunamadi. https://www.python.org/downloads/ adresinden kur, kurarken "Add python.exe to PATH" kutusunu isaretle. & pause & exit /b)
python -m pip install --quiet --disable-pip-version-check pynput websocket-client
start "" pythonw oto_atak.py
