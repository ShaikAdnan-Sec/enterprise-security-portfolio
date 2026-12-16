# DORA Register of Information

!!! abstract "What this demonstrates"
    - **Skills:** reading a regulatory template, comparing a register with the arrangements that exist, turning a legal duty into an automated check
    - **Standards:** DORA (Regulation (EU) 2022/2554) Article 28(3), the register templates of Implementing Regulation (EU) 2024/2956, LEI check digits (ISO 17442)
    - **Evidence:** [the register as found](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/tree/main/lab/dora-register/register), [the arrangements that exist](actual-arrangements.yaml), [check](check.py), [test](test_register.py)

Orvessa Europe B.V. is a payment institution, so DORA makes it keep a register of every contract it has with an ICT third-party provider and hand it to its supervisor on request. This folder holds that register as the European IT lead left it in September 2026, when the DORA programme had started and the register was half done. It is one of the documents [program 00](../../programs/00-initial-assessment/README.md) asks for, and [program 03](../../programs/03-third-party-and-supply-chain-risk/README.md) completes it.

## The register

Seven of the regulation's templates are kept, one CSV file each, with the columns a small payment institution needs to fill first. The full template set has more columns and is produced by program 03.

| File | Template | What it records |
|---|---|---|
| `b_01_01_entity.csv` | B_01.01 | The entity that keeps the register |
| `b_02_01_arrangements.csv` | B_02.01 | Each contract with a provider |
| `b_02_02_services.csv` | B_02.02 | What each contract covers, where the data is and which function depends on it |
| `b_05_01_providers.csv` | B_05.01 | The providers and their legal entity identifiers |
| `b_05_02_supply_chain.csv` | B_05.02 | Who the providers themselves depend on |
| `b_06_01_functions.csv` | B_06.01 | The business functions, whether they are critical, and how fast they must recover |
| `b_07_01_assessments.csv` | B_07.01 | Audits, exit plans and alternatives for the services behind critical functions |

`actual-arrangements.yaml` lists what Orvessa Europe really uses. It is the lab's answer key and plays no part in the company.

## Seeded condition

| ID | Weakness | Held in place by |
|---|---|---|
| SC-76 | The register is incomplete. Two of four providers are missing, GitHub, which holds the settlement service's source and images, and the contractor who administers the Azure subscription; Microsoft's Entra ID contract is missing too. The only critical function has no recovery point, its Azure service has no assessment, no data location and no cost, and the supply chain template is empty | [test_register.py](test_register.py), which expects exactly these 18 gaps |

## Running it

```
python lab/dora-register/check.py
python -m pytest lab/dora-register
```

`check.py` prints every gap and exits with an error while there is one, so program 03 can use it unchanged as the test that its register is complete. The tests also prove that a complete register passes, that a wrong LEI check digit is found and that a provider missing from the register is found. They run in the [repository checks](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/repository-checks.yml).

The Orvessa identifiers are invented and only their check digits are valid. Microsoft and GitHub are named because the lab really uses them; the contract terms shown for them are invented.
