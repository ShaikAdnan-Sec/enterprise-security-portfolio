#!/usr/bin/env bash
set -uo pipefail

export TF_PLUGIN_CACHE_DIR=/cache/terraform TF_PLUGIN_CACHE_MAY_BREAK_DEPENDENCY_LOCK_FILE=1 TFLINT_PLUGIN_DIR=/cache/tflint TF_IN_AUTOMATION=true
mkdir -p "$TF_PLUGIN_CACHE_DIR" "$TFLINT_PLUGIN_DIR"
git config --global --add safe.directory '*'
work=/tmp/work
git clone --quiet --no-hardlinks /source "$work" || exit 2
git -C "$work" config core.fileMode false
if [ "$SOURCE" = working ]; then
  git -C /source ls-files -z --deleted | (cd "$work" && xargs -0 -r rm -f)
  git -C /source ls-files -z --cached --others --exclude-standard --exclude=.terraform.lock.hcl | (cd /source && tar --null --ignore-failed-read -cf - -T - 2>/dev/null) | tar -xf - -C "$work"
  git -C "$work" add --all && (cd "$work" && git ls-files -z | xargs -0 rm -f && git checkout-index --all) || exit 2
fi
cd "$work" || exit 2

stacks() { find lab/infrastructure -name versions.tf -printf '%h\n' | sort; }

retry() {
  local attempt
  for attempt in 1 2 3; do
    if "$@" >/tmp/init.log 2>&1; then return 0; fi
    sleep $((attempt * 3))
  done
  return 1
}

check_versions() {
  local status=0 tool built pinned
  for tool in TERRAFORM PACKER TFLINT CHECKOV GITLEAKS; do
    built=$(sed -n "s/^ARG ${tool}_VERSION=//p" tools/checks/Dockerfile)
    pinned=$(sed -nE "s/^ +${tool}_VERSION: \"?v?([0-9.]+)\"?$/\1/p" .github/workflows/*.yml | sort -u)
    echo "$tool environment=$built workflows=$pinned"
    [ -n "$pinned" ] && [ "$built" = "$pinned" ] || status=1
  done
  built=$(sed -n "s/^ARG ACTIONS_LOCK_VERSION=//p" tools/checks/Dockerfile)
  pinned=$(sed -nE "s/^ +- uses: github\/gh-actions-lock@verify\/v([0-9.]+)$/\1/p" .github/workflows/*.yml | sort -u)
  echo "ACTIONS_LOCK environment=$built workflows=$pinned"
  [ -n "$pinned" ] && [ "$built" = "$pinned" ] || status=1
  return $status
}

check_lockfile() { actions-lock --verify-local; }

check_catalog() { python tools/build_catalog.py --check; }

check_site() { python tools/build_site.py && zensical build --strict --config-file build/site.yml; }

check_links() { lychee --offline --no-progress --include-fragments './**/*.md'; }

check_secrets() { gitleaks git --redact --no-banner .; }

check_population() {
  python -m pytest -q lab/population &&
    python lab/population/generate.py --out /tmp/population --summary /tmp/population.md && diff lab/population/SUMMARY.md /tmp/population.md
}

check_customers() {
  python -m pytest -q lab/customers &&
    python lab/customers/generate.py --out /tmp/customers --summary /tmp/customers.md && diff lab/customers/SUMMARY.md /tmp/customers.md
}

check_directory() { python -m pytest -q lab/directory; }

check_register() { python -m pytest -q lab/dora-register; }

check_delivery() { python -m pytest -q lab/delivery && shellcheck lab/delivery/company/ci/*.sh; }

check_manifests() { python -m pytest -q lab/applications/orvessapay/kubernetes; }

check_seeding() { python -m pytest -q lab/seeding && python lab/seeding/seed.py check; }

check_infrastructure() {
  local status=0 stack config="$work/lab/infrastructure/.tflint.hcl"
  terraform fmt -check -recursive -diff lab/infrastructure || status=1
  retry tflint --init --config "$config" || status=1
  for stack in $(stacks); do
    echo "-- $stack"
    retry terraform -chdir="$stack" init -backend=false -input=false -no-color || { tail -20 /tmp/init.log; status=1; continue; }
    terraform -chdir="$stack" validate -no-color || status=1
    if [ -d "$stack/tests" ]; then terraform -chdir="$stack" test -no-color || status=1; fi
    tflint --chdir "$stack" --config "$config" --format compact || status=1
  done
  shellcheck lab/infrastructure/*.sh || status=1
  if grep -q 'CKV_ORV_' lab/infrastructure/.checkov.baseline; then echo "A lab safety check is in the baseline"; status=1; fi
  checkov -d lab/infrastructure --framework terraform --external-checks-dir lab/infrastructure/policies --skip-path lab/infrastructure/policies/fixtures \
    --baseline lab/infrastructure/.checkov.baseline --compact --quiet || status=1
  python -m pytest -q lab/infrastructure || status=1
  return $status
}

check_images() { packer fmt -check -recursive -diff lab/images && shellcheck lab/images/aws/scripts/*.sh lab/images/aws/user-data/*.sh; }

failed=()
for name in "$@"; do
  started=$SECONDS
  if "check_$name" >/tmp/check.log 2>&1; then
    echo "pass  $name ($((SECONDS - started))s)"
  else
    failed+=("$name")
    echo "FAIL  $name ($((SECONDS - started))s)"
    cat /tmp/check.log
  fi
  rm -rf build
done
if [ "${#failed[@]}" -gt 0 ]; then
  echo "failed: ${failed[*]}"
  exit 1
fi
echo "all checks passed on $(. /etc/os-release && echo "$PRETTY_NAME")"
