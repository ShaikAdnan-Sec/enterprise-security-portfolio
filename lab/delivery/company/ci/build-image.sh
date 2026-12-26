#!/usr/bin/env bash
set -euo pipefail

service="$1"
tag="$2"
region="${AWS_REGION:-ap-southeast-5}"
registry="$(aws sts get-caller-identity --query Account --output text).dkr.ecr.$region.amazonaws.com"
image="$registry/orvessapay/$service:$tag"

case "$service" in
  ledger | promotions | merchant-api) context=(services/go --build-arg "SERVICE=$service") ;;
  merchant-dashboard | back-office) context=(web --build-arg "APP=$service") ;;
  identity | wallet-api | kyc | notifications) context=("services/$service") ;;
  *) echo "unknown service: $service" >&2; exit 2 ;;
esac

aws ecr get-login-password --region "$region" | docker login --username AWS --password-stdin "$registry"
docker build --tag "$image" "${context[@]}"
docker push "$image"
digest="$(docker inspect --format '{{index .RepoDigests 0}}' "$image")"
echo "$digest"
if [ -n "${GITHUB_OUTPUT:-}" ]; then echo "image=$digest" >> "$GITHUB_OUTPUT"; fi
