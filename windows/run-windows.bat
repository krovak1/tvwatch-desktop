@echo off
cd /d "%~dp0.."
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% -m pip install --user PyQt6
%PY% run.py
