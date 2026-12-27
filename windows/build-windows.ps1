# Sestavi TVWatch.exe (PyInstaller), pribali ffmpeg a (pokud je Inno Setup) vyrobi instalator.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
$V = "6.1"
$py = if (Get-Command py -ErrorAction SilentlyContinue) { "py" } else { "python" }
& $py -m venv .venv-build
$vpy = ".\.venv-build\Scripts\python.exe"
& $vpy -m pip install --upgrade pip
& $vpy -m pip install PyQt6 certifi pyinstaller
& $vpy -m PyInstaller --noconfirm --clean --windowed --name TVWatch --icon tvwatch.ico `
    --add-data "tvwatch.png;." --add-data "tvwatch.ico;." --add-data "tvwatch/tvwatch.svg;tvwatch" run.py

# ffmpeg (gyan.dev, obsahuje AMF / NVENC / QSV / libx265)
$zip = "ffmpeg-release-essentials.zip"
if (-not (Test-Path $zip)) {
    Invoke-WebRequest -Uri "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip" -OutFile $zip
}
Remove-Item ffmpeg-tmp -Recurse -Force -ErrorAction SilentlyContinue
Expand-Archive $zip -DestinationPath ffmpeg-tmp -Force
$ff = Get-ChildItem ffmpeg-tmp -Recurse -Filter ffmpeg.exe | Select-Object -First 1
New-Item -ItemType Directory -Force "dist\TVWatch\ffmpeg\bin" | Out-Null
Copy-Item $ff.FullName "dist\TVWatch\ffmpeg\bin\ffmpeg.exe"
Get-ChildItem ffmpeg-tmp -Recurse -Include LICENSE*,README* | Select-Object -First 2 | Copy-Item -Destination "dist\TVWatch\ffmpeg\" -ErrorAction SilentlyContinue

Compress-Archive -Path "dist\TVWatch\*" -DestinationPath "TVWatch-$V-portable.zip" -Force
Write-Host "Hotovo: TVWatch-$V-portable.zip"

# Instalator: NSIS (pruvodce s volbami) - preferovany; Inno Setup jako zaloha
New-Item -ItemType Directory -Force "installer" | Out-Null
$nsis = @("${env:ProgramFiles(x86)}\NSIS\makensis.exe", "$env:ProgramFiles\NSIS\makensis.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if ($nsis) { & $nsis "windows\tvwatch.nsi"; Write-Host "Instalator (NSIS): installer\TVWatch-$V-setup.exe" }
elseif ($iscc) { & $iscc "windows\tvwatch.iss"; Write-Host "Instalator (Inno Setup): installer\TVWatch-$V-setup.exe" }
else { Write-Host "NSIS ani Inno Setup nenalezen - instalator preskocen (portable zip je hotovy). Nainstalujte NSIS: winget install NSIS.NSIS" }
