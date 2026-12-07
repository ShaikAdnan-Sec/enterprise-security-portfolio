# OrvessaPay Customers and Transactions

!!! abstract "What this demonstrates"
    - **Skills:** synthetic data engineering, payment and wallet domain modelling, fraud pattern design, privacy-safe test data, Python testing
    - **Standards:** PCI DSS tokenisation concepts, PDPA data minimisation, MITRE ATT&CK T1110.004 and T1451 behaviours in application data
    - **Evidence:** [generator](generate.py), [model](model.yaml), [tests](test_generate.py), [summary](SUMMARY.md)

OrvessaPay needs customers, money movement and logins before fraud, data security, privacy, application security and AI work can be done on it. This generator produces a 90-day history for 50,000 wallet customers in Malaysia and Singapore, in the style of the PaySim mobile money simulation, with labelled fraud mixed into normal behaviour.

## What it produces

| Output | Contents | Used by |
|---|---|---|
| `customers.csv` | Identity, KYC level and document reference, wallet, currency, BNPL eligibility | RDS, KYC storage, privacy and data security work |
| `devices.csv` | Mobile devices per customer, including devices added by attackers | Device binding and account takeover detection |
| `cards.csv` | Tokenised cards: token, BIN, last four digits, expiry | Application database |
| `card_vault.csv` | Full card numbers, kept apart from everything else | Card vault; the target of data discovery and DLP |
| `merchants.csv` | Merchants with MCC, city, terminals and risk tier | Merchant payments and bill payments |
| `transactions.csv` | Every money movement with balances before and after on both sides, status, failure reason and fraud label | Fraud detection, SIEM, data pipelines |
| `auth_events.csv` | Logins, failures, one-time passcode resets and new device registrations with IP and device | Identity threat detection, credential stuffing detection |
| `fraud_cases.csv` | Each fraud case with its pattern, start time and customers involved | Ground truth for detection metrics |

Data files are generated into `output/` and are not committed. [SUMMARY.md](SUMMARY.md) records the counts and the output fingerprint.

## Behaviour

| Behaviour | How it is modelled |
|---|---|
| Activity | Each customer has their own activity level, so a few customers are very active and most are occasional |
| Daily rhythm | Transactions follow Malaysian and Singaporean waking hours; timestamps are stored in UTC |
| Money movement | Merchant payments, P2P transfers to a personal circle of contacts, top-ups by card, FPX or PayNow, bill payments, withdrawals and BNPL repayments |
| Balances | Every transaction carries exact balances before and after; customers usually top up just before a payment they cannot cover, and the rest are declined |
| Promotions | One cashback credit per customer per month for a qualifying top-up |
| Failures | Declines, timeouts and insufficient funds at realistic rates |

## Labelled fraud

| Pattern | What happens | Seeded condition |
|---|---|---|
| Account takeover | A one-time passcode reset and a new device from an unfamiliar address, then transfers that drain the wallet to mule accounts | SC-67 |
| Money mule | Recently opened accounts receive stolen funds and forward or withdraw them within hours | SC-68 |
| Promotion abuse | Several cashback credits for one top-up within the same second | SC-66 |
| Card testing | A fresh device tries dozens of stolen cards with tiny top-ups, mostly declined | — |
| Credential stuffing | Bursts of failed logins across thousands of usernames from a small set of addresses, with a few successes | SC-35 |

Labels are ground truth for measuring detection, not inputs to it. Fraud is rare, as in real data, so precision and recall matter more than accuracy.

## Safe by construction

Every identifier looks real to detection tools but cannot belong to a real person or system:

| Identifier | Rule |
|---|---|
| Malaysian national ID | Correct `YYMMDD-PB-####` shape with place-of-birth code `00`, which is never issued |
| Singapore NRIC | Correct shape with a check letter from the set never valid for S and T prefixes |
| Phone numbers | `+600…` and `+650…`, which no Malaysian or Singaporean number can start with |
| Email addresses | `example.com`, `example.net` and `example.org`, reserved for documentation |
| Card numbers | Luhn-valid 16-digit numbers on the `411111` test BIN |
| IP addresses | Only the documentation ranges in RFC 5737 (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and RFC 3849 (`2001:db8::/32`) |

## Run it

```bash
pip install -r tools/requirements.txt
python lab/customers/generate.py
python lab/customers/generate.py --scale small
python -m pytest lab/customers
```

The standard scale takes about a minute and writes about 530 MB. The small scale is used by the tests.

## Tests

| Test | What it proves |
|---|---|
| Determinism | The same seed gives byte-identical output |
| Safe identifiers | Every ID, phone, email, card number and IP follows the rules above |
| Tokenisation | Full card numbers appear only in the vault, and tokens match the vault's last four digits |
| Window | Every event falls inside the 90-day window |
| References | Customers, merchants, cards and devices resolve, currencies match, and transfers stay within a country |
| Balances | Replaying every transaction reproduces each recorded balance exactly and no balance goes negative |
| Failure rate | Failures stay below 8% |
| Fraud coverage | Every pattern is present and every fraud row belongs to a recorded case |
| Account takeover | Reset, new device and login come before the transfers, which go only to mule accounts |
| Promotions | Legitimate cashback happens at most once per customer per month; every abusive credit is a cashback |
