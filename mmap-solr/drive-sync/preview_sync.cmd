@echo off
mode con: cols=100 lines=30
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0sync\sync.ps1" -Preview
pause
