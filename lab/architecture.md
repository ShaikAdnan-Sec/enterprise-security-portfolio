# Lab Architecture

How Orvessa Financial Group is built for real, within the author's hardware and a controlled cloud budget.

## 1. Constraints

| Resource | Available | Consequence |
|---|---|---|
| Laptop CPU | Intel Core Ultra 7 155H (16 cores, 22 threads) | Enough for several VMs at once |
| Laptop RAM | 16 GB LPDDR5X at 7467 MT/s, soldered and not upgradeable | Laptop can run at most ~10 GB of VMs at once |
| Laptop disk | ~219 GB free of 954 GB | Local VMs capped at ~120 GB using linked clones |
| Cloud | Budget available, spend must be efficient | Cloud hosts the data centres; everything is code and is shut down when idle |

## 2. Design decision

The data centres and cloud platform run in AWS. The laptop plays the role of a branch office and the security team's workstations, connected to the cloud over WireGuard. This is how a real hybrid enterprise is laid out, so the split adds realism instead of compromising it.

```mermaid
graph LR
    subgraph Laptop["Laptop — branch office and security team"]
        WS01[WS01 Win 11<br/>Group user]
        WS02[WS02 Win 11<br/>Group admin PAW]
        SWS01[SWS01 Win 10<br/>Sendera user]
        KALI[Kali<br/>offensive]
        ANA[Analyst VM<br/>forensics]
    end
    subgraph AWS["AWS Organization — Asia Pacific (Malaysia)"]
        subgraph SHARED["shared-services account"]
            WG[WireGuard gateway]
        end
        subgraph ZA["zone-a-datacentre account"]
            DC[DC01 DC02<br/>AD DS]
            CA[CA01<br/>AD CS]
            SYNC[SYNC01<br/>Entra Connect]
            FS[FS01<br/>file server]
            JMP[JMP01<br/>vendor jump host]
            OPN[OPNsense<br/>CDE firewall]
            SW[APP01 payment switch<br/>DB01 PostgreSQL]
            BMS[BMS01<br/>building mgmt]
        end
        subgraph ZB["zone-b-sendera account"]
            SDC[SDC01<br/>Server 2016 DC]
            LMS[LMS01<br/>loan system]
            RAS[RAS01<br/>remote access]
        end
        subgraph ZC["zone-c-prod / staging accounts"]
            EKS[EKS cluster<br/>OrvessaPay services]
            RDS[RDS PostgreSQL]
            S3[S3 KYC storage]
            LLM[Support assistant]
        end
        subgraph SEC["security account"]
            ELK[Elastic Security<br/>SIEM + Fleet]
            LOGS[Log archive]
        end
    end
    ENTRA[Entra ID tenant]
    GH[GitHub org<br/>OrvessaPay code + Actions]
    Laptop <-->|WireGuard| WG
    WG --- ZA
    WG --- ZB
    ZA <-->|peering + forest trust| ZB
    SYNC --> ENTRA
    GH -->|deploys| ZC
    ZA --> ELK
    ZB --> ELK
    ZC --> LOGS
    LOGS --> ELK
```

## 3. Component placement

| Component | Location | Size | Runs when |
|---|---|---|---|
| DC01, DC02 — Windows Server 2022 | Zone A | t3.medium each | Any Zone A or B work |
| CA01 — AD Certificate Services | Zone A | t3.medium | Identity and PKI phases |
| SYNC01 — Entra Connect | Zone A | t3.medium | Identity and cloud identity phases |
| FS01 — file server | Zone A | t3.medium | Data security, ransomware scenarios |
| JMP01 — vendor jump host | Zone A | t3.medium | Third-party and offensive phases |
| OPNsense — CDE segmentation | Zone A | t3.small | CDE and network phases |
| APP01, DB01 — payment switch simulator | Zone A | t3.small each | CDE, PCI DSS and resilience phases |
| BMS01 — building management simulator | Zone A | t3.micro | OT/IoT phase |
| SDC01 — Windows Server 2016 DC | Zone B | t3.medium | Any Zone B work |
| LMS01 — loan management system | Zone B | t3.medium | Zone B work |
| RAS01 — remote access gateway | Zone B | t3.micro | External assessment, offensive phases |
| EKS cluster with ~6 representative services | Zone C | 2 × t3.large nodes | Cloud, AppSec and AI phases only |
| RDS, S3, support assistant | Zone C | db.t4g.micro, S3, hosted model API | Cloud, AppSec and AI phases only |
| Elastic Security (Elasticsearch, Kibana, Fleet) | Security account | t3.xlarge | Whenever any zone runs |
| WireGuard gateway | Shared services | t4g.nano | Whenever the laptop connects |
| Entra ID tenant | Microsoft cloud | Free tier; P2 and Microsoft 365 trial licences timed to the identity and BEC phases | Always on (no compute cost) |
| WS01, WS02 — Windows 11 Enterprise evaluation | Laptop | 4 GB each | Endpoint, identity, attack scenarios |
| SWS01 — Windows 10 (end of support) | Laptop | 3 GB | Sendera scenarios |
| Kali Linux | Laptop | 4 GB | Offensive phases |
| Analyst VM (SIFT tools, REMnux tools) | Laptop | 4 GB | Forensics and malware analysis |

## 4. Laptop run profiles

The laptop never runs everything at once. Each activity has a fixed profile that stays under 10 GB of VM memory.

| Profile | VMs | VM memory |
|---|---|---|
| Build and administration | WS02 | 4 GB |
| User simulation | WS01 + SWS01 | 7 GB |
| Attack | Kali + WS01 | 8 GB |
| Attack across the trust | Kali + SWS01 | 7 GB |
| Investigation | Analyst VM + WS01 | 8 GB |

Hypervisor: VMware Workstation Pro (free for personal use). Base images are built with Packer and every VM is a linked clone, keeping total local disk use under 120 GB.

## 5. Scale without hardware

A large enterprise is represented by a few machines per tier plus generated data at enterprise scale:

| Element | Scale | Method |
|---|---|---|
| Users | 3,400 Group + 180 Sendera | Synthetic HR dataset generated in Python, provisioned to AD and Entra ID through the joiner-mover-leaver automation built in program 06 |
| Groups, OUs, delegations | ~1,200 groups across departments, locations and applications | Generated from the HR dataset and application catalogue |
| Service accounts and app registrations | ~150 | Generated with realistic owners, SPNs and permissions |
| Activity | Continuous logons, file access, email and web traffic | Scheduled user-simulation scripts on WS01 and SWS01 |
| Customers | 50,000 OrvessaPay accounts | Synthetic records in RDS |

## 6. Accounts and tooling

| Item | Choice |
|---|---|
| Cloud | AWS Organizations: management, security, shared-services, zone-a-datacentre, zone-b-sendera, zone-c-prod, zone-c-staging, and a forgotten sandbox account |
| Region | ap-southeast-5 (Malaysia); ap-southeast-1 (Singapore) for any service not yet available there |
| Infrastructure as code | Terraform with remote state in S3 and state locking |
| Configuration | Ansible for Windows and Linux; Group Policy exported and versioned |
| Images | Packer |
| CI/CD | GitHub Actions for both the OrvessaPay application and this repository's checks |
| Secrets | Lab credentials generated per build, stored in AWS Secrets Manager, never committed |

## 7. Cost control

| Control | Effect |
|---|---|
| One Terraform root per zone | Only the zone being worked on runs |
| Scheduled stop of all instances every night | No forgotten overnight spend |
| AWS Budgets alerts at 50%, 80% and 100% of the monthly limit | Early warning by email |
| No NAT gateways; egress through the WireGuard gateway instance | Removes the largest fixed networking cost |
| VPC peering instead of Transit Gateway | No per-attachment hourly charge |
| EKS created only for Zone C phases, destroyed afterwards | Avoids the always-on control plane fee |
| Idle zones snapshotted and volumes deleted after two weeks | Storage cost only for snapshots |
| Cost allocation tags per zone and phase | Spend reported per phase in the repository |

Estimated spend: roughly US$60–150 per month in active build phases at 80–120 running hours, and under US$25 per month when idle. This is a planning estimate; actual spend is tracked against the budget alarm and published per phase.
