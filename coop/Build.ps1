param([string]$GameDir = $env:STS2_GAME_DIR, [switch]$Test)
$ErrorActionPreference = 'Stop'
if (-not $GameDir) { throw 'Supply -GameDir or STS2_GAME_DIR.' }
$game = (Resolve-Path -LiteralPath $GameDir).Path
$release = Get-Content -LiteralPath (Join-Path $game 'release_info.json') -Raw | ConvertFrom-Json
if ($release.version -ne 'v0.115.0') { throw 'Expected v0.115.0. Revalidate native APIs before porting.' }
$previous = $env:DOTNET_PROCESSOR_COUNT
try {
    $env:DOTNET_PROCESSOR_COUNT = '1'
    function Invoke-CoopBuild([string]$project) {
        dotnet build (Join-Path $PSScriptRoot $project) -c Release -m:1 "-p:Sts2GameDir=$game" -p:UseSharedCompilation=false -p:NuGetAudit=false
        if ($LASTEXITCODE -ne 0) { throw "Build failed for $project" }
    }
    Invoke-CoopBuild 'src/Sts2CoopPlayer.csproj'
    if ($Test) {
        Invoke-CoopBuild 'tests/NativeProbe.csproj'
        dotnet (Join-Path $PSScriptRoot 'tests/bin/Release/net9.0/NativeProbe.dll') $game
        if ($LASTEXITCODE -ne 0) { throw 'Native probe failed' }
        python -B -X utf8 -m unittest discover -s (Join-Path $PSScriptRoot 'tests') -p 'test_*.py'
        if ($LASTEXITCODE -ne 0) { throw 'Client tests failed' }
    }
    $dest = Join-Path $PSScriptRoot 'mods/Sts2CoopPlayer'
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    foreach ($rel in 'src/bin/Release/net9.0/Sts2CoopPlayer.dll','src/Sts2CoopPlayer.json') {
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot $rel) -Destination $dest
    }
    Write-Output "Packaged locally in $dest"
} finally { $env:DOTNET_PROCESSOR_COUNT = $previous }
