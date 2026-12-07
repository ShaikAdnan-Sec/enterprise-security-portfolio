# Safety and Rules of Engagement

This lab contains deliberately vulnerable systems, real offensive tools and simulated malware. These rules keep it legal, contained and safe for everyone outside it. They apply to every phase and every program.

## 1. Authorised scope

Testing and attack simulation are allowed only against resources the author owns and controls:

| Resource | Identifier recorded in |
|---|---|
| AWS accounts in the lab AWS Organization | `lab/` Terraform state and build records |
| Azure subscription and the lab Entra ID tenant | `lab/` build records |
| Lab GitHub organisation and its repositories | `lab/` build records |
| Lab-owned DNS domain | `lab/` build records |
| Virtual machines on the author's laptop | `lab/architecture.md` |

Nothing outside this scope is scanned, phished, attacked or probed, including during external attack surface discovery.

## 2. Internet exposure

"Internet-facing" in the scenario means reachable from an allowlist, not from the whole internet.

| Rule | Enforcement |
|---|---|
| Seeded vulnerable services accept traffic only from the author's egress IP and the cloud attack host | Security groups and NSGs built from one allowlist variable |
| No seeded resource may have `0.0.0.0/0` or `::/0` ingress | Policy-as-code check fails the build |
| Public-read storage in scenarios is restricted to allowlisted addresses by policy | Bucket and storage policies |
| C2 servers and redirectors accept connections only from lab hosts | Security groups; torn down after each operation |

## 3. Cloud provider rules

| Provider | Rule followed |
|---|---|
| AWS | AWS penetration testing policy: only permitted services, no denial-of-service or flooding tests, no testing of AWS's own infrastructure |
| Microsoft | Microsoft Cloud Penetration Testing Rules of Engagement: only the lab tenant and subscription, no denial-of-service, no attacks on other tenants or on Microsoft |
| GitHub | Acceptable use policies; no malware hosting; offensive content limited to configurations and documentation |

## 4. Secrets and credentials

| Rule | Reason |
|---|---|
| No working credential is ever committed to this public repository | Public keys are found and abused within minutes |
| The leaked-secret scenario (SC-29) lives only in a private repository in the lab GitHub organisation, and its key is bound to a sandboxed IAM user | Realistic without public exposure |
| Gitleaks runs in CI and GitHub push protection is enabled | Second line of defence |
| Lab credentials are generated per build, stored in AWS Secrets Manager and rotated at teardown | Nothing long-lived to leak |

## 5. Phishing and social engineering

| Rule |
|---|
| Phishing, including adversary-in-the-middle simulations, targets only lab tenant mailboxes on the lab-owned domain |
| No lookalike domains of real organisations; no real brand names or logos in lures |
| Phishing infrastructure is allowlisted and destroyed after each exercise |

## 6. Malware

| Rule | Detail |
|---|---|
| No real ransomware is run | The ransomware used in case studies is an in-house simulator that encrypts only synthetic files under a fixed lab path and refuses to run outside lab hostnames |
| Real-world samples are analysed only in isolation | A cloud analysis VM with no internet egress, or the REMnux VM on a host-only network |
| Samples are never committed | Only hashes, analysis reports, YARA and Sigma rules are published |

## 7. Offensive tooling and publication

| Rule |
|---|
| Reports, commands, configurations and emulation plans are published; weaponised exploit code for unpatched real-world vulnerabilities is not |
| Any vulnerability found in real third-party software during the work is reported through coordinated disclosure before it is mentioned here |

## 8. Data

| Rule |
|---|
| All personal, financial, card and KYC data is synthetic |
| Card numbers use reserved test ranges |
| Orvessa, Sendera and all people in the scenario are fictional |

## 9. Cost safety

| Rule |
|---|
| AWS Budgets and Azure cost alerts at 50%, 80% and 100% of the monthly limit |
| Every resource is tagged by zone and phase; untagged resources are reported daily |
| One teardown command per zone, plus a nightly stop of all compute |
