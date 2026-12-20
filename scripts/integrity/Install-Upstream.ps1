# PowerShell 7; downloads an isolated official Windows CUDA build, never activates it.
[CmdletBinding()]
param(
    [string]$Root = 'C:\Services\AI\server',
    [ValidatePattern('^\d+\.\d+$')][string]$Cuda = '12.4',
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Tag,
    [switch]$Preview
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true

$api = 'https://api.github.com/repos/ggml-org/llama.cpp/releases'
$release = Invoke-RestMethod $(if ($Tag) { "$api/tags/$Tag" } else { "$api/latest" })
$version = $release.tag_name
if ($version -notmatch '^[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*$') { throw 'Invalid release tag.' }
$cudaPattern = [regex]::Escape($Cuda)
$bins = @($release.assets | Where-Object name -Match "^llama-.*-bin-win-cuda-$cudaPattern-x64\.zip$")
$dlls = @($release.assets | Where-Object name -Match "^cudart-llama-bin-win-cuda-$cudaPattern-x64\.zip$")
if ($bins.Count -ne 1 -or $dlls.Count -ne 1) {
    throw "No unique CUDA $Cuda x64 binary/DLL pair in $version. Inspect official release assets."
}
if (Test-Path -LiteralPath $Root) {
    $rootItem = Get-Item -LiteralPath $Root -Force
    if (!$rootItem.PSIsContainer -or ($rootItem.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Installation root must be an ordinary directory.'
    }
    $numbers = @(Get-ChildItem -LiteralPath $Root -Force | ForEach-Object {
        if ($_.Name -match '^server_(\d+)(?:_|$)') { [int]$Matches[1] }
    })
} else { $numbers = @() }
$next = if ($numbers.Count) { 1 + ($numbers | Measure-Object -Maximum).Maximum } else { 1 }
if ($next -gt 99) { throw 'Two-digit sequence exhausted; choose a new naming policy explicitly.' }
$dest = Join-Path $Root ('server_{0:D2}_CUDA_{1}_{2}' -f $next, $Cuda.Replace('.', '_'), $version)
Write-Host "Release $version -> $dest"
if ($Preview) { return }
if (!(Test-Path -LiteralPath $Root)) { New-Item -ItemType Directory -Path $Root | Out-Null }
# Unique owned stage; preserve failures for inspection, never delete previous installations.
$stage = Join-Path $Root ('.upstream-stage-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $stage | Out-Null
$downloads = Join-Path $stage '_downloads'
New-Item -ItemType Directory -Path $downloads | Out-Null
$records = @()
try {
    foreach ($asset in @($bins[0], $dlls[0])) {
        $zip = Join-Path $downloads $asset.name
        if ($asset.browser_download_url -notlike 'https://github.com/ggml-org/llama.cpp/releases/download/*') {
            throw 'Unexpected asset URL.'
        }
        Invoke-WebRequest $asset.browser_download_url -OutFile $zip
        $hash = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()
        $digest = $asset.PSObject.Properties['digest']
        if (!$digest -or $digest.Value -ne "sha256:$hash") {
            throw "Missing or mismatching official digest: $($asset.name)"
        }
        Expand-Archive -LiteralPath $zip -DestinationPath $stage -Force
        $records += @{name=$asset.name; sha256=$hash; url=$asset.browser_download_url}
    }
    $server = Join-Path $stage 'llama-server.exe'
    if (!(Test-Path -LiteralPath $server -PathType Leaf)) { throw 'llama-server.exe missing.' }
    $serverVersion = (& $server --version 2>&1 | Out-String)
    $devices = (& $server --list-devices 2>&1 | Out-String)
    Write-Host $serverVersion
    Write-Host $devices
    if ($devices -notmatch 'CUDA') { throw 'No CUDA device reported; inspect driver/backend.' }
    @{release=$version; cuda=$Cuda; assets=$records; server_version=$serverVersion; devices=$devices} |
        ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $stage 'installation.json') -Encoding utf8
    # No overwrite, even if another installer published the same path in the meantime.
    [IO.Directory]::Move($stage, $dest)
    Write-Host "Installed; not activated: $(Join-Path $dest 'llama-server.exe')"
} catch {
    Write-Warning "Installation not activated. Preserved stage: $stage"
    throw
}
