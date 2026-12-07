#!/usr/bin/env bash
set -euo pipefail

if command -v dnf >/dev/null 2>&1; then
  dnf -y upgrade --refresh
  dnf -y install python3 tar unzip
  dnf clean all
else
  export DEBIAN_FRONTEND=noninteractive
  apt-get update
  apt-get -y -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold full-upgrade
  apt-get -y install python3 unzip
  apt-get -y autoremove --purge
  apt-get clean
fi

pretty_name=$(sed -n 's/^PRETTY_NAME="\{0,1\}\([^"]*\)"\{0,1\}$/\1/p' /etc/os-release)
newest_kernel=$(find /lib/modules -mindepth 1 -maxdepth 1 -printf '%f\n' | sort -V | tail -n 1)

install -d -m 0755 /etc/orvessa
cat > /etc/orvessa/image.json <<EOF
{
  "image": "${IMAGE_NAME}",
  "version": "${IMAGE_VERSION}",
  "source_ami": "${SOURCE_AMI}",
  "source_ami_name": "${SOURCE_AMI_NAME}",
  "os": "${pretty_name}",
  "kernel": "${newest_kernel}",
  "built_utc": "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
}
EOF

echo "Baseline applied to ${pretty_name}, kernel ${newest_kernel}"
