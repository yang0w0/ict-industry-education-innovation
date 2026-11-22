$ErrorActionPreference='Stop'
$taskOutput=Join-Path $PSScriptRoot 'RETAINED-VOLUME-PRESENCE-POINT.json'
if (Test-Path -LiteralPath $taskOutput) { throw 'Existing volume point retained.' }
$taskSource=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'RETAINED-PROTECTED-MANIFEST.json') -Raw | ConvertFrom-Json
$taskVolumes=@(Get-Volume | Select-Object Path,UniqueId,DriveLetter,FileSystemType,HealthStatus,Size,SizeRemaining)
$taskPartitions=@(Get-Partition | Select-Object DiskNumber,PartitionNumber,Guid,AccessPaths,Size,Offset)
$taskRows=@(foreach ($taskOld in $taskSource.summary.volumes) {
  $taskGuid=$taskOld.volume.volume_guid
  $taskMatches=@($taskVolumes | Where-Object { $_.Path -eq $taskGuid -or $_.UniqueId -eq $taskGuid })
  $taskMountMatches=@($taskPartitions | Where-Object { $_.AccessPaths -contains $taskOld.mount_path -or $_.AccessPaths -contains ($taskOld.mount_path.TrimEnd('\')+'\') })
  [pscustomobject]@{phase=$taskOld.phase_id;kind=$taskOld.kind;old_guid=$taskGuid;old_mount=$taskOld.mount_path;current_guid_provider_matches=$taskMatches;current_mount_matches=$taskMountMatches;new888_authority=$false}
})
[ordered]@{status='READ_ONLY_PROVIDER_POINT_NOT_VOLUME_ADMISSION';at_utc=[DateTime]::UtcNow.ToString('o');source=$taskSource.source;rows=$taskRows;host_volumes=$taskVolumes;volume_mutations=0;unlisted_semantics='Not listed by current Get-Volume provider; this alone does not prove detachment or authorize reuse'} | ConvertTo-Json -Depth 15 | Set-Content -LiteralPath $taskOutput -Encoding utf8
Write-Output ('READ_ONLY_VOLUME_POINT rows='+$taskRows.Count)
