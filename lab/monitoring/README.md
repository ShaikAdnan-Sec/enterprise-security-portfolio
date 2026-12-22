# Monitoring Platform

!!! abstract "What this demonstrates"
    - **Skills:** running Elastic Security on one server, least-privilege log shipping, collecting AWS logs across accounts without stored keys, testing a security platform with the same files that production uses
    - **Standards:** CIS Controls v8.1 safeguards 8.2, 8.5, 8.9 and 8.11, NIST SP 800-92, NIST CSF 2.0 DE.CM
    - **Evidence:** [platform](compose.yaml), [first-start setup](setup.sh), [AWS collector](collector.yaml), [cluster log shipper](../applications/orvessapay/kubernetes/monitoring/agent.yaml), [arrival check](check.py), [CI run](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/monitoring.yml)

Elastic Security 9.6 for the group's AWS zones. It runs on one server in the security account, separate from the accounts it watches, and is switched on and off with [Zone C](../infrastructure/aws/zone-c/README.md).

## What reaches it

| Source | Path | Stored as |
|---|---|---|
| Container logs of OrvessaPay and Keycloak | An Elastic Agent on every worker node, over TLS through the peering between the two accounts | `logs-kubernetes.container_logs` |
| CloudTrail of the production account | Log archive bucket, announced through a queue | `logs-aws.cloudtrail` |
| Network flow logs | Log archive bucket, announced through a queue | `logs-aws.vpcflow` |
| Load balancer access logs | Log archive bucket, announced through a queue | `logs-aws.elb_logs` |
| EKS audit, API and sign-in logs | Read from the production account's log group through a role that can read that group only | `logs-aws.cloudwatch_logs` |

The archive in S3 keeps every AWS log for a year whether this server runs or not. The server itself is rebuilt for each session, so what it holds lasts as long as the session.

## Running it locally

```
python lab/monitoring/new-env.py
docker compose --file lab/monitoring/compose.yaml up --detach
bash lab/monitoring/try-cluster.sh
```

`new-env.py` makes a certificate and passwords for this machine, kept out of git. `try-cluster.sh` starts a local Kubernetes cluster, ships its container logs, and waits until they can be found through Kibana. Kibana answers on `https://localhost:5601`.

## What is correct on purpose

| Area | Implementation |
|---|---|
| Transport | Elasticsearch and Kibana answer only over TLS, and every client verifies their certificate and name |
| Log shippers | They sign in as `shipper`, which can add records to `logs-*` and can neither read nor change or delete any |
| Secrets | In AWS, passwords and the certificate key come from encrypted parameters that only this server's role can read; the start-up instructions hold none |
| Versions | Images are pinned by version and digest |

## Not in place yet

Detection rules are not switched on, and no one is on watch: [program 13](../../programs/13-security-operations-and-detection/README.md) builds both on top of this platform.

## Tests

| Layer | What runs |
|---|---|
| CI | The platform starts from an empty disk with the files AWS uses, a cluster ships its container logs to it, and they are found again through Kibana |
| Infrastructure | [Terraform tests](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/infrastructure/aws/zone-c/tests/zone_c.tftest.hcl) that only the allowlist reaches Kibana, only worker nodes reach Elasticsearch, and no password is in the start-up instructions |
| Live | The switch-on of Zone C waits until every source in the table above has delivered. On 2026-12-22 container, CloudTrail, flow and cluster logs were [found through Kibana](../infrastructure/aws/zone-c/README.md#proven-on-aws); real load balancer entries are [not proven yet](../infrastructure/aws/zone-c/README.md#not-proven-yet) |
