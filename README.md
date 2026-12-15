# 🔐 Data Privacy Management Platform

A **personal-data privacy management** platform for a small business:
what personal data you hold and why (records of processing), data
subject requests (DSARs) with deadlines, retention reviews, a privacy
risk score per record, remediation tasks, and audit-ready reports —
without an expensive privacy suite.

> ⚠️ **Legal warning — your own data only, and NOT legal advice.**
> Use this tool to organise personal-data processing you own or are
> authorised to manage. It only records data **you enter yourself** —
> it never collects, scans, connects to, or changes any external
> system. It does **not** certify compliance with the GDPR or any
> other privacy law, and the 30-day DSAR deadline and risk scores are
> practical defaults, not legal rules for your jurisdiction — check
> your real obligations with a qualified professional. All demo data
> is **invented (DEMO)** for the fictional Atlas IT Services, Agadir —
> no real people, no real personal data.

## What it does

- **Records of processing / data inventory** — name, system, purpose,
  data categories, subject types, lawful basis (consent / contract /
  legal obligation / legitimate interests / vital interests / public
  task / unknown), retention days, owner, location, storage type
  (internal / cloud / third party / paper), recipients, sensitivity,
  volume estimate, encryption, access control, oldest-data date and
  last-reviewed date; search and filters, archive/reactivate,
  mark-reviewed.
- **Retention review** — each record's retention expiry is computed
  from its oldest data: **past retention** (delete or justify),
  **expiry within 30 days**, ok, or uncheckable (no oldest-data date).
- **Data subject requests (DSAR)** — access / deletion / correction /
  portability / objection / restriction, received date, automatic
  **due date = received + 30 days**, status workflow
  (received → awaiting verification → in progress → completed /
  rejected, illegal jumps refused), overdue and due-in-7-days flags.
- **Privacy risk score per record (0–100)** — sensitivity base + no
  lawful basis + sensitive categories (health, biometric, financial…)
  + encryption/access/storage gaps + no owner + large volume + long
  or expired retention + stale review, with a plain-English breakdown
  of why. Archived records score 0. The **organisation score** is the
  average record score plus capped penalties for overdue DSARs/tasks.
- **Remediation tasks** — optionally linked to a record and/or a
  DSAR: owner, priority, due date, overdue/due-soon tracking,
  one-click mark-done.
- **Dashboard** — organisation score, high-risk records, past-retention
  count, missing lawful basis/owner, encryption gaps, overdue DSARs
  and tasks, risk-level bars, top risks, recent activity (audit log).
- **Reports & history** — Markdown privacy report plus records, DSARs
  and tasks CSV downloads (Excel-friendly), and a full audit log of
  every change.
- **DEMO data** — 12 invented records, 7 DSARs and 8 tasks for a
  fictional Moroccan SME, with deliberate problems to find: an old
  marketing spreadsheet with no lawful basis or owner (score 100),
  unencrypted CCTV past its 30-day retention, HR files with health
  data not reviewed in over a year, 4 records past retention, 2
  overdue DSARs and 3 overdue tasks. Demo organisation score:
  **73/100 (high)**, average record score 57.5, 5 high-risk records.

## Run the web UI (port 3131)

```bash
pip install -r requirements.txt
python app.py
# open http://127.0.0.1:3131  →  click "Load DEMO data"
```

Pages: Dashboard · Records · Record detail (score breakdown, retention
state, tasks, add forms) · DSARs · Tasks · Reports & history.

## CLI

```bash
python cli.py seed-demo                 # load DEMO data
python cli.py dashboard                 # summary numbers (alias: summary)
python cli.py list-records              # records by risk score
python cli.py list-dsars                # DSARs with days left / OVERDUE
python cli.py overdue                   # overdue DSARs and tasks
python cli.py report --out report.md    # Markdown report
python cli.py report --format csv --kind dsars --out dsars.csv
python cli.py add-record "Customer CRM" --basis contract --retention 1095 --owner Sales
python cli.py add-dsar DSAR-001 --type deletion --received 2026-12-01 --owner HR
python cli.py dsar-status 1 in_progress
python cli.py add-task "Delete old enquiries" 2026-12-20 --record "Customer CRM"
python cli.py done-task 1
```

Use `--db other.db` for a different SQLite file and `--today
YYYY-MM-DD` to pin "today" (used by the tests for determinism).

## Risk scoring

| Factor | Points |
|---|---|
| Sensitivity | low 5 · medium 15 · high 30 · critical 45 |
| No lawful basis recorded | +15 |
| Sensitive categories (health, biometric, financial, …) | +10 |
| Encryption | enabled 0 · partial 6 · unknown 8 · disabled 12 |
| Access control | strong 0 · basic 6 · unknown 8 · none 12 |
| Storage | internal 0 · cloud 4 · paper 6 · third party / unknown 8 |
| No owner | +8 |
| Volume | 1,000+ people +4 · 10,000+ people +8 |
| Retention period | >2 years +5 · >5 years +10 |
| Retention state | past retention +20 · expiry ≤30 days +8 · uncheckable +5 |
| Last review | >6 months +5 · >1 year +10 · never +8 |

Levels: ≥80 critical · ≥60 high · ≥35 medium · otherwise low.
Score is capped at 100; archived records score 0. Organisation score =
average active-record score + 5 per overdue DSAR (max 15) + 2 per
overdue task (max 10), capped at 100.

## Tests

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q        # 83 tests
```

## Layout

- `app.py` — Flask web UI (port 3131)
- `cli.py` — command-line interface
- `db.py` — SQLite schema (records, dsars, tasks, audit_log)
- `records.py` / `dsar.py` / `tasks.py` — domain logic + validation
- `risk.py` — retention state, per-record and organisation risk scoring
- `reports.py` — dashboard stats, Markdown/CSV reports
- `demo_data.py` — invented DEMO dataset
- `templates/`, `static/` — web UI (incl. KADIM Mohamed signature)
- `tests/` — pytest suite (records, risk/retention, DSAR workflow,
  tasks, reports/demo, web, CLI)

## License

MIT — Copyright (c) 2026 Mohamed Kadim.

BY: KADIM Mohamed
