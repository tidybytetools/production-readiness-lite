# Go / no-go: [service or release name]

- Release: [version or date]
- Decision date and time: [YYYY-MM-DD HH:MM, time zone]
- Decision maker: [name]
- Rollback owner: [name]
- People in the room: [names]

## 1. Scan result

Paste the verdict line from `readiness_scan.py` and the date you ran it.

- Verdict: [GO / GO WITH RISKS / NO-GO]
- Scan run on commit: [short hash]
- Blockers still open: [none / list]

## 2. Important items not fixed

Each one needs an owner, a date, and a line in `risk-acceptance.md`.

| Check ID | What is wrong | Why we ship anyway | Owner | Fix by |
|---|---|---|---|---|
| [R03] | [one outgoing call has no timeout] | [calls an internal API that answers in 20 ms] | [name] | [date] |

## 3. Manual questions

Answer each: yes, no or unsure. Any "unsure" on M09, M12 or M15 is a no until someone checks.

| ID | Question | Answer | Who checked | Notes |
|---|---|---|---|---|
| M09 | Rollback practiced in the last month | [yes/no/unsure] | [name] | [minutes it took] |
| M12 | Backup restore tested this quarter | [yes/no/unsure] | [name] | [date] |
| M15 | Alerts reach a named on-call person | [yes/no/unsure] | [name] | [tool, rota] |

(Copy the rest of the 22 questions from the Markdown report: `readiness_scan.py . --markdown report.md`.)

## 4. What could go wrong, and the plan

| Risk | How we would notice | What we do | Who |
|---|---|---|---|
| [Migration locks the orders table] | [error rate alert, slow queries] | [roll back app, run down-migration step 3] | [name] |

## 5. Decision

- [ ] GO. Ship at [time].
- [ ] GO, with these conditions: [list]
- [ ] NO-GO. Reason: [one sentence]. Next review: [date].

Signed off by: [name], [name]

## 6. After the release

- Watch window: [60 minutes] with these graphs open: [links]
- All clear declared by: [name] at [time]
- If anything went wrong, fill in `postmortem.md` within [3] working days.
