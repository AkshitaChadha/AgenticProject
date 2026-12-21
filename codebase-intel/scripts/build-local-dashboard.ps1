$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$frontend = Join-Path $repoRoot 'frontend'
$static = Join-Path $repoRoot 'backend\codebase_intel\static'
Push-Location $frontend
try {
    $env:VITE_LOCAL_MODE = '1'
    npm run build
    if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
} finally {
    Remove-Item Env:VITE_LOCAL_MODE -ErrorAction SilentlyContinue
    Pop-Location
}
New-Item -ItemType Directory -Path $static -Force | Out-Null
Get-ChildItem -LiteralPath $static -File -Recurse | Remove-Item -Force
Copy-Item -Path (Join-Path $frontend 'dist\*') -Destination $static -Recurse -Force
Write-Host "Bundled local dashboard in $static"
