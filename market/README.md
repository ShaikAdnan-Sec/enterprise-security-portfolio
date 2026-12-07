# Market Coverage

The portfolio's claim is that it covers what employers hire for. This folder tests that claim against real job postings instead of opinion.

## Method

1. Job postings for security roles are collected from Malaysia, Singapore and global markets, across all the job titles in the [job role coverage](../docs/coverage/job-roles.md) and across junior, mid and senior levels.
2. Each posting's requirements are saved as one text file in `postings/`, with its source URL, title, location and date on the first lines. Posting text belongs to the employer, so these files stay local and are excluded from git; only the generated report and its source list are published. Job boards are not scraped.
3. `tools/market_coverage.py` matches every posting against the skills taxonomy in `catalog/skills.yaml`, which maps each skill to the programs that evidence it.
4. The report lists the postings used (title, location, date, source link), how often each skill is requested, which program covers it, and frequent terms that match no skill yet.
5. Every uncovered skill or frequent unmatched term is resolved: added to a program, added to the taxonomy, or recorded in [scope and limitations](../docs/scope-and-limitations.md).

The scan is repeated at every release so the portfolio keeps up with the market.

## Target

At least 100 postings per scan, and every skill requested by 10% or more of postings covered by a program.

## Report

The first scan is a pilot of 19 postings from Malaysia and Singapore across SOC, SIEM engineering, penetration testing, cloud security, GRC, IAM and PAM, security architecture, threat intelligence, DFIR and vulnerability management. The full scan of at least 100 postings completes Phase 0.

[Coverage report](coverage-report.md). Posting files follow the [posting format](postings/FORMAT.md).
