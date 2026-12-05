#Requires -Version 7.4
# Read-only unless --stage-digest is supplied explicitly.
$ErrorActionPreference = 'Stop'
# Handle uv's exit status here even if the caller enables native-command exceptions.
$PSNativeCommandUseErrorActionPreference = $false
Push-Location (Join-Path $PSScriptRoot '..')
try {
    & uv run --frozen --no-sync python scripts/s08_speedy.py @args
    if ($LASTEXITCODE) { throw "S08 stopped. See the diagnostic above (exit $LASTEXITCODE)." }
} finally { Pop-Location }
