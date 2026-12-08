# Production Readiness Lite (free)

**Install in Claude Code:** `git clone https://github.com/tidybytetools/production-readiness-lite && claude mcp add production-readiness-lite -- python3 "$PWD/production-readiness-lite/mcp/server.py"`  
**Use it when you ask:** "Is this repo ready to ship?"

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


## Use it as an MCP server

Your AI app can call this tool for you. It runs on your computer, reads files only, and sends nothing anywhere.

**One-click (Claude Desktop and other apps that open .mcpb files):** download `production-readiness-lite-1.1.0.mcpb` from the [latest release](https://github.com/tidybytetools/production-readiness-lite/releases/latest) and open it. You need Python 3.8 or newer.

**By hand:** clone this repo and add this to your MCP settings (change the path):

```json
{"mcpServers": {"production-readiness-lite": {"command": "python3", "args": ["/path/to/production-readiness-lite/mcp/server.py"]}}}
```

Tools it gives your AI app:

- `scan_production_readiness`: Scan a project folder with 15 checks. Read-only.
- `list_readiness_checks`: List the 15 checks with id, severity and area.

It is also listed in the official MCP Registry as `com.tidybytetools/production-readiness-lite`.

<!-- mcp-name: com.tidybytetools/production-readiness-lite -->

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
