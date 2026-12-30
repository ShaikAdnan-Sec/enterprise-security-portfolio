# Monitoring Platform

!!! abstract "What this demonstrates"
    - **Skills:** running Elastic Security on one server, least-privilege log shipping, collecting AWS logs across accounts without stored keys, testing a security platform with the same files that production uses
    - **Standards:** CIS Controls v8.1 safeguards 8.2, 8.5, 8.9 and 8.11, NIST SP 800-92, NIST CSF 2.0 DE.CM
    - **Evidence:** [platform](compose.yaml), [first-start setup](setup.sh), [AWS collector](collector.yaml), [cluster log shipper](../applications/orvessapay/kubernetes/monitoring/agent.yaml), [arrival check](check.py), [CI run](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/monitoring.yml)

Elastic Security 9.6 for the group's AWS zones. It runs on one server in the security account, separate from the accounts it watches, in a [stack of its own](../infrastructure/aws/monitoring/main.tf) with its own certificate authority and its own build and switch-off roles. [Zone A](../infrastructure/aws/zone-a/README.md) and [Zone C](../infrastructure/aws/zone-c/README.md) each switch it on before their own build. A zone's switch-off switches it off too, unless another zone's run is still under way, and the nightly switch-off removes it whatever runs. Each zone peers with its network, opens its port to that zone's shippers only and, where the platform pulls logs, tells it where they are in a parameter the server reads when it starts. The zones cannot reach each other through it: peering does not pass traffic on.

## What reaches it

| Source | Path | Stored as |
|---|---|---|
| Container logs of OrvessaPay and Keycloak | An Elastic Agent on every worker node, over TLS through the peering between the two accounts | `logs-kubernetes.container_logs` |
| CloudTrail of the production account | Log archive bucket, announced through a queue | `logs-aws.cloudtrail` |
| Network flow logs | Log archive bucket, announced through a queue | `logs-aws.vpcflow` |
| Load balancer access logs | Log archive bucket, announced through a queue | `logs-aws.elb_logs` |
| EKS audit, API and sign-in logs | Read from the production account's log group, from the moment this server starts, through a role that can read that group and the firewall's only | `logs-aws.cloudwatch_logs` |
| Firewall logs, every request it allowed or blocked | Read from the production account's log group `aws-waf-logs-orvessapay-prod` in the same way | `logs-aws.waf` |
| Zone A's domain controllers: Security, System, Application, Directory Service, DNS Server and PowerShell event logs | An Elastic Agent on DC01 and DC02, over TLS through the peering with Zone A, signed in as `shipper-zone-a`, which may add records only to Zone A's streams; the Directory Service and DNS Server logs have no Elastic package and keep the agent's own fields | `logs-system.security`, `logs-system.system`, `logs-system.application`, `logs-windows.directory_service`, `logs-windows.dns_server`, `logs-windows.powershell`, `logs-windows.powershell_operational`, namespace `orvessa` |

The archive in S3 keeps CloudTrail, flow and load balancer logs for a year whether this server runs or not. EKS and database logs are kept for a year as well, but in the production account itself, where an administrator of that account could delete them; database logs are not collected here yet. The server itself is rebuilt for each session, so what it holds lasts as long as the session.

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
| Log shippers | Each zone's shippers sign in as a user of their own: Zone C's as `shipper`, limited to `logs-*-orvessapay`, and Zone A's as `shipper-zone-a`, limited to `logs-*-orvessa`. Each may add records to its own zone's streams and read the cluster's health, which Elastic Agent needs to check the version, and can neither read nor change or delete any record, so one zone cannot write into another's |
| Secrets | In AWS, passwords and the certificate key come from encrypted parameters. This server's role reads them, and may otherwise only read the logs and accept [sessions opened with an AWS sign-in](../infrastructure/aws/zone-c/README.md#working-in-the-zone); the build identity, which creates them, and the owner's administrators can too. The start-up instructions hold none |
| Versions | Images are pinned by version and digest, and Elastic's parsing rules by version |

## Not in place yet

Detection rules are not switched on, and no one is on watch: [program 13](../../programs/13-security-operations-and-detection/README.md) builds both on top of this platform.

## Tests

| Layer | What runs |
|---|---|
| CI | The platform starts from an empty disk with the files AWS uses, a cluster ships its container logs to it, and they are found again through Kibana. An old and a new line of every AWS log are sent, and only the new one may [count as arrived](try-parsing.py) |
| Infrastructure | [Terraform tests](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/infrastructure/aws/zone-c/tests/zone_c.tftest.hcl) that only the allowlist reaches Kibana, only worker nodes reach Elasticsearch, and no password is in the start-up instructions |
| Live | The switch-on of Zone C waits until every source in the table above has delivered. On 2026-12-26 the first five were [found through Kibana](../infrastructure/aws/zone-c/README.md#proven-on-aws), counting only what happened since that build began, and on 2026-12-28 all six, the firewall's 164 records among them. On 2026-12-30 Zone A's [run 8](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52755971290) switched the platform on from its own stack, and its check found Security, System and Directory Service records from both domain controllers, events 4720, 4769 and 5136, and Security events parsed by the system package; [Zone A off](../infrastructure/aws/zone-a/README.md#proven-on-aws) then switched it off |
