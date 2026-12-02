# Production Readiness Lite (free)

[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](https://github.com/tidybytetools/production-readiness-lite/blob/main/LICENSE)
[![Tests](https://github.com/tidybytetools/production-readiness-lite/actions/workflows/test.yml/badge.svg)](https://github.com/tidybytetools/production-readiness-lite/actions/workflows/test.yml)

A small scanner that checks a repository for **15 of the problems that cause release-day outages**, plus the go/no-go sheet and a plain checklist.

It prints GO, GO WITH RISKS or NO-GO, the file and line behind every failure, and how to fix it. It reads files only, never runs your code, never uses the network and never prints a secret value. Standard library Python 3.9 or newer.

The 15 checks: no committed .env, no keys or passwords in files, .gitignore, README with run steps, lock file, tests exist, CI exists, health endpoint, SIGTERM handling, outgoing timeouts, container not root, pinned base image, no auto schema changes, TLS checks not off, no default passwords. It also lists 4 questions for a person (secrets owner, rollback drill, restore test, on-call).

## Use

```bash
python3 readiness_lite.py /path/to/your/repo
python3 readiness_lite.py . --json
python3 readiness_lite.py . --strict      # exit 2 on GO WITH RISKS, for CI
python3 readiness_lite.py --list-checks
```

Exit code: 0 = GO, 1 = GO WITH RISKS, 2 = NO-GO.

## What is here

- `readiness_lite.py`: the scanner (Node, Python, Java and Go repos)
- `checklist-lite.md`: each check with why it matters and the fix
- `go-no-go.md`: the sheet to fill in before a release
- `tests/test_lite.py`: tests on good and bad sample repos

## Tests

```bash
python3 tests/test_lite.py
```

Last tested: Nov 25, 2026 (America/Chicago). All checks passed.

## Limits

The scan finds patterns, so open each finding before you act. It cannot see backups, alerts or load. It is not a security audit.

## Want the rest?

The paid **Production Readiness Kit** has all 45 scanned checks and 22 manual questions, a skill and 4 slash commands, 6 templates (rollback plan, runbook, postmortem and more), 3 starter services that pass the scan, and stack pages for Node, Python, Java and Go: https://tidybyte.gumroad.com/l/production-readiness-kit

## License

MIT. Made by Tidy Byte Tools: https://tidybytetools.com
