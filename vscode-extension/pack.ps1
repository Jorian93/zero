# Pack the VSIX manually (no vsce/npm needed)
# Structure: [Content_Types].xml + extension.vsixmanifest + extension/ (package.json, extension.js, media/)
# Usage: powershell -NoProfile -File pack.ps1
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot

# 1. Read version from package.json
$pkg = Get-Content (Join-Path $root 'package.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$ver = $pkg.version
Write-Output "version: $ver"

# 2. Stage files
$stage = Join-Path $root ('dist\stage')
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory -Force (Join-Path $stage 'extension\media') | Out-Null
Copy-Item (Join-Path $root 'package.json') (Join-Path $stage 'extension\package.json') -Force
Copy-Item (Join-Path $root 'extension.js') (Join-Path $stage 'extension\extension.js') -Force
Copy-Item (Join-Path $root 'media\zero.svg') (Join-Path $stage 'extension\media\zero.svg') -Force
if (Test-Path (Join-Path $root 'README.md')) { Copy-Item (Join-Path $root 'README.md') (Join-Path $stage 'extension\README.md') -Force }
Copy-Item (Join-Path $root 'extension.vsixmanifest') (Join-Path $stage 'extension.vsixmanifest') -Force
Copy-Item (Join-Path $root 'content-types.xml') (Join-Path $stage '[Content_Types].xml') -Force

# 3. Sync version into vsixmanifest
$mfPath = Join-Path $stage 'extension.vsixmanifest'
$mf = Get-Content $mfPath -Raw
$mf = [regex]::Replace($mf, 'Version="[^"]*"', ('Version="' + $ver + '"'), 1)
Set-Content -LiteralPath $mfPath -Value $mf -Encoding UTF8

# 3.5 Bundle runtime snapshot (offline install source for the extension)
#     Copies the framework dirs from the repo root into extension/runtime/
$repoRoot = Split-Path -Parent $root
$rt = Join-Path $stage 'extension\runtime'
New-Item -ItemType Directory -Force $rt | Out-Null
foreach ($d in @('agents','skills','scripts','hooks','plugins','knowledge','spec')) {
    $src = Join-Path $repoRoot $d
    if (Test-Path $src) { Copy-Item $src (Join-Path $rt $d) -Recurse -Force }
}
if (Test-Path (Join-Path $repoRoot 'README.md')) { Copy-Item (Join-Path $repoRoot 'README.md') (Join-Path $rt 'README.md') -Force }
# prune caches inside the bundled runtime
Get-ChildItem $rt -Recurse -Directory -Filter '__pycache__' -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force
Get-ChildItem $rt -Recurse -File -Include '*.pyc','*.log' -ErrorAction SilentlyContinue | Remove-Item -Force

# 4. Compress to VSIX via .NET ZipFile ([Content_Types].xml first; entry names use forward slashes)
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$outDir = Join-Path $root 'dist'
New-Item -ItemType Directory -Force $outDir | Out-Null
$outZip = Join-Path $outDir ('zero-' + $ver + '.zip')
if (Test-Path -LiteralPath $outZip) { Remove-Item -LiteralPath $outZip -Force }

# 递归收集文件（相对路径统一 / 分隔；[Content_Types].xml 排最前，符合 OPC 规范）
$files = New-Object System.Collections.Generic.List[object]
$files.Add([pscustomobject]@{ Full = (Join-Path $stage '[Content_Types].xml'); Rel = '[Content_Types].xml' })
$files.Add([pscustomobject]@{ Full = (Join-Path $stage 'extension.vsixmanifest'); Rel = 'extension.vsixmanifest' })
Get-ChildItem $stage -Recurse -File | Where-Object { $_.FullName -notmatch 'Content_Types|vsixmanifest' } | ForEach-Object {
    $files.Add([pscustomobject]@{ Full = $_.FullName; Rel = $_.FullName.Substring($stage.Length + 1).Replace('\', '/') })
}
$zip = [System.IO.Compression.ZipFile]::Open($outZip, 'Create')
foreach ($f in $files) { [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $f.Full, $f.Rel, 'Optimal') | Out-Null }
$zip.Dispose()
$out = Join-Path $outDir ('zero-' + $ver + '.vsix')
if (Test-Path -LiteralPath $out) { Remove-Item -LiteralPath $out -Force }
Rename-Item -LiteralPath $outZip -NewName ('zero-' + $ver + '.vsix')

Write-Output ("VSIX built: " + $out)
Write-Output ("Install with: code --install-extension " + '"' + $out + '"')
