# Lab Architecture

How Orvessa Financial Group is built for real, within the author's hardware and a controlled cloud budget.

## 1. Constraints

| Resource | Available | Consequence |
|---|---|---|
| Laptop CPU | Intel Core Ultra 7 155H (16 cores, 22 threads) | Enough for several VMs at once |
| Laptop RAM | 16 GB LPDDR5X at 7467 MT/s, soldered and not upgradeable | At most ~10 GB of VMs at once |
| Laptop disk | ~219 GB free of 954 GB | Local VMs capped at ~120 GB using linked clones; a 1 TB external USB-C SSD is recommended for base images and evidence archives |
| Cloud | Budget available, spend must be efficient | Cloud hosts the data centres; everything is code and is shut down when idle |

## 2. Design decision

The data centres and cloud platforms run in AWS and Azure. The laptop plays the role of a branch office and the security team's workstations, connected over WireGuard. This is how a real hybrid enterprise is laid out, so the split adds realism instead of compromising it.

```mermaid
graph LR
    subgraph Laptop["Laptop — branch office and security team"]
        WS01[WS01 Win 11<br/>Group user]
        WS02[WS02 Win 11<br/>admin PAW]
        SWS01[SWS01 Win 11<br/>unmanaged Sendera user]
        KALI[Kali<br/>offensive]
        ANA[Analyst VM<br/>forensics]
        AND[Android emulator<br/>mobile testing]
    end
    subgraph AWS["AWS Organization — Asia Pacific (Malaysia)"]
        subgraph SHARED["shared-services"]
            WG[WireGuard gateway]
        end
        subgraph ZA["zone-a-datacentre"]
            DC[DC01 DC02<br/>AD DS]
            CA[CA01<br/>AD CS]
            SYNC[SYNC01<br/>Entra Connect Sync]
            FS[FS01 file server]
            LEG[LEG01<br/>legacy NTLM app]
            JMP[JMP01<br/>vendor jump host]
            OPN[OPNsense<br/>CDE firewall]
            SW[APP01 payment switch<br/>DB01 PostgreSQL]
            BMS[BMS01<br/>BACnet/Modbus sim]
            NSM[NSM01<br/>Zeek + Suricata]
        end
        subgraph ZB["zone-b-sendera"]
            SDC[SDC01<br/>Server 2025 DC]
            LMS[LMS01<br/>loan system]
            RAS[RAS01<br/>remote access]
        end
        subgraph ZC["zone-c-prod / staging"]
            EKS[EKS<br/>OrvessaPay services]
            RDS[RDS PostgreSQL]
            S3[S3 KYC storage]
            LLM[Support assistant]
            KC[Keycloak<br/>customer identity]
        end
        subgraph SEC["security"]
            ELK[Elastic Security<br/>SIEM + Fleet]
            LOGS[Log archive]
            TOOLS[OpenCTI, DefectDojo,<br/>Shuffle, DFIR-IRIS]
        end
    end
    subgraph AZ["Azure — Sweden Central"]
        ZD[Zone D<br/>App Service, Azure SQL,<br/>Key Vault, Storage]
        SENT[Microsoft Sentinel<br/>Defender for Cloud]
    end
    ENTRA[Entra ID tenant<br/>Microsoft 365]
    GH[Lab GitHub org<br/>code + Actions]
    Laptop <-->|WireGuard| WG
    WG --- ZA
    WG --- ZB
    ZA <-->|peering + forest trust| ZB
    SYNC --> ENTRA
    GH -->|OIDC deploys| ZC
    GH -->|OIDC deploys| ZD
    ZA --> ELK
    ZB --> ELK
    ZC --> LOGS
    LOGS --> ELK
    ZD --> SENT
    ENTRA --> SENT
    SENT <-->|federation| ELK
```

## 3. Component placement

| Component | Location | Size | Runs when |
|---|---|---|---|
| DC01, DC02 — Windows Server 2025 | Zone A | t3.medium each | Any Zone A or B work |
| CA01 — AD Certificate Services | Zone A | t3.medium | Identity and PKI phases |
| SYNC01 — Entra Connect Sync, replaced by Entra Cloud Sync agents in program 06 | Zone A | t3.medium | Identity and Microsoft phases |
| FS01 — file server | Zone A | t3.medium | Data security, ransomware scenarios |
| LEG01 — Windows Server 2025 running the legacy NTLM-dependent reconciliation app | Zone A | t3.medium | Baseline, identity and offensive phases |
| JMP01 — vendor jump host | Zone A | t3.medium | Third-party and offensive phases |
| OPNsense — CDE segmentation | Zone A | t3.small | CDE and network phases |
| APP01, DB01 — [card payment switch](applications/payment-switch/README.md) (jPOS), HSM and card network simulators | Zone A | t3.small each | CDE, PCI DSS and resilience phases |
| BMS01 — BACnet and Modbus simulator | Zone A | t3.micro | OT/IoT phase |
| NSM01 — Zeek and Suricata fed by VPC Traffic Mirroring | Zone A | t3.large | Detection, IR and OT phases |
| SDC01 — Windows Server 2025 DC, kept on the image of 2026-12-29 by the scenario | Zone B | t3.medium | Any Zone B work |
| LMS01 — [Sendera loan management system](applications/loan-system/README.md) (ASP.NET Core 10 with SQL Server 2025 on the same server, as Sendera runs it) | Zone B | t3.large, for SQL Server's memory beside IIS | Zone B work |
| RAS01 — remote access gateway: Windows Server 2025 Routing and Remote Access, IKEv2 only, fully patched | Zone B | t3.small, as Windows Server 2025 needs 2 GB | Assessment and offensive phases |
| NAS01 — head office NAS for the weekly backups (Samba on Ubuntu 26.04) | Zone B | t4g.micro | Zone B work |
| [EKS cluster](infrastructure/aws/zone-c/README.md) with OrvessaPay's services and Keycloak | Zone C | 2 × t3.large nodes | Cloud, AppSec, mobile, fraud and AI phases only |
| RDS, S3, support assistant | Zone C | db.t4g.micro, S3, Claude Sonnet 5 on Amazon Bedrock in Singapore, on 2026-12-29 the only Claude model Bedrock served there on demand | Same as EKS; the model is charged per question |
| Merchant dashboard and staff back-office console (TypeScript) | Zone C | Served from EKS | Application security, fraud and insider risk phases |
| Fraud and finance analytics on BigQuery | Google Cloud | BigQuery within the free tier | Fraud, data security and cloud phases |
| [Elastic Security](monitoring/README.md) | Security account | t3.xlarge | Whenever any AWS zone runs |
| OpenCTI, DefectDojo, Shuffle, DFIR-IRIS | Security account | t3.large, started per phase | Phases that use them |
| WireGuard gateway | Shared services | t4g.nano | Whenever the laptop connects |
| [Zone D](infrastructure/azure/zone-d/README.md) platform and Sentinel | Azure Sweden Central | Azure SQL serverless within the free offer, storage, Key Vault, Sentinel with an ingestion cap | Kept; under US$1 a month |
| Zone D [settlement service](applications/settlement/README.md), Bastion and management server | Azure Sweden Central | App Service P0v3, Bastion Basic, D2as v7 with Windows Server 2025 | Only while in use, and off every night; Zone D, Microsoft and DORA phases |
| WS01, WS02 — Windows 11 Enterprise evaluation | Laptop | 4 GB each | Endpoint, identity, attack scenarios |
| SWS01 — Windows 11, unmanaged and behind on updates | Laptop | 4 GB | Sendera scenarios |
| Kali Linux | Laptop | 4 GB | Offensive phases |
| Analyst VM (SIFT and REMnux tools) | Laptop | 4 GB | Forensics and malware analysis |
| Android emulator | Laptop | 3 GB | Mobile security phase, with Kali; the [app's own emulator tests](applications/orvessapay/android/README.md#tests) run on GitHub's runners, because the laptop cannot run an emulator beside the platform |

## 4. Laptop run profiles

The laptop never runs everything at once. Each activity has a fixed profile that stays under 10 GB of VM memory.

| Profile | VMs | VM memory |
|---|---|---|
| Build and administration | WS02 | 4 GB |
| User simulation | WS01 + SWS01 | 8 GB |
| Attack | Kali + WS01 | 8 GB |
| Attack across the trust | Kali + SWS01 | 8 GB |
| Investigation | Analyst VM + WS01 | 8 GB |
| Mobile testing | Android emulator + Kali (Burp, Frida) | 7 GB |

Hypervisor: VMware Workstation Pro (free for personal use). Base images are built with Packer and every VM is a linked clone.

## 5. Scale without hardware

| Element | Scale | Method |
|---|---|---|
| Users | 3,416 Group + 180 Sendera + 40 Orvessa Europe | [Synthetic workforce generator](population/README.md), provisioned through the joiner-mover-leaver automation built in program 06 |
| Groups, OUs, delegations | ~700 groups across department, location, application, file share, mailbox, project, distribution and legacy kinds | Generated from the HR dataset and application catalogue; exact counts in the [workforce summary](population/SUMMARY.md) |
| Service accounts and app registrations | ~130 | Generated with owners, some of whom have left, and Kerberos SPNs where the application uses them |
| Activity | Logons, file access and application use for everyone at work that day; email and web traffic later | [Daily schedule](activity/README.md) acted out by agents, next on WS01, SWS01 and in the cloud |
| Customers and transactions | 50,000 OrvessaPay customers, ~1.9 million transactions and ~1.16 million login events over 90 days | [Customer generator](customers/README.md) in the style of PaySim, loaded into RDS |

## 6. Accounts, tooling and external presence

| Item | Choice |
|---|---|
| AWS | Organizations: management, security, shared-services, zone-a-datacentre, zone-b-sendera, zone-c-prod, zone-c-staging, and a forgotten sandbox account |
| AWS region | ap-southeast-5 (Malaysia); ap-southeast-1 (Singapore) for any service not yet available there |
| Azure | One subscription in Sweden Central under the lab Entra ID tenant |
| GitHub | The free organisation `orvessa-group`, whose private repository holds [OrvessaPay's code and pipeline](delivery/README.md) |
| Google Cloud | One project for OrvessaPay fraud and finance analytics in BigQuery, in asia-southeast1 |
| Domain | A lab-owned public domain, so external discovery, email authentication and phishing simulations are realistic |
| Infrastructure as code | Terraform with remote state in S3 and state locking |
| Configuration | Ansible for Windows and Linux; Group Policy exported and versioned |
| Images | Packer |
| CI/CD | GitHub Actions with OIDC federation to AWS, Azure and Google Cloud (Workload Identity Federation); no stored cloud keys |
| Secrets | Lab credentials generated per build, stored in AWS Secrets Manager, never committed |
| Exposure | Every "internet-facing" service allowlisted, as set out in the [safety rules](../docs/safety-and-rules-of-engagement.md) |

## 7. Versions

Every platform runs a supported, current release, as set out in the [technology baseline](../docs/technology-baseline.md). Legacy risk is created through configuration and overdue patching on current platforms, never by building end-of-life operating systems.

## 8. Cost control

| Control | Effect |
|---|---|
| One Terraform root per zone | Only the zone being worked on runs |
| Scheduled stop of all instances every night; in Zone D everything charged by the hour is deleted | No forgotten overnight spend |
| AWS Budgets and Azure cost alerts at 50%, 80% and 100% | Early warning by email |
| No NAT gateways; egress through the WireGuard gateway instance | Removes the largest fixed networking cost |
| VPC peering instead of Transit Gateway | No per-attachment hourly charge |
| EKS created only for Zone C phases, destroyed afterwards | Avoids the always-on control plane fee |
| Sentinel daily ingestion cap | Prevents runaway log charges |
| Idle zones snapshotted and volumes deleted after two weeks | Storage cost only for snapshots |
| Cost allocation tags per zone and phase | Spend reported per phase in each release |

Estimated spend: roughly US$100–250 per month in active phases at 80–120 running hours, including Microsoft licences, and under US$30 per month when idle. This is a planning estimate; actual spend is tracked against the budget alerts and published per phase.
