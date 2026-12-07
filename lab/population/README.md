# Synthetic Workforce

!!! abstract "What this demonstrates"
    - **Skills:** identity data modelling, directory design, joiner-mover-leaver realism, deterministic test data generation, Python testing
    - **Standards:** CIS Controls v8.1 safeguards 5 and 6 (account and access management) as the target the IAM program later measures against
    - **Evidence:** [generator](generate.py), [model](org-model.yaml), [tests](test_generate.py), [summary](SUMMARY.md)

Orvessa needs people before it can be secured. This generator produces the HR system of record for all three directory-backed entities and the directory plan that provisioning turns into Active Directory and Entra ID objects. The same seed always produces the same company, so every finding later in the portfolio can be reproduced.

## What it produces

| Output | Contents | Used by |
|---|---|---|
| `hr_employees.csv` | Every person: name, entity, department, title, grade, manager, location, employment type, hire, contract end and termination dates, status | Provisioning, joiner-mover-leaver automation (program 06), insider risk (program 17) |
| `hr_events.csv` | Hire, move and leave events with dates and departments | Joiner-mover-leaver automation, access reviews |
| `directory_plan.json` | OUs, user and admin accounts, groups, memberships, service accounts, Entra app registrations | Active Directory and Entra ID provisioning |
| [SUMMARY.md](SUMMARY.md) | Counts by entity, department, location, event and object type, with the output fingerprint | This page and CI drift check |

The data files are generated at build time into `output/` and are not committed. All people are fictional.

## Realism built in

| Aspect | How it is modelled |
|---|---|
| Names | Malay, Chinese, Indian, Sarawak native, Dutch and international naming conventions, weighted by each location's population mix, including patronymic forms (bin, binti, a/l, a/p, anak) |
| Organisation | 30 Group departments, 8 Sendera departments and 6 Orvessa Europe departments with grades, titles and reporting lines up to the executive team; the security team matches the [company profile](../../company/company-profile.md) exactly |
| Locations | HQ, data centre, DR site, Singapore, Amsterdam, 14 service centres and 5 Sendera branches |
| Workforce mix | Permanent staff, contractors in IT and engineering, interns |
| Lifecycle | Leavers in the last 18 months, movers who changed department, contractors whose contract end date has already passed |
| Access drift | Movers keep their previous department's group membership; closed projects keep their members; legacy groups have no members and no description |
| Directory differences between entities | Group users follow `first.last` with a routable UPN and separate admin accounts for privileged IT staff; Sendera uses `initial+surname` with a non-routable `sendera.local` UPN, one flat staff OU and no separate admin accounts; Orvessa Europe users are cloud-only in Entra ID |
| Non-human identities | Service accounts per application, some with Kerberos SPNs, plus Entra app registrations, each with an owner who may since have left |

The [scenario seeding](../scenario-design.md) step applies specific weaknesses on top of this population. The drift above is not seeded; it is what any real directory accumulates, and the assessment has to find it like any other emergent condition.

## Run it

```bash
pip install -r tools/requirements.txt
python lab/population/generate.py
python -m pytest lab/population
```

`--seed` produces a different company with the same structure; `--out` changes the output folder.

## Tests

| Test | What it proves |
|---|---|
| Determinism | The same seed gives byte-identical output |
| Headcounts | Every department matches the model |
| Uniqueness | Employee IDs, account names and UPNs are unique across entities that share a domain |
| Reporting lines | Every entity forms one tree with no cycles and no cross-entity managers |
| Lifecycle dates | Hire, contract end and termination dates are consistent |
| Access drift | Every mover still holds their previous department's group |
| References | Every membership points at an existing group or account |
| Security team | Matches the company profile and reports to the CRO through the CISO |
| Ownership | Every service account and app registration has a recorded owner |
