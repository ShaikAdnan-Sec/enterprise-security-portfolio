#!/usr/bin/env bash
set -euo pipefail

venv="${AZURE_CLI_VENV:-/tmp/azure-cli}"

if [ ! -x "$venv/bin/az" ]; then
  python=""
  for candidate in python3.13 python3.12 python3.11 python3.10; do
    if command -v "$candidate" >/dev/null 2>&1; then
      python="$candidate"
      break
    fi
  done

  if [ -z "$python" ]; then
    for package in python3.12 python3.11; do
      if sudo dnf install -y -q "$package" >/dev/null 2>&1; then
        python="$package"
        break
      fi
    done
  fi

  if [ -z "$python" ]; then
    echo "error: no Python 3.10 or later is available, and none could be installed with dnf" >&2
    exit 1
  fi

  echo "Installing the Azure CLI with $python into $venv (about two minutes)"
  "$python" -m venv "$venv"
  "$venv/bin/pip" install --quiet --upgrade pip
  "$venv/bin/pip" install --quiet azure-cli
fi

"$venv/bin/az" version --query '"azure-cli"' --output tsv
echo "Ready. Run this once in this terminal: export PATH=\"$venv/bin:\$PATH\""
