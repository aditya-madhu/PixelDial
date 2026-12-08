@echo off
setlocal
cd /d "%~dp0" || exit /b 1
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $env:PSModulePath=$PSHOME+'\Modules;'+$env:PSModulePath; $ProgressPreference='SilentlyContinue'; $zip=Join-Path $env:TEMP ('pixeldial-engine-'+[guid]::NewGuid()+'.zip'); try { Invoke-WebRequest -UseBasicParsing 'https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-20220424-windows.zip' -OutFile $zip; if ((Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash -ne 'abc02804e17982a3be33675e4d471e91ea374e65b70167abc09e31acb412802d') { throw 'Engine archive did not pass its integrity check.' }; Expand-Archive -LiteralPath $zip -DestinationPath engine -Force } finally { Remove-Item -LiteralPath $zip -ErrorAction SilentlyContinue }"
if errorlevel 1 (
    echo Setup failed. See README.md for manual installation.
    pause
    exit /b 1
)
echo Engine installed. Open Start.cmd or refresh PixelDial.
pause
exit /b 0
