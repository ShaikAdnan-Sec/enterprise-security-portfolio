# Card Payment Switch

!!! abstract "What this demonstrates"
    - **Skills:** payment switch engineering on jPOS 3 (Java 25), ISO 8583 message design, HSM command interfaces and key hierarchies (LMK, zone and terminal keys), PIN translation and IBM 3624 PIN verification, ANSI X9.19 message authentication, stand-in processing, PAN truncation and tokenisation, Python asyncio network services, deliberate-vulnerability engineering with regression tests
    - **Standards:** ISO 8583:1987, ISO 9564-1 PIN block format 0, ISO/IEC 9797-1 MAC algorithm 3 (ANSI X9.19), PCI DSS 4.0.1 requirements 3 and 10, PCI PIN Security, MITRE ATT&CK T1005, T1552, T1565.002, T1657
    - **Evidence:** [switch](switch/), [Q2 deployment](switch/deploy/), [HSM, network and terminal simulators](simulators/cardsim/), [compose file](compose.yaml), [end-to-end tests](tests/test_switch.py), [seeded-condition tests](tests/test_seeded_conditions.py)

This is Merchant Payments' card switch, the crown jewel CJ-01 in the [company profile](../../../company/company-profile.md): the system inside the cardholder data environment that takes every card payment from Orvessa's POS terminals, checks it, protects the PIN, routes it to the card network and answers the terminal, usually in well under a second. Around it are the parties a switch depends on: a fleet of terminals, a hardware security module and the card networks with their issuing banks. The catalogued weaknesses are built in on purpose and held in place by tests.

## Components

| Component | Built with | Plays the part of | Responsibility |
|---|---|---|---|
| [switch](switch/) | Java 25, jPOS 3.0.2 | APP01 in the CDE | Terminal server, MAC and PIN handling through the HSM, BIN routing, network link, stand-in, reversals, transaction log |
| [hsm](simulators/cardsim/hsm.py) | Python asyncio | A payShield-style HSM | Holds the local master key (LMK); translates PIN blocks, verifies PINs by the IBM 3624 offset method, generates and verifies MACs; never returns a clear key or PIN |
| [network](simulators/cardsim/network.py) | Python asyncio | Visa and Mastercard with three issuing banks | Authorises against card accounts: card status, expiry, PIN, PIN-try counter, contactless limit and balance; handles reversals |
| [terminals](simulators/cardsim/terminal.py) | Python | The POS fleet | Chip-and-PIN and contactless purchases, reversals and echo tests, signed with each terminal's MAC key; also a traffic generator |
| [loader](simulators/cardsim/loader.py) | Python | Key ceremony and onboarding | Generates merchants, terminals, cards and every key, wraps keys under the LMK, loads both databases |
| PostgreSQL 18 | | DB01 | `switch` database (merchants, terminals, BIN table, zone keys, transaction log) and `network` database (issuers, cards, authorisations) |

Each component runs in its own container, as a non-root user, and holds only the keys its real counterpart would hold: the switch has key cryptograms but never the LMK, the HSM has the LMK but no data, and the terminals hold their own clear keys as a terminal's secure chip does.

## How a payment flows

```mermaid
sequenceDiagram
    participant T as POS terminal
    participant S as Switch (jPOS)
    participant H as HSM
    participant N as Card network / issuer
    T->>S: 0200 purchase (PAN, track 2, PIN block under TPK, MAC under TAK)
    S->>S: terminal registered, active and bound to this merchant
    S->>H: M8 verify MAC with the terminal's TAK
    S->>S: route by 8-digit BIN
    S->>H: CA translate PIN block from TPK to the zone key (ZPK)
    S->>N: 0200 with PIN block under ZPK, acquirer ID, merchant category and location
    N->>H: EA verify PIN (IBM 3624 offset)
    N-->>S: 0210 approved with authorisation code, or declined
    S->>S: write transaction log (truncated PAN and HMAC token only)
    S-->>T: 0210 with response code, RRN and authorisation code
```

If the network does not answer, the switch approves or declines in stand-in under its configured limit. Reversals (`0400`) find the original by terminal, trace number and transmission time, are forwarded to the network, which returns the funds, and mark the original as reversed. Echo tests (`0800`) keep terminals and links alive.

Messages use ISO 8583:1987 in ASCII with a two-byte length header, the format of jPOS's standard `iso87ascii` packager, so traffic is readable in a packet capture. The fields used are 2 (PAN), 3, 4, 7, 11, 12, 13, 14 (expiry), 18 (merchant category), 22 (entry mode), 25, 32 (acquirer), 35 (track 2 equivalent data), 37 (RRN), 38, 39, 41 (terminal), 42 (merchant), 43, 49 (currency, 458 for ringgit), 52 (PIN block), 64 or 128 (MAC), 70 and 90 (original data elements).

## Keys

| Key | Held by | Purpose |
|---|---|---|
| LMK | HSM only | Encrypts every other key at rest; each key type uses its own variant, so a key loaded as the wrong type fails its parity check |
| TPK | Terminal (clear), switch (under LMK) | Encrypts the PIN block at the terminal |
| TAK | Terminal (clear), switch (under LMK) | Signs each terminal message (ANSI X9.19 retail MAC) |
| ZPK | Switch and network (under LMK) | Protects PIN blocks between the switch and the network |
| PVK | Network (under LMK), one per issuer | Derives and verifies PINs by the IBM 3624 offset method with six-digit PINs, as Malaysian banks use |

Keys are double-length TDES, the norm across today's terminal estates; moving to AES and unique-key-per-transaction schemes is part of the cryptographic inventory and migration plan in program 10. One HSM simulator serves both the switch and the network here; in production each party has its own HSM and the zone key is exchanged under a zone master key.

## Running it

```
cd lab/applications/payment-switch
python scripts/new-env.py --scale small
docker compose up -d --build --wait
docker compose run --rm loader
docker compose run --rm terminals
```

`new-env.py` writes a `.env` of fresh random secrets, including the LMK, for this build; it is git-ignored and never committed. The loader generates the population and keys and writes the terminals' clear keys and the test cardholders' PINs to the `card-secrets` volume (`terminals.csv`, `inactive-terminals.csv`, `cards.csv`), so scenarios can act as any terminal or cardholder. `terminals` sends 500 mixed transactions across the fleet and prints the response codes. The terminal port is published on `127.0.0.1:8583`. To stop and wipe everything: `docker compose down -v`.

## Loaded data

| Item | `small` | `standard` |
|---|---|---|
| Merchants (categories and names from the [customer model](../../customers/model.yaml)) | 120 | 1,200 |
| Terminals, one to four per merchant, current PAX, Ingenico and Verifone models | about 215 | about 2,100 |
| Cards across four 8-digit BIN ranges at three issuing banks, inside the Visa and Mastercard test ranges | 1,500 | 20,000 |

About 2% of merchants are suspended and 3% of terminals inactive; 3% of cards are expired and 3% blocked, lost or stolen. Cardholder names come from the shared [name pools](../../population/names.yaml). Every card number is synthetic and passes the Luhn check.

## Seeded conditions

These weaknesses are built in on purpose and mapped to the [scenario catalogue](../../scenario-catalogue.md). Each has a test that fails if the weakness disappears by accident.

| ID | Where | Weakness | Held in place by |
|---|---|---|---|
| SC-90 | [logger](switch/deploy/00_logger.xml) | The console log the platform team watches is JSON with card numbers masked and PIN and track data wiped, and transaction debug output passes through jPOS's `ProtectDebugInfo`, so logging was signed off as compliant; the daily files under `log/`, kept for the operations team to search, still use the default listener inherited from the 2.x deployment and record every message in full: PAN, track 2 equivalent data and PIN blocks | [end-to-end](tests/test_seeded_conditions.py) |
| SC-91 | [loader](simulators/cardsim/loader.py), terminal key table | The whole terminal fleet was injected with one TPK; extracting it from any single terminal decrypts the PIN block of every card used at any terminal | [end-to-end](tests/test_seeded_conditions.py) |
| SC-92 | [transaction manager](switch/deploy/30_txnmgr.xml) | `require-mac` was set to `false` so older terminals could keep trading during a terminal migration and was never turned back on: a message without a MAC is accepted, so anyone who can reach the terminal port can transact as any terminal ID | [end-to-end](tests/test_seeded_conditions.py) |
| SC-93 | [transaction manager](switch/deploy/30_txnmgr.xml) | `stand-in-limit` is `0`, which the code treats as no limit: while the network is unreachable every purchase is approved, whatever the amount, the cash-out pattern of FASTCash attacks on payment switches | [end-to-end](tests/test_seeded_conditions.py), run in CI with the network stopped |

SC-90 and SC-91 chain: the test for SC-91 takes a PIN block from the switch's own log file and decrypts it with a different terminal's key, recovering the cardholder's PIN. Track 2 data from the same log line completes a counterfeit card. The surrounding Zone A conditions on the CDE network, jump host, firewall and file shares (SC-14, SC-39, SC-42, and SC-40 if the [sealed draw](../../seeding/README.md) selects it) are seeded by the data-centre build, not by this application.

## What is correct on purpose

Outside the seeded conditions the switch follows current practice: the transaction log stores only the first six and last four digits of the PAN and a keyed HMAC token, never the full number, track data or PIN block; PINs are only ever in clear inside the HSM; keys are held under the LMK with a variant per key type, so a MAC key cannot be used as a PIN key; terminals must be registered, active and bound to the merchant ID they present; a wrong MAC, a PIN block under the wrong key or an unknown BIN is declined; the network enforces card status, expiry, a three-try PIN limit and the RM250 no-PIN contactless limit; every service runs as a non-root user; and secrets are generated per build and never committed.

## Tests

| Layer | What runs |
|---|---|
| Cryptography and HSM | Published reference values for DES (FIPS 81), the ISO 9797-1 algorithm 3 MAC and the ISO 9564 format 0 PIN block, key-type separation, IBM 3624 offsets, and every HSM command including error codes |
| Card network | Approvals, debits, reversals and each decline code against PostgreSQL 18 |
| Switch | Java unit tests, including proof that the switch and the terminals build byte-identical MAC input for purchases and reversals |
| End to end | The whole stack is built with Compose, loaded and driven through the terminal port: echo, approval, wrong PIN, insufficient funds, lost, blocked and expired cards, the contactless limit, unknown, inactive and mismatched terminals, a tampered MAC, a PIN block under the wrong key, an unroutable card, a reversal that restores the cardholder's balance, mixed traffic, and the four seeded conditions, with the network taken offline for SC-93 |
