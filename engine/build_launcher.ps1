$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$paths = @((Join-Path $root '.venv\Scripts\python.exe'), (Join-Path $root 'runtime\python\python.exe'))
$local = Join-Path $root 'runtime\python-path.txt'
if (Test-Path -LiteralPath $local -PathType Leaf) {
    $paths += (Get-Content -LiteralPath $local -Raw -Encoding UTF8).Trim()
}
$python = $paths | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Leaf) } | Select-Object -First 1
if (-not $python) {throw 'Create .venv or set runtime\python-path.txt before building.'}
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
Push-Location -LiteralPath $root
try {
    [void][IO.Directory]::CreateDirectory((Join-Path $root 'runtime'))
    $snippet = @'
from PIL import Image
import pymupdf as f
with f.open('web/mark.svg') as d:
    b=d[0].get_pixmap(matrix=f.Matrix(8,8),alpha=True)
    im=Image.frombytes('RGBA',(b.width,b.height),b.samples)
    im.save('runtime/mark.ico',sizes=[(s,s)for s in (16,20,24,32,40,48,64,96,128,256)])
'@
    & $python -B -X utf8 -c $snippet
    if ($LASTEXITCODE -ne 0) {throw 'Icon generation failed'}
    $launcher = ([char]0x5370).ToString() + [char]0x9875 + '.exe'
    & $csc /nologo /target:winexe /platform:x64 /optimize+ /codepage:65001 /reference:System.Windows.Forms.dll /win32icon:runtime\mark.ico "/out:$launcher" engine\Launcher.cs
    if ($LASTEXITCODE -ne 0) {throw 'Launcher build failed'}
    Get-Item -LiteralPath $launcher | Select-Object FullName,Length
} finally { Pop-Location }
