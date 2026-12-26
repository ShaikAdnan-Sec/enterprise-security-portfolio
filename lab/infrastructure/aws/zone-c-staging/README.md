# Zone C staging: where OrvessaPay's changes are tried

!!! abstract "What this demonstrates"
    - **Skills:** a second environment from the same Terraform modules as production, separated by account, network, state and switch, sized from what the platform asks for
    - **Standards:** CIS Controls v8.1 safeguard 16.8, PCI DSS 4.0.1 requirement 6.5.3
    - **Evidence:** [settings](main.tf), [platform module](../modules/orvessapay/main.tf), [log archive module](../modules/log-archive/main.tf), [Terraform tests](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/infrastructure/aws/zone-c-staging/tests/zone_c_staging.tftest.hcl), [test that it differs from production only in its settings](../../test_zone_c.py)

OrvessaPay tries its changes in an AWS account of its own before they reach [production](../zone-c/README.md).

**Status:** written and tested offline with stand-in providers. Nothing of it exists in AWS yet: the identity that builds it, its on and off workflows and the delivery pipeline that deploys to it come next, and the first switch-on waits for the owner's approval of its price.

## How it differs from production

| Setting | Production | Staging |
|---|---|---|
| Account | `orvessa-zone-c-prod` | `orvessa-zone-c-staging` |
| Network | 10.50.0.0/16 | 10.51.0.0/16 |
| Worker nodes | Two t3.large | One t3.large |
| Switch-off tag | `zone-c` | `zone-c-staging`, so switching one off leaves the other alone |
| Monitoring | Elastic Security | None; its trail, flow logs and load balancer log go to an archive of their own in the security account |
| Lab authority | Its own | Its own, so a certificate of one is not trusted in the other. Both use the names under `orvessapay.example`, which never exist outside a client's own settings |

Everything else is the same code. The seeded conditions SC-30 and SC-31 belong to that code, so staging carries them too.

## Size

The platform's twelve deployments ask for 2 GB of memory and 0.8 processors together, and their limits add up to 6.6 GB. One t3.large has 8 GB and two processors. This is the sum of the settings in the [manifests](../../../applications/orvessapay/kubernetes/base/services.yaml), not a measurement; the first switch-on measures it.
