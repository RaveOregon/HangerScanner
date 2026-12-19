# Roll out a new image: rebuild, then re-run the startup script (it pulls and restarts the container).
# Resize first if needed:  .\05-update.ps1 -Resize e2-standard-4
param([switch]$DryRun, [string]$Resize = "")
. "$PSScriptRoot\common.ps1"
Assert-Project
& "$PSScriptRoot\02-build.ps1" -DryRun:$DryRun
if ($Resize) {
    Invoke-G compute instances stop $Vm --zone=$Zone
    Invoke-G compute instances set-machine-type $Vm --zone=$Zone --machine-type=$Resize
    Invoke-G compute instances start $Vm --zone=$Zone
} else {
    Invoke-G compute instances reset $Vm --zone=$Zone
}
