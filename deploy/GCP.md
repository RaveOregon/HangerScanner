# Deploy the web upload link on Google Cloud

Status: scripts written and dry-run only. Nothing was signed in, created or built. No Docker is installed on this PC, so the image is built by Cloud Build.

## Choice: Compute Engine VM, not Cloud Run

| | Compute Engine VM (chosen) | Cloud Run service |
|---|---|---|
| Background job after the HTTP reply | Works. The CPU is always on. | CPU is only allocated while a request runs, unless you pick instance-based billing. |
| Job longer than 1 hour | Works. `SMALL_WEB_TIMEOUT_S` is set to 4 h. | A request may run at most 60 min. |
| State in memory (`app.py` keeps job state, one worker) | Fine. One VM, one process. | Instances can scale, stop, or restart. State and files on local disk can vanish. |
| RAM | 8 GB, resize in 2 minutes | Up to 32 GB, works |
| Cost for 120 h | about $9 | similar, but needs always-on CPU and min 1 instance |

Sources: [Cloud Run billing settings](https://docs.cloud.google.com/run/docs/configuring/billing-settings) (request-based billing gives CPU only during requests; instance-based is for background tasks) and [Cloud Run request timeout](https://docs.cloud.google.com/run/docs/configuring/request-timeout) (default 5 min, max 60 min).

Cloud Run could be made to work (instance-based billing, min instances 1, max instances 1). Our job model is "POST returns 202, work continues, poll later". The VM matches that with no tuning. Cloud Run is a fallback if the VM is a problem.

## Machine size and cost

`e2-standard-2`: 2 vCPU, 8 GB. A small job used 321 MB. A 787 job is unmeasured (guess 2 to 4 GB), so 8 GB has room. One job runs at a time.

Estimate for 120 h in `us-central1` (verify on the [VM pricing page](https://cloud.google.com/compute/vm-instance-pricing) and the [pricing calculator](https://cloud.google.com/products/calculator)). These numbers are from memory, not read live:

| Item | Rate | 120 h |
|---|---|---|
| e2-standard-2 | about $0.067/h | about $8.0 |
| 50 GB pd-balanced disk | about $0.10/GB-month | about $0.7 |
| Static IP in use | about $0.005 to $0.01/h | about $1 |
| Cloud Build, Artifact Registry, egress | small | under $1 |
| Total | | about $10 |

It is billed until you delete it. Credits cover this.

## Prerequisites (you do these)

1. Have a Google Cloud project with billing (or credits) linked. Note its ID.
2. Sign in. In PowerShell:
   ```
   gcloud auth login
   gcloud auth application-default login
   ```
3. Get the hangar STL on this PC: `data\official\Hangar_model.stl` (run `scripts\fetch_official.py` if missing). It goes in a **private** image only. Never push it to a public repo.
4. Set the project for this shell:
   ```
   $env:GCP_PROJECT = "your-project-id"
   cd C:\Users\steve\Documents\HangerScanner\deploy\gcp
   ```
   Optional: `GCP_REGION`, `GCP_ZONE`, `GCP_MACHINE`, `GCP_DISK_GB`, `IMAGE_TAG`.

Every script takes `-DryRun` to print its gcloud commands and run none.

## Commands, in order

```
.\01-setup.ps1        # enable APIs, private repo, static IP, firewall (port 80 only), image read role
.\02-build.ps1        # Cloud Build builds deploy/Dockerfile and pushes to Artifact Registry
.\03-create-vm.ps1    # VM on Container-Optimized OS, runs the container with --restart=always
.\04-health.ps1       # VM state, then GET http://<ip>/ must return 200
```

`03-create-vm.ps1` prints the link, `http://<static-ip>/`. First boot takes 1 to 3 minutes. The link is plain HTTP.

What the VM does (`startup.sh`, runs every boot): reads the image name from metadata, logs in to Artifact Registry with the VM's token, pulls the image, runs it with `-p 80:8787`, `--restart=always`, job files on the boot disk, `SMALL_WEB_TTL_S=86400`, `SMALL_WEB_TIMEOUT_S=14400`.

Token: for the public judge link leave it off. To require one: `.\03-create-vm.ps1 -Token "secret"`. It is stored in instance metadata, readable by project members only. Do not use a real password.

Run `.\04-health.ps1` before submitting, and again each day.

## STL handling

The Dockerfile copies `Hangar_model.stl` into the image. The image lives in your private Artifact Registry, so the file is not public. The 787 object STL is not in the image. It comes from the upload.

## After the 787 RAM is measured

1. Upload a 787 file on the live link. Watch memory:
   ```
   gcloud compute ssh hangar-small --zone=us-central1-a --tunnel-through-iap --command="docker stats --no-stream hangar"
   ```
   (IAP needs the firewall rule for `35.235.240.0/20` on port 22: `gcloud compute firewall-rules create hangar-small-iap-ssh --allow=tcp:22 --source-ranges=35.235.240.0/20 --target-tags=hangar-small`.)
2. If peak is above about 6 GB, resize:
   ```
   .\05-update.ps1 -Resize e2-standard-4     # 16 GB, about $0.134/h. Stops the VM for about 1 minute.
   ```
   Or `e2-highmem-2` (16 GB, 2 vCPU).
3. New code: `.\05-update.ps1` rebuilds and resets the VM. Running jobs are lost.

## Teardown

```
.\99-teardown.ps1          # asks you to type yes
```
It deletes the VM, static IP, firewall rule and image repo. Charges stop. The project, APIs and the IAM role stay. To undo: re-run steps 1 to 3. Do this after judging ends.

## Not checked

Nothing ran against Google Cloud. Untested: COS `docker login` with the metadata token, Cloud Build `--ignore-file`, the 787 job RAM, and the prices above. If a script fails, the first run will show it.
