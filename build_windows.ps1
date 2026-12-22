$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

Write-Host 'PIXELS - Windows build' -ForegroundColor Cyan
Write-Host 'This creates an unsigned build. Windows may still show SmartScreen warnings.'

py -3 -m venv .venv
if (!(Test-Path '.venv\\Scripts\\python.exe')) { throw 'Could not create Python environment.' }
$python = Join-Path $PSScriptRoot '.venv\\Scripts\\python.exe'
& $python -m pip install --upgrade pip
& $python -m pip install pyinstaller pynput

# onedir is intentionally used instead of onefile: it avoids the self-extracting
# executable pattern that can trigger more heuristic antivirus warnings.
& $python -m PyInstaller --noconfirm --clean --windowed --onedir --name PIXELS --collect-all pynput PIXELS.py

if (!(Test-Path 'dist\\PIXELS\\PIXELS.exe')) { throw 'Build did not produce dist\\PIXELS\\PIXELS.exe' }
Write-Host ''
Write-Host 'Build complete: dist\\PIXELS\\PIXELS.exe' -ForegroundColor Green
Write-Host 'Keep the whole dist\\PIXELS folder together when sharing the app.'
Get-FileHash 'dist\\PIXELS\\PIXELS.exe' -Algorithm SHA256
