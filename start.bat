@echo off
rem Nis RentACar: instalon paketat herën e parë, përgatit bazën dhe hap faqen.
cd /d "%~dp0backend"

if not exist .venv (
    echo Instalohen paketat e Python-it ...
    py -m venv .venv
    .venv\Scripts\python.exe -m pip install -r requirements.txt
)

.venv\Scripts\python.exe seed.py
start "" http://localhost:8000
.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
