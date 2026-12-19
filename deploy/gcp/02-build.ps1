# Step 2. Build the image in Cloud Build (no local Docker needed) and push it to Artifact Registry.
# Run from anywhere; it uploads the repo root, minus what deploy/gcp/.gcloudignore excludes.
param([switch]$DryRun)
. "$PSScriptRoot\common.ps1"
Assert-Project
$root = (Resolve-Path "$PSScriptRoot\..\..").Path
if (-not $DryRun -and -not (Test-Path "$root\data\official\Hangar_model.stl")) {
    throw "data\official\Hangar_model.stl is missing. Run scripts\fetch_official.py first."
}
Push-Location $root
try {
    Invoke-G builds submit . --config=deploy/gcp/cloudbuild.yaml --ignore-file=deploy/gcp/.gcloudignore --substitutions="_IMAGE=$Image" --region=$Region
} finally { Pop-Location }
