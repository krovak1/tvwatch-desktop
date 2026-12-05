# Sestavi online instalator TV Watch (NSIS): program + PyQt6 jsou uvnitr, Python 3.12 se stahne pri instalaci.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
$o = "windows\online"
Remove-Item "$o\stage", "$o\out" -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force "$o\stage\app", "$o\stage\lib", "$o\out" | Out-Null
Copy-Item -Recurse tvwatch "$o\stage\app\tvwatch"
Copy-Item run.py, tvwatch.png, tvwatch.ico "$o\stage\app\"
Get-ChildItem "$o\stage\app" -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
$py = if (Get-Command py -ErrorAction SilentlyContinue) { "py" } else { "python" }
& $py -m pip install --target "$o\stage\lib" --only-binary=:all: --platform win_amd64 --implementation cp --python-version 3.12 PyQt6
if ($LASTEXITCODE -ne 0) { throw "pip install PyQt6 selhal ($LASTEXITCODE)" }
$nsis = @("${env:ProgramFiles(x86)}\NSIS\makensis.exe", "$env:ProgramFiles\NSIS\makensis.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $nsis) { throw "NSIS nenalezen (winget install NSIS.NSIS)" }
Push-Location $o
& $nsis -V2 tvwatch-setup.nsi
if ($LASTEXITCODE -ne 0) { throw "makensis selhal ($LASTEXITCODE)" }
Pop-Location
if (-not (Test-Path "$o\out\TVWatch-*-setup.exe")) { throw "Instalator nevznikl" }
Get-ChildItem "$o\out"
