# YinYe PDF | PowerShell 5.1+ | Windows x64
& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    $revision = 'fe66ffd044dff8ff27320100a9c02a944d5bf565'
    $entryHash = 'cef8387b1612972b4ee70dc06d0b5919a6d66e5e69ffe4606501f9401aee3922'
    $sourceHash = '2fe202f56768127b864ac21301eefea7ffb7ae3e1f7ca511bc5e79897cb4f6fa'
    $uvHash = '4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f'
    $mode = if ($env:YINYE_MODE) { $env:YINYE_MODE.ToLowerInvariant() } else { 'offline' }
    if ($mode -notin 'offline','full','colab','both') { throw 'Use offline, full, colab or both.' }
    if ($env:OS -ne 'Windows_NT' -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64') {
        throw 'Open 64-bit PowerShell on Windows x64. On macOS/Linux use install.sh.'
    }
    $root = if ($env:YINYE_HOME) { $env:YINYE_HOME } else { Join-Path $HOME '.yinye' }
    if ($root -notmatch '^[A-Za-z]:[\\/]') { throw 'YINYE_HOME must be an absolute local path.' }
    $root = [IO.Path]::GetFullPath($root)
    $marker = Join-Path $root '.yinye-install'
    if (Test-Path -LiteralPath $marker -PathType Leaf) {
        if ((Get-Content -LiteralPath $marker -Raw).Trim() -cne 'yinye-v1') { throw 'Invalid install marker.' }
    } else {
        if ((Test-Path -LiteralPath $root) -and (Get-ChildItem -LiteralPath $root -Force | Select-Object -First 1)) {
            throw 'Use an empty YINYE_HOME directory.'
        }
        [void][IO.Directory]::CreateDirectory($root)
        [IO.File]::WriteAllText($marker, 'yinye-v1')
    }

    function Confirm-YinYeFile($path, $expected) {
        if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $expected) {
            throw "Checksum failed: $path"
        }
    }
    function Receive-YinYeFile($url, $path) {
        for ($attempt = 1; $attempt -le 3; $attempt++) {
            try {
                Invoke-WebRequest -Uri $url -OutFile $path -UseBasicParsing -TimeoutSec 180
                return
            } catch {
                if ($attempt -eq 3) { throw }
                Start-Sleep -Seconds 2
            }
        }
    }
    $work = Join-Path $root 'runtime\setup'
    $tmp = Join-Path $work ([Guid]::NewGuid().ToString('N'))
    [void][IO.Directory]::CreateDirectory($tmp)
    $tls = [Net.ServicePointManager]::SecurityProtocol
    $saved = @{}
    try {
        [Net.ServicePointManager]::SecurityProtocol = $tls -bor [Net.SecurityProtocolType]::Tls12
        Get-ChildItem Env: | Where-Object { $_.Name -like 'UV_*' } | ForEach-Object {
            $saved[$_.Name] = $_.Value
            [Environment]::SetEnvironmentVariable($_.Name, $null, 'Process')
        }
        $env:UV_PYTHON_INSTALL_DIR = Join-Path $root 'runtime\python'
        $env:UV_CACHE_DIR = Join-Path $root 'runtime\uv-cache'
        $env:UV_HTTP_TIMEOUT = '180'
        Write-Host "[  1%] YinYe PDF | $mode | $root"
        if ($mode -ne 'colab') { Write-Host 'HY-MT1.5 7B: 4.62 GB. See README for model terms.' }
        $uv = Join-Path $work 'uv.exe'
        $zip = Join-Path $work 'uv-0.14.0.zip'
        if (!(Test-Path -LiteralPath $zip -PathType Leaf) -or (Get-FileHash -LiteralPath $zip).Hash -ne $uvHash) {
            Receive-YinYeFile 'https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-pc-windows-msvc.zip' "$tmp\uv.zip"
            Confirm-YinYeFile "$tmp\uv.zip" $uvHash
            [IO.File]::Copy("$tmp\uv.zip", $zip, $true)
        }
        Confirm-YinYeFile $zip $uvHash
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $package = [IO.Compression.ZipFile]::OpenRead($zip)
        try {
            $files = @($package.Entries | Where-Object { $_.Name -ceq 'uv.exe' })
            if ($files.Count -ne 1) { throw 'Invalid uv archive.' }
            [IO.Compression.ZipFileExtensions]::ExtractToFile($files[0], $uv, $true)
        } finally { $package.Dispose() }

        Write-Host '[  4%] Downloading and verifying the application'
        Receive-YinYeFile "https://raw.githubusercontent.com/yumingnanzhu/yinye-pdf/$revision/setup/entry.py" "$tmp\entry.py"
        Confirm-YinYeFile "$tmp\entry.py" $entryHash
        Receive-YinYeFile "https://codeload.github.com/yumingnanzhu/yinye-pdf/zip/$revision" "$tmp\source.zip"
        Write-Host '[  8%] Preparing private Python 3.13'
        & $uv python install --no-bin --no-registry --no-config --no-progress 3.13.18
        if ($LASTEXITCODE) { throw 'Python download failed.' }
        & $uv venv --no-config --no-project --no-python-downloads --managed-python --allow-existing --python 3.13.18 "$root\.venv"
        if ($LASTEXITCODE) { throw 'Python environment setup failed.' }
        & "$root\.venv\Scripts\python.exe" -I -B -X utf8 "$tmp\entry.py" $root "$tmp\source.zip" $revision $sourceHash $mode
        if ($LASTEXITCODE) { throw 'Setup interrupted. Run the command again to resume.' }
    } finally {
        [Net.ServicePointManager]::SecurityProtocol = $tls
        foreach ($name in 'UV_PYTHON_INSTALL_DIR','UV_CACHE_DIR','UV_HTTP_TIMEOUT') {
            [Environment]::SetEnvironmentVariable($name, $null, 'Process')
        }
        foreach ($name in $saved.Keys) { [Environment]::SetEnvironmentVariable($name, $saved[$name], 'Process') }
        foreach ($name in 'uv.zip','entry.py','source.zip') {
            [IO.File]::Delete((Join-Path $tmp $name))
        }
        [IO.Directory]::Delete($tmp, $false)
    }
    & (Join-Path $root 'start.cmd')
}
