# Step 3. Create the VM (or reset it onto a new image). Docker runs the container with --restart=always.
# Optional: -Token "secret" turns on the bearer token. Leave it off for the public judge link.
param([switch]$DryRun, [string]$Token = "")
. "$PSScriptRoot\common.ps1"
Assert-Project
$meta = "image=$Image,region=$Region"
$args3 = @("compute","instances","create",$Vm,
    "--zone=$Zone","--machine-type=$Machine",
    "--image-family=cos-stable","--image-project=cos-cloud",
    "--boot-disk-size=${DiskGb}GB","--boot-disk-type=pd-balanced",
    "--address=$Address","--tags=$Tag",
    "--scopes=cloud-platform",
    "--metadata=$meta",
    "--metadata-from-file=startup-script=$PSScriptRoot\startup.sh")
if ($Token) {
    # Metadata is readable by anyone with compute access on the project. Fine for a hackathon token.
    $args3 = $args3 | % { if ($_ -like "--metadata=*") { "$_,small-token=$Token" } else { $_ } }
}
if ($DryRun -and $Token) { Write-Host "[dry-run] token would be set (value hidden)" }
Invoke-G @args3
if (-not $DryRun) {
    $ip = gcloud compute addresses describe $Address --region=$Region --format="value(address)"
    Write-Host "Link: http://$ip/   (first boot takes 1-3 min to pull the image)"
}
