@echo off

rem Define ESCchar to use in ANSI escape sequences
rem https://stackoverflow.com/questions/2048509/how-to-echo-with-different-colors-in-the-windows-command-line
for /F "delims=#" %%E in ('"prompt #$E# & for %%E in (1) do rem"') do set "ESCchar=%%E"

for /f "tokens=2 delims==" %%a in ('wmic OS Get localdatetime /value') do set "dt=%%a"
set "YY=%dt:~2,2%" & set "YYYY=%dt:~0,4%" & set "MM=%dt:~4,2%" & set "DD=%dt:~6,2%"
set "DATESTAMP=%YYYY%-%MM%-%DD%"
for /f %%i in ('git rev-list HEAD --count') do (set REVISION=%%i)
echo REV.%REVISION% %DATESTAMP%

echo 	.ASCII /REV.%REVISION% %DATESTAMP%/ > VERSIO.MAC

@if exist ELCOD1.LST del ELCOD1.LST
@if exist ELCOD1.OBJ del ELCOD1.OBJ
@if exist ELCOD1.MAP del ELCOD1.MAP
@if exist ELCODE.SAV del ELCODE.SAV
@if exist ELCODE.COD del ELCODE.COD
@if exist ELCODE.LZS del ELCODE.LZS
@if exist ELBOOT.LST del ELBOOT.LST
@if exist ELBOOT.OBJ del ELBOOT.OBJ
@if exist ELBOOT.SAV del ELBOOT.SAV
@if exist ELITE.SAV del ELITE.SAV
@if exist ELHUD.raw del ELHUD.raw
@if exist ELHUD.LZS del ELHUD.LZS

REM HUD picture: neon-cockpit.png -> ELHUD.raw (Neon 2bpp) -> ELHUD.LZS
python tools\png2raw.py neon-cockpit.png ELHUD.raw
if errorlevel 1 (
  echo ======= HUD CONVERSION FAILED =======
  goto :Failed
)
tools\lzsa3.exe ELHUD.raw ELHUD.LZS
if errorlevel 1 goto :Failed
dir /-c ELHUD.LZS|findstr /R /C:"ELHUD.LZS"
REM ELHUD.LZS as .BYTE data, included at the end of ELBOOT.MAC
python tools\bin2mac.py ELHUD.LZS ELHUD.MAC HUDLZS
if errorlevel 1 goto :Failed

tools\macro11.exe ELCOD1.MAC -l ELCOD1.lst -o ELCOD1.obj -rt11 -se -ysl 32 -yus
if errorlevel 1 goto :Failed
findstr /RC:"^[ABDEILMNOPQRTUZ\*] " ELCOD1.LST
if %errorlevel%==0 goto :Failed
echo ELCOD1 COMPILED SUCCESSFULLY

tools\pclink11.exe /VERBOSITY:1 ELCOD1.obj /MAP /EXECUTE:ELCOD1.SAV
if errorlevel 1 (
  echo ======= LINK FAILED =======
  goto :Failed
)
for /f "delims=" %%a in ('findstr /B "Undefined globals" ELCOD1.MAP') do set "undefg=%%a"
if not "%undefg%"=="" (
  echo ======= LINK FAILED: Undefined globals =======
  goto :Failed
)
echo ELCOD1 LINKED SUCCESSFULLY

REM Get ELCOD1.SAV code size and cut off parts we don't need
for /f "delims=" %%a in ('findstr /RC:"High limit = " ELCOD1.MAP') do set "codesizew=%%a"
set "codesizew=%codesizew:~49,5%"
REM echo Code limit %codesizew% words
set /a codesize="%codesizew% * 2"
powershell gc ELCOD1.SAV -Encoding byte -TotalCount %codesize% ^| sc ELCODE.CO0 -Encoding byte
set /a codesize="%codesize% - 1024"
powershell gc ELCODE.CO0 -Encoding byte -Tail %codesize% ^| sc ELCODE.COD -Encoding byte
del ELCODE.CO0
REM echo Code size %codesize% bytes
dir /-c ELCODE.COD|findstr /R /C:"ELCODE.COD"

tools\lzsa3.exe ELCODE.COD ELCODE.LZS
dir /-c ELCODE.LZS|findstr /R /C:"ELCODE.LZS"
call :FileSize ELCODE.LZS
set "codelzsize=%fsize%"
REM echo Compressed size %codelzsize%

rem Reuse VERSIO.MAC to pass parameters into ELBOOT.MAC
echo ELLZSZ = %codelzsize%. >> VERSIO.MAC

REM echo Compiling ELBOOT
tools\macro11.exe ELBOOT.MAC -l ELBOOT.lst -o ELBOOT.obj -rt11 -se -m SYSMAC.SML
if errorlevel 1 goto :Failed
findstr /RC:"^[ABDEILMNOPQRTUZ\*] " ELBOOT.lst
if %errorlevel%==0 goto :Failed
echo ELBOOT COMPILED SUCCESSFULLY

tools\pclink11.exe /VERBOSITY:1 ELBOOT.obj /MAP /EXECUTE:ELBOOT.SAV

for /f "delims=" %%a in ('findstr /B "Undefined globals" ELBOOT.MAP') do set "undefg=%%a"
if "%undefg%"=="" (
  echo ELBOOT LINKED SUCCESSFULLY
) ELSE (
  echo ======= LINK FAILED =======
  goto :Failed
)

rename ELBOOT.SAV ELITE.SAV
dir /-c ELITE.SAV|findstr /R /C:"ELITE.SAV"

echo %ESCchar%[92mSUCCESS%ESCchar%[0m
exit

:Failed
@echo off
echo %ESCchar%[91mFAILED%ESCchar%[0m
exit /b

:FileSize
set fsize=%~z1
exit /b 0
