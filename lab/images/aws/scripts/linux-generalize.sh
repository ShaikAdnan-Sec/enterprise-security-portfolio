#!/usr/bin/env bash
set -euo pipefail

cloud-init clean --logs --seed
rm -f /etc/ssh/ssh_host_*
truncate -s 0 /etc/machine-id
rm -f /var/lib/systemd/random-seed
find /home -path '*/.ssh/authorized_keys' -delete
rm -f /root/.ssh/authorized_keys
find /var/log -type f \( -name '*.log' -o -name 'wtmp' -o -name 'lastlog' \) -exec truncate -s 0 {} +

echo "Generalised: cloud-init state, host keys, machine ID and build keys removed"
