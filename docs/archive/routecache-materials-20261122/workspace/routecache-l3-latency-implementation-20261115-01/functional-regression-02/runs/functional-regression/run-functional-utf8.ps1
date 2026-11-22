param([Parameter(Mandatory=$true)][string]$OfficialScript)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [Console]::OutputEncoding
& $OfficialScript
exit $LASTEXITCODE
