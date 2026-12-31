@echo off
setlocal

:: PowerShell nutzen, um ein Dateiauswahlfenster zu öffnen
for /f "delims=" %%I in ('powershell -Command "Add-Type -AssemblyName System.Windows.Forms; $f = New-Object System.Windows.Forms.OpenFileDialog; $f.Filter = 'Video Dateien (*.mp4;*.mkv;*.avi)|*.mp4;*.mkv;*.avi|Alle Dateien (*.*)|*.*'; $f.Title = 'Waehle ein Video zum Komprimieren oder Schneiden'; [void]$f.ShowDialog(); if ($f.FileName) { Write-Output $f.FileName }"') do set "INPUT_FILE=%%I"

:: Prüfen, ob eine Datei ausgewählt wurde
if "%INPUT_FILE%"=="" (
    echo Keine Datei ausgewaehlt. Vorgang abgebrochen.
    pause
    exit /b
)

:: Pfad, Dateiname und Endung voneinander trennen
for %%A in ("%INPUT_FILE%") do (
    set "FILE_DIR=%%~dpA"
    set "FILE_NAME=%%~nA"
    set "FILE_EXT=%%~xA"
)

:: Anfangs- und Endzeit im CMD-Fenster abfragen
echo.
echo Schneiden (optional): Lass die Felder leer und druecke Enter, um nichts zu schneiden.
echo Format-Beispiel fuer 2 Min 35 Sek: 00:02:35
echo.
set /p START_TIME="Startzeit eingeben (z.B. 00:00:10): "
set /p END_TIME="Endzeit eingeben   (z.B. 00:02:35): "

:: Modus abfragen
echo.
echo Modus waehlen:
echo   [Enter] = Neu komprimieren (CRF 23, kleiner, bildgenauer Schnitt)
echo   [c]     = Verlustfrei schneiden (-c copy, blitzschnell, keine Neuberechnung)
echo.
set /p MODE="Auswahl (Enter oder c): "

:: FFmpeg Zeit-Parameter dynamisch zusammenbauen
set "TIME_ARGS="
if not "%START_TIME%"=="" set "TIME_ARGS=-ss %START_TIME%"
if not "%END_TIME%"=="" set "TIME_ARGS=%TIME_ARGS% -to %END_TIME%"

:: Codec-Parameter und Dateinamen-Endung je nach Modus setzen
if /i "%MODE%"=="c" (
    set "TIME_ARGS=-noaccurate_seek %TIME_ARGS%"
    set "CODEC_ARGS=-c copy -avoid_negative_ts make_zero"
    set "SUFFIX=_cut"
    set "ACTION=Schneide verlustfrei"
) else (
    set "CODEC_ARGS=-vcodec libx264 -crf 23"
    set "SUFFIX=_small"
    set "ACTION=Komprimiere"
)

set "OUTPUT_FILE=%FILE_DIR%%FILE_NAME%%SUFFIX%%FILE_EXT%"

:: FFmpeg Befehl ausführen
echo.
echo %ACTION%: "%INPUT_FILE%"
echo Speichere als: "%OUTPUT_FILE%"
echo.
ffmpeg %TIME_ARGS% -i "%INPUT_FILE%" %CODEC_ARGS% "%OUTPUT_FILE%"

echo.
echo Fertig!
pause