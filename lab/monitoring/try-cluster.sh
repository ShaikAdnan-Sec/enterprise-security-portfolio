#!/bin/bash
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
kubernetes="$here/../applications/orvessapay/kubernetes"
python="${PYTHON:-python}"

since="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
kind create cluster --config "$kubernetes/kind/cluster.yaml" --wait 120s
siem="$(docker compose --file "$here/compose.yaml" ps --quiet elasticsearch)"
docker network connect kind "$siem"
address="$(docker inspect --format '{{.NetworkSettings.Networks.kind.IPAddress}}' "$siem")"
"$python" - "$here/.lab/monitoring.json" "$address" <<'PYTHON'
import json
import sys

path, address = sys.argv[1:]
with open(path, encoding="utf-8") as f:
    target = json.load(f)
target["private_address"] = address
with open(path, "w", encoding="utf-8") as f:
    json.dump(target, f)
PYTHON
kubectl create namespace orvessapay
kubectl run speaker --namespace orvessapay --image busybox:1.38 --restart Never -- sh -c 'while true; do echo "{\"event\": \"payment_seen\"}"; sleep 2; done'
"$python" "$kubernetes/deploy.py" monitor --target "$here/.lab/monitoring.json"
"$python" "$here/check.py" --target "$here/.lab/monitoring.json" --minutes 5 --since "$since" kubernetes.container_logs
