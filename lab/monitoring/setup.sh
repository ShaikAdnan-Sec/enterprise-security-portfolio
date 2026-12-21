#!/bin/bash
set -euo pipefail

elastic=https://siem.orvessa.example:9200
kibana=https://kibana.orvessa.example:5601

call() {
    curl -sS --fail-with-body --retry 60 --retry-delay 5 --retry-max-time 420 --cacert /certificates/ca.pem --user "elastic:$ELASTIC_PASSWORD" --header 'Content-Type: application/json' --header 'kbn-xsrf: setup' "$@"
}

call --request POST "$elastic/_security/user/kibana_system/_password" --data "{\"password\": \"$KIBANA_PASSWORD\"}" >/dev/null
call --request PUT "$elastic/_security/role/shipper" --data '{"cluster": ["monitor"], "indices": [{"names": ["logs-*"], "privileges": ["auto_configure", "create_doc"]}]}' >/dev/null
call --request PUT "$elastic/_security/user/shipper" --data "{\"password\": \"$SHIPPER_PASSWORD\", \"roles\": [\"shipper\"]}" >/dev/null
call --request PUT "$elastic/_component_template/logs@custom" --data '{"template": {"settings": {"number_of_replicas": 0}}}' >/dev/null
echo "users and roles are in place"

for _ in $(seq 1 120); do
    if [ "$(curl -s -o /dev/null -w '%{http_code}' --cacert /certificates/ca.pem --user "elastic:$ELASTIC_PASSWORD" "$kibana/api/status")" = 200 ]; then
        ready=yes
        break
    fi
    sleep 5
done
test "${ready:-}" = yes

for package in aws kubernetes; do
    version="$(call "$kibana/api/fleet/epm/packages/$package" | grep -o '"latestVersion":"[^"]*"' | head -1 | cut -d'"' -f4)"
    call --request POST "$kibana/api/fleet/epm/packages/$package/$version" --data '{"force": true}' >/dev/null
    echo "parsing for $package $version is installed"
done
