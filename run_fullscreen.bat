@echo off
REM Fullscreen. Drag a video onto this file, or double-click to play 1.mp4.
cd /d "%~dp0"
set "VID=%~1"
if "%VID%"=="" set "VID=1.mp4"
python video_to_ascii.py "%VID%" --full
if errorlevel 1 pause
