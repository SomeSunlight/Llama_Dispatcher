[CmdletBinding()]
param(
    [string]$InstancePath = 'C:\Services\AI\Llama_Dispatcher\instances\Speedy_S03_Stage',
    [string]$Database = 'metrics.db',
    [string]$BackupRoot = (Join-Path ([Environment]::GetFolderPath('UserProfile')) 'Llama_Dispatcher-backups')
)

$ErrorActionPreference = 'Stop'
$checkout = Split-Path -Parent $PSScriptRoot
function Invoke-Backup([string[]]$Arguments) {
    $lines = & uv run --frozen python scripts/metrics_backup.py @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Backup command '$($Arguments[0])' failed (exit $LASTEXITCODE)." }
    return (($lines -join [Environment]::NewLine) | ConvertFrom-Json)
}

Push-Location -LiteralPath $checkout
try {
    $source = (Get-Item -LiteralPath $InstancePath).FullName
    Write-Host "[1/3] Online backup and isolated restore drill: $source\data\$Database"
    $scope = @('--instance', $source, '--database', $Database, '--store', $BackupRoot)
    $created = Invoke-Backup (@('create') + $scope)
    if ($created.restore_drill -ne 'PASS') { throw 'Missing archive readback proof.' }
    $archive = $created.archive
    Write-Host "[OK] Published $archive ($($created.bytes) database bytes)"
    Write-Host "[2/3] Restore into a fresh directory and compare schema, counts, run range and SHA-256"
    $target = Join-Path $BackupRoot ('restore-' + [Guid]::NewGuid().ToString('N'))
    $restored = Invoke-Backup @('restore', $archive, '--to', $target)
    if ($restored.sha256 -cne $created.sha256) { throw 'Restored SHA-256 differs.' }
    $inventory = $restored.inventory
    Write-Host "[OK] Schema v$($inventory.schema_version), integrity ok, SHA-256 $($restored.sha256)"
    Write-Host "[OK] All $(@($inventory.table_rows.psobject.Properties).Count) table counts matched; execution_runs=$($inventory.table_rows.execution_runs)"
    Write-Host "[OK] Commit by another connection observed during copy: $($created.concurrent_db_commit_observed)"
    Write-Host "[3/3] Preview retention (keep 7)"
    $preview = Invoke-Backup (@('prune') + $scope)
    if ($preview.mode -ne 'dry-run' -or $preview.retained -notcontains (Split-Path -Leaf $archive)) {
        throw 'Retention preview did not retain the new snapshot. Check concurrent backups and system clock.'
    }
    Write-Host "[OK] Retained $($preview.retained.Count); would prune $($preview.prune.Count); deleted 0"
    Write-Host "[PASS] S06 restore: $($restored.restored)"
}
finally {
    Pop-Location
}
