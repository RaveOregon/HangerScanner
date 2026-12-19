# Shared settings and helpers. Dot-source it: . "$PSScriptRoot\common.ps1"
# Set the project once per shell:  $env:GCP_PROJECT = "my-project-id"
# Add -DryRun to any script to print the gcloud commands without running them.
param()
$ErrorActionPreference = "Stop"

$script:Project = $env:GCP_PROJECT
$script:Region  = if ($env:GCP_REGION) { $env:GCP_REGION } else { "us-central1" }
$script:Zone    = if ($env:GCP_ZONE)   { $env:GCP_ZONE }   else { "$($script:Region)-a" }
$script:Machine = if ($env:GCP_MACHINE){ $env:GCP_MACHINE } else { "e2-standard-2" }   # 2 vCPU, 8 GB
$script:DiskGb  = if ($env:GCP_DISK_GB){ $env:GCP_DISK_GB } else { "50" }
$script:Vm      = "hangar-small"
$script:Repo    = "hangar"
$script:Address = "hangar-small-ip"
$script:FwRule  = "hangar-small-allow-http"
$script:Tag     = "hangar-small"
$script:ImageTag = if ($env:IMAGE_TAG) { $env:IMAGE_TAG } else { "latest" }
$script:Image   = "$($script:Region)-docker.pkg.dev/$($script:Project)/$($script:Repo)/hangar-small:$($script:ImageTag)"
$script:Gcloud  = "gcloud"
$sdk = "C:\Users\steve\AppData\Local\Google\Cloud SDK\google-cloud-sdk\bin"
if (-not (Get-Command gcloud -ErrorAction SilentlyContinue) -and (Test-Path $sdk)) { $env:Path += ";$sdk" }

function Assert-Project {
    if (-not $script:Project) { throw 'Set the project first:  $env:GCP_PROJECT = "your-project-id"' }
}

# Run gcloud, or only print it under -DryRun. Stops on a non-zero exit.
function Invoke-G {
    param([switch]$AllowFail, [Parameter(ValueFromRemainingArguments)][string[]]$GArgs)
    $line = "gcloud " + (($GArgs | % { if ($_ -match '\s') { "'$_'" } else { $_ } }) -join " ")
    if ($DryRun) { Write-Host "[dry-run] $line"; return }
    Write-Host "> $line"
    & gcloud @GArgs
    if ($LASTEXITCODE -ne 0 -and -not $AllowFail) { throw "gcloud failed (exit $LASTEXITCODE): $line" }
}
