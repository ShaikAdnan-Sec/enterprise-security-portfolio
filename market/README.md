# Market Coverage

Which security skills appear most often in published role requirements, and where do the programs cover them? Each scan compares a sample of postings with the program catalog and tracks demand for certifications.

## Method

1. The sample spans Malaysia, Singapore and other markets. It includes junior, mid-level and senior positions across the [security roles](../docs/coverage/job-roles.md).
2. Each posting's requirements are saved as one text file in `postings/`, with its source URL, title, location and date on the first lines. Posting text belongs to the employer, so these files stay local and are excluded from git; only the generated report and its source list are published. Job boards are not scraped.
3. `tools/market_coverage.py` matches every posting against the skills taxonomy in `catalog/skills.yaml`, which maps each skill to the programs that evidence it.
4. The report lists the postings used (title, location, date, source link), how often each skill is requested, which program covers it, and frequent terms that match no skill yet.
5. Every uncovered skill or frequent unmatched term is resolved: added to a program, added to the taxonomy, or recorded in [scope and limitations](../docs/scope-and-limitations.md).

The scan is repeated at every release so the portfolio keeps up with the market.

## Target

At least 100 postings per scan, and every skill requested by 10% or more of postings covered by a program.

## Report

The scan of 2026-12-15 used 120 postings: 47 in Malaysia, 37 in Singapore and 36 elsewhere (Australia, the United Kingdom, Hong Kong, the United States, Europe and the Middle East), covering all 30 security roles from analyst to CISO. The scan identified 68 skills, each mapped to at least one program. The five most common were GRC (52% of postings), incident response (40%), scripting and programming (39%), SIEM (30%) and AWS security (25%). 42% of postings name a certification, most often CISSP, OSCP and CISM.

Limits of this scan:

| Limit | Effect |
|---|---|
| 71 pages showed no posting date and are dated by the day they were read | The scan reflects postings open in December 2026 rather than a dated sample across the year |
| Insider risk, malware analysis, threat hunting, network security, product security and business continuity have three or four postings each | Skill shares for those roles rest on few postings; the next scan adds more |
| Most posting text was saved as a close paraphrase, with tool, framework, regulation and certification names kept as written | Matching works on those names, so skill counts are unaffected; wording-level analysis is not possible |
| Frequent terms that match no skill were all general words (for example "hands-on", "computer science", "triage") | They were added to the tool's stopword list; none was a missing skill |

[Coverage report](coverage-report.md). Posting files follow the [posting format](postings/FORMAT.md).
