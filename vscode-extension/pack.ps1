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

# 4. Compress to zip then rename to VSIX ([Content_Types].xml first; -LiteralPath for bracket name)
$outDir = Join-Path $root 'dist'
New-Item -ItemType Directory -Force $outDir | Out-Null
$outZip = Join-Path $outDir ('zero-' + $ver + '.zip')
if (Test-Path -LiteralPath $outZip) { Remove-Item -LiteralPath $outZip -Force }
Compress-Archive -LiteralPath (Join-Path $stage '[Content_Types].xml') -DestinationPath $outZip -CompressionLevel Optimal
Compress-Archive -Update -LiteralPath (Join-Path $stage 'extension.vsixmanifest'), (Join-Path $stage 'extension') -DestinationPath $outZip
$out = Join-Path $outDir ('zero-' + $ver + '.vsix')
if (Test-Path -LiteralPath $out) { Remove-Item -LiteralPath $out -Force }
Rename-Item -LiteralPath $outZip -NewName ('zero-' + $ver + '.vsix')

Write-Output ("VSIX built: " + $out)
Write-Output ("Install with: code --install-extension " + '"' + $out + '"')
