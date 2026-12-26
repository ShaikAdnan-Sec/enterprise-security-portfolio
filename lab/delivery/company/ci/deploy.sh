#!/usr/bin/env bash
set -euo pipefail

service="$1"
image="$2"
cluster="${CLUSTER:-orvessapay-staging}"
region="${AWS_REGION:-ap-southeast-5}"
KUBECONFIG="$(mktemp)"
export KUBECONFIG

endpoint="$(aws eks describe-cluster --name "$cluster" --region "$region" --query cluster.endpoint --output text)"
host="${endpoint#https://}"
gateway="$(aws ec2 describe-instances --region "$region" --filters "Name=tag:Name,Values=$cluster-egress" "Name=instance-state-name,Values=running" \
  --query 'Reservations[0].Instances[0].InstanceId' --output text)"

tunnel=""
trap 'kill "$tunnel" 2>/dev/null || true; rm -f "$KUBECONFIG"' EXIT
for _ in $(seq 60); do
  if (exec 3<>/dev/tcp/127.0.0.1/8443) 2>/dev/null; then break; fi
  if [ -z "$tunnel" ] || ! kill -0 "$tunnel" 2>/dev/null; then
    aws ssm start-session --region "$region" --target "$gateway" --document-name AWS-StartPortForwardingSessionToRemoteHost \
      --parameters "host=$host,portNumber=443,localPortNumber=8443" > /dev/null &
    tunnel=$!
  fi
  sleep 2
done

aws eks update-kubeconfig --name "$cluster" --region "$region" --alias staging > /dev/null
kubectl config set-cluster "$(kubectl config view --minify --output 'jsonpath={.clusters[0].name}')" --server https://127.0.0.1:8443 --tls-server-name "$host" > /dev/null
kubectl set image --namespace orvessapay "deployment/$service" "*=$image"
kubectl rollout status --namespace orvessapay "deployment/$service" --timeout 300s
