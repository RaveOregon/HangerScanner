# Step 1. One-time project setup: APIs, image repository, static IP, firewall.
# Needs: gcloud auth login done, billing linked to the project. Safe to re-run.
param([switch]$DryRun)
. "$PSScriptRoot\common.ps1"
Assert-Project
Invoke-G config set project $Project
Invoke-G services enable compute.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com
# Private Docker repo. The image holds Hangar_model.stl, so it must stay private.
Invoke-G -AllowFail artifacts repositories create $Repo --repository-format=docker --location=$Region --description="Hangar scan web image"
# Fixed address so the judge link survives a VM reset.
Invoke-G -AllowFail compute addresses create $Address --region=$Region
# The only inbound port: 80. SSH is not opened here (use IAP: see GCP.md).
Invoke-G -AllowFail compute firewall-rules create $FwRule --direction=INGRESS --allow=tcp:80 --target-tags=$Tag --source-ranges=0.0.0.0/0
# Let the VM's default service account pull from the repo.
if (-not $DryRun) { $pn = (gcloud projects describe $Project --format="value(projectNumber)") } else { $pn = "PROJECT_NUMBER" }
Invoke-G projects add-iam-policy-binding $Project --member="serviceAccount:$pn-compute@developer.gserviceaccount.com" --role=roles/artifactregistry.reader --condition=None
