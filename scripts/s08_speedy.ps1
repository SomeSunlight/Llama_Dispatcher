#Requires -Version 7.4
# Read-only unless --stage-digest is supplied explicitly.
$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
    & uv run --frozen --no-sync python scripts/s08_speedy.py @args
    if ($LASTEXITCODE) { throw "S08 check stopped (exit $LASTEXITCODE)." }
} finally { Pop-Location }
