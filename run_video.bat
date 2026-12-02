@echo off
REM Drag any video/GIF onto this file, or just double-click to play 1.mp4.
cd /d "%~dp0"
python hand_video.py %*
if errorlevel 1 pause
