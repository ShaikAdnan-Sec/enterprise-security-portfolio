#!/usr/bin/env bash
set -euo pipefail

base="$1"
if git cat-file -e "$base^{commit}" 2>/dev/null; then
  changed="$(git diff --name-only "$base" HEAD)"
else
  changed="$(git ls-files)"
fi
found=()
for service in identity wallet-api kyc notifications support-tools support-assistant; do
  if grep -q "^services/$service/" <<<"$changed"; then found+=("$service"); fi
done
if grep -q "^services/go/" <<<"$changed"; then found+=(ledger promotions merchant-api); fi
for application in merchant-dashboard back-office; do
  if grep -qE "^web/($application/|common/|package)" <<<"$changed"; then found+=("$application"); fi
done
printf '%s\n' "${found[@]}" | jq --raw-input --slurp --compact-output 'split("\n") | map(select(length > 0))'
