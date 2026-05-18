@echo off
cd /d %~dp0
if not exist .venv (
  C:/Users/guene/AppData/Local/Programs/Python/Python313/python.exe -m venv .venv
)
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python run.py
