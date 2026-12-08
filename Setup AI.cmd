@echo off
cd /d "%~dp0"
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $zip=Join-Path $env:TEMP ('pixeldial-engine-'+[guid]::NewGuid()+'.zip'); try { Invoke-WebRequest -UseBasicParsing 'https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-20220424-windows.zip' -OutFile $zip; Expand-Archive -LiteralPath $zip -DestinationPath engine -Force } finally { Remove-Item -LiteralPath $zip -ErrorAction SilentlyContinue }"
if errorlevel 1 (echo Download failed. See README.md for manual setup.) else (echo Engine installed. Open Start.cmd or refresh PixelDial.)
pause
