# Build the plan-only image for one commit in Cloud Build (no local Docker). Never touches :latest or hangar-small.
#   .\plan_only_build.ps1 -Commit b3907df          -> .../hangar/hangar-plan:b3907df
# Code comes from `git archive <commit>` (committed files only). The current plan_only_787.py is copied over it, so the
# same script measures every commit. The hangar STL and the b787 STL are baked in (private registry only).
param([Parameter(Mandatory)][string]$Commit, [string]$Project = "haangerscannerdemo", [string]$Region = "us-central1")
$ErrorActionPreference = "Stop"
$root = (git -C $PSScriptRoot rev-parse --show-toplevel).Trim()
$sha = (git -C $root rev-parse --short=7 $Commit).Trim()
$ctx = Join-Path $env:TEMP "hangar-plan-$sha"
if (Test-Path $ctx) { Remove-Item -Recurse -Force $ctx }
New-Item -ItemType Directory $ctx | Out-Null
$tar = Join-Path $env:TEMP "hangar-plan-$sha.tar"
git -C $root archive --format=tar -o $tar $sha prototype deploy/requirements.txt
tar -xf $tar -C $ctx
Remove-Item $tar
foreach ($d in "prototype\outputs", "prototype\tests", "prototype\web\tests") { Remove-Item -Recurse -Force "$ctx\$d" -ErrorAction SilentlyContinue }
Copy-Item "$root\prototype\experiments\plan_only_787.py" "$ctx\prototype\experiments\plan_only_787.py" -Force
New-Item -ItemType Directory "$ctx\data\official" | Out-Null
Copy-Item "$root\data\official\Hangar_model.stl", "$root\data\official\b787_10.stl" "$ctx\data\official\"
Set-Content "$ctx\GIT_SHA" $sha -NoNewline
@'
FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends libspatialindex-c6 libgomp1 && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 1000 app
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app
COPY deploy/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY --chown=app:app prototype/ /app/prototype/
COPY --chown=app:app data/ /app/data/
COPY --chown=app:app GIT_SHA /app/GIT_SHA
RUN mkdir -p /app/out && chown app:app /app/out
USER app
ENTRYPOINT ["python", "prototype/experiments/plan_only_787.py", "--stl", "/app/data/official/b787_10.stl"]
CMD ["--output-dir", "/app/out"]
'@ | Set-Content "$ctx\Dockerfile"
$image = "$Region-docker.pkg.dev/$Project/hangar/hangar-plan:$sha"
Push-Location $ctx
try {
    $ErrorActionPreference = "Continue"   # gcloud writes progress to stderr
    gcloud builds submit . --tag=$image --region=$Region --project=$Project 2>&1 | ForEach-Object { "$_" }
    if ($LASTEXITCODE -ne 0) { throw "cloud build failed" }
} finally { Pop-Location }
Write-Host "IMAGE $image"
