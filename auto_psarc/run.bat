@echo off
REM Quick run script - just drag and drop an MP3 onto this file
REM Or run: run.bat "path\to\song.mp3" "Artist" "Title"

if "%~1"=="" (
    echo Usage: run.bat "path\to\song.mp3" [Artist] [Title]
    echo.
    echo Or just drag and drop an MP3 file onto this script!
    pause
    exit /b 1
)

set ARTIST=%~2
set TITLE=%~3

if "%ARTIST%"=="" set ARTIST=Unknown Artist
if "%TITLE%"=="" set TITLE=%~n1

cd /d "%~dp0"
python main.py "%~1" --artist "%ARTIST%" --title "%TITLE%"

echo.
pause
