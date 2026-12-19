# Check that it is up. Prints the VM state and probes GET /.
param([switch]$DryRun)
. "$PSScriptRoot\common.ps1"
Assert-Project
Invoke-G compute instances describe $Vm --zone=$Zone --format="value(status,machineType.basename())"
if ($DryRun) { Write-Host "[dry-run] would GET http://<static-ip>/ and expect 200"; return }
$ip = gcloud compute addresses describe $Address --region=$Region --format="value(address)"
try {
    $r = Invoke-WebRequest "http://$ip/" -UseBasicParsing -TimeoutSec 15
    Write-Host "OK $($r.StatusCode) http://$ip/"
} catch { Write-Host "NOT UP: $($_.Exception.Message)"; exit 1 }
Write-Host "Container log:  gcloud compute ssh $Vm --zone=$Zone --tunnel-through-iap --command='docker logs --tail 50 hangar'"
