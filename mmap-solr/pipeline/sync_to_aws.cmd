@echo off
mode con: cols=80 lines=6
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0sync.ps1"
pause