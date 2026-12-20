#!/bin/bash
# usage: plan_only_cfg_run.sh <sha> <name>=<config path inside the image> ...
# Runs plan-only 787 once per config (all at once), output in /home/steve/plan/<name>_<sha>.
R=us-central1-docker.pkg.dev/haangerscannerdemo/hangar/hangar-plan
sha=$1; shift
docker pull -q $R:$sha >/dev/null
for a in "$@"; do
  n=${a%%=*}; c=${a#*=}
  docker rm -f plan-$n >/dev/null 2>&1
  rm -rf /home/steve/plan/${n}_$sha; mkdir -p /home/steve/plan/${n}_$sha; chmod 777 /home/steve/plan/${n}_$sha
  docker run -d --name plan-$n -v /home/steve/plan/${n}_$sha:/app/out $R:$sha --output-dir /app/out --config $c >/dev/null
done
date -u; docker ps -a --format '{{.Names}} {{.Status}}'
