# Activity Simulation

!!! abstract "What this demonstrates"
    - **Skills:** user behaviour modelling, Windows security auditing, PowerShell, TypeScript and Playwright automation, telemetry validation, Python testing
    - **Standards:** CIS Controls v8.1 safeguards 8.2, 8.5 and 8.12 (audit log collection, detail and service provider logs); Windows events 4624, 5140 and 5145; MITRE ATT&CK data sources Logon Session, File and Network Share
    - **Evidence:** [schedule](schedule.py), [model](model.yaml), [Windows agent](agents/windows/Start-PlannedSession.ps1), [browser agent](agents/browser/run.ts), [reconciliation](reconcile.py), [reference day](SUMMARY.md)

Detection work needs ordinary activity to hide in. A log that contains only attacks proves nothing, and neither does a file of invented log lines. Here the [synthetic workforce](../population/README.md) gets a working day, agents carry that day out on real systems, and the logs are written by Windows and by the applications themselves.

## How it works

```mermaid
graph LR
    HR[Workforce dataset] --> S[schedule.py<br/>one day, every person]
    M[model.yaml] --> S
    S --> W[Windows agent<br/>logons and file shares]
    S --> B[Browser agent<br/>loan system and back office]
    W --> SEC[Windows Security log]
    B --> APP[Application logs<br/>and audit trail]
    SEC --> R[reconcile.py]
    APP --> R
    S --> R
```

The schedule is deterministic: the same date always gives the same day, so everything the agents did can be told apart from everything else in a log. That is the baseline the detection programs measure against. Anything an account does outside its schedule was caused by something else.

## The working day

| Aspect | How it is modelled |
|---|---|
| Who works | People employed on that date. Leavers and contractors past their end date do nothing, so any sign of them is worth investigating |
| Hours | Offices, Sendera branches and service centres keep their own hours; customer support, fraud operations and IT infrastructure work three shifts, seven days a week |
| Time off | Five days a week at most, 6% absence, and fixed-date public holidays for Malaysia, Singapore and the Netherlands. Holidays that move each year are not modelled |
| Time zones | Kuala Lumpur, Singapore and Amsterdam, with daylight saving |
| Files | Documents of the person's own department, through the shares their directory groups allow |
| Old access | People who changed department occasionally open a file on their former department's share, which they can still reach. It is ordinary behaviour that looks like misuse |
| Applications | Support, fraud and compliance staff search and open customers in the back office; Sendera staff work in the loan system according to their role |

The [reference day](SUMMARY.md) shows the result: how many people are signed in each hour, the week around it, and what they do.

## Agents

| Agent | Runs as | What it does |
|---|---|---|
| [Invoke-ActivityPlan.ps1](agents/windows/Invoke-ActivityPlan.ps1) and [Start-PlannedSession.ps1](agents/windows/Start-PlannedSession.ps1) | Each scheduled person, with their own logon | Reads and writes documents on the file server over SMB. The second script can also follow the schedule in real time for the signed-in user |
| [Browser agent](agents/browser/run.ts) | Each scheduled person, with their own password and, in the back office, an authenticator code | Works through the [loan system](../applications/loan-system/README.md) and the [OrvessaPay back office](../applications/orvessapay/README.md) in Chromium, then signs out |

The agents refuse to run outside the lab. The Windows agent needs a marker file naming the computer, and the browser agent accepts only the two lab host names.

## Is it real?

[The workflow](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/activity.yml) answers that on every change. It takes a sample of the reference day, runs it in compressed time, and compares what the systems recorded with what was scheduled.

| System | Evidence used | The run fails if |
|---|---|---|
| Windows file server | Security log: 4624 logons, 5140 share access, 5145 access to each file over the share | A scheduled logon, share access, read or write is missing, or anyone touched a share or file that was not scheduled for them |
| Loan system | Its sign-in log and SQL Server audit trail | Any count per person and event differs, or an unscheduled person appears |
| Back office | Its structured log | The same |

Each run keeps the plan, the raw events and the comparison as downloadable artifacts, and shows the comparison on the run's summary page.

## Not simulated yet

| Activity | Waiting for |
|---|---|
| Kerberos logons, Group Policy and domain controller events | The domains in Zones A and B. Until then the Windows agent is tested with local accounts on a disposable GitHub runner, on the same machine as the file server, so there are no separate network logons (4624 type 3) |
| Email, Teams and SharePoint | Microsoft 365 |
| Web browsing and administration of servers | The zone networks and servers |

## Run it

```bash
pip install pytest -r tools/requirements.txt
python lab/population/generate.py
python lab/activity/schedule.py plan --date 2026-12-16
python lab/activity/schedule.py plan --date 2026-12-16 --channel loan-system --people 18 --limit 5
python -m pytest lab/activity
```

On Windows the schedule also needs `pip install tzdata`. The first `plan` command writes the whole company's day; the second writes a sample for one agent, covering every role. After changing the model or the workforce, run `python lab/activity/schedule.py summary`.

## Tests

| Test | What it proves |
|---|---|
| Determinism | The same date gives an identical schedule, and one person's day does not depend on anyone else |
| Employment | Nobody works before they are hired, after they leave or after their contract ends |
| Hours | Every event falls between logon and logoff in order, nobody works more than five days a week, and weekends and holidays leave only the teams that work them |
| Access | Every file is reached through a share the person's groups allow; former-department access is rare and read-only |
| Roles | Roles match the mapping in both applications' loaders |
| Sample | A sample covers every application role |
| Reconciliation | Removing any single log record fails the comparison, and so do an unscheduled person, file, write or sign-in |
