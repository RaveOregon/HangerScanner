# Delete everything the kit made. Stops all charges. Asks first unless -Yes.
param([switch]$DryRun, [switch]$Yes)
. "$PSScriptRoot\common.ps1"
Assert-Project
if (-not $DryRun -and -not $Yes) {
    if ((Read-Host "Delete VM, IP, firewall rule and image repo in $Project? Type yes") -ne "yes") { Write-Host "Cancelled."; return }
}
Invoke-G -AllowFail compute instances delete $Vm --zone=$Zone --quiet
Invoke-G -AllowFail compute addresses delete $Address --region=$Region --quiet
Invoke-G -AllowFail compute firewall-rules delete $FwRule --quiet
Invoke-G -AllowFail artifacts repositories delete $Repo --location=$Region --quiet
