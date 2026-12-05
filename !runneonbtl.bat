@echo off
set rt11dsk=C:\bin\rt11dsk

del x-neonbtl\Elite.dsk
@if exist "x-neonbtl\Elite.dsk" (
  echo.
  echo ####### FAILED to delete old disk image file #######
  exit /b
)
copy x-neonbtl\SystemOrig.dsk Elite.dsk
%rt11dsk% a Elite.dsk ELITE.SAV
%rt11dsk% a Elite.dsk ELCODE.LZS
move Elite.dsk x-neonbtl\Elite.dsk

@if not exist "x-neonbtl\Elite.dsk" (
  echo ####### ERROR disk image file not found #######
  exit /b
)

start x-neonbtl\neonbtl.exe /faststart:15
