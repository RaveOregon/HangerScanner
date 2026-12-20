#!/bin/bash
# usage: run.sh <sha>...   Pull hangar-plan:<sha>, run plan-only into /home/steve/plan/m<sha>.
R=us-central1-docker.pkg.dev/haangerscannerdemo/hangar/hangar-plan
for s in "$@"; do
  docker rm -f plan-$s >/dev/null 2>&1
  rm -rf /home/steve/plan/m$s; mkdir -p /home/steve/plan/m$s; chmod 777 /home/steve/plan/m$s
  docker pull -q $R:$s >/dev/null
  docker run -d --name plan-$s -v /home/steve/plan/m$s:/app/out $R:$s >/dev/null
done
date -u; docker ps -a --format '{{.Names}} {{.Status}}'