#!/bin/bash
# Runs as root on every boot of the Container-Optimized OS VM.
# Reads image/region/token from instance metadata, pulls, and (re)starts the container.
set -u
MD=http://metadata.google.internal/computeMetadata/v1
H="Metadata-Flavor: Google"
IMAGE=$(curl -fs -H "$H" $MD/instance/attributes/image)
REGION=$(curl -fs -H "$H" $MD/instance/attributes/region)
TOKEN=$(curl -fs -H "$H" $MD/instance/attributes/small-token || true)

export HOME=/root
# COS root fs is read-only: keep docker credentials on a writable path.
export DOCKER_CONFIG=/var/lib/hangar-docker
mkdir -p "$DOCKER_CONFIG"
ACCESS=$(curl -fs -H "$H" $MD/instance/service-accounts/default/token | sed -E 's/.*"access_token":"([^"]+)".*/\1/')
echo "$ACCESS" | docker login -u oauth2accesstoken --password-stdin "https://${REGION}-docker.pkg.dev"

# Job files live on the boot disk so a container restart keeps them. The app runs as UID 1000.
mkdir -p /mnt/stateful_partition/jobs && chown 1000:1000 /mnt/stateful_partition/jobs

docker pull "$IMAGE" || { echo "pull failed"; exit 1; }
docker rm -f hangar 2>/dev/null || true
docker run -d --name hangar --restart=always \
  -p 80:8787 \
  -v /mnt/stateful_partition/jobs:/app/jobs \
  -e SMALL_WEB_TTL_S=86400 \
  -e SMALL_WEB_TIMEOUT_S=14400 \
  ${TOKEN:+-e SMALL_WEB_TOKEN="$TOKEN"} \
  "$IMAGE"