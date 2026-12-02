# The checklist

Each scanned check has an ID, a severity and one line on why it matters. Manual questions say what a good answer looks like.

Severity: **blocker** = do not ship. **important** = fix, or accept it in writing. **nice** = fix when you can.

## Source and secrets

| ID | Check | Severity | Why it matters | Fix |
|---|---|---|---|---|
| S01 | .gitignore exists | important | Without it, build output, virtual environments and secrets end up in git. | Add a .gitignore for your stack (node_modules, .venv, build output, .env). |
| S02 | No real .env file is committed | blocker | A committed .env leaks every secret to everyone with repo access, and to history forever. | Remove it from git (`git rm --cached .env`), add .env to .gitignore, and rotate every secret that was in it. |
| S03 | No keys, tokens or hard-coded passwords in files | blocker | Keys in files get copied into forks, logs, backups and chat. Bots scan public repos for them within minutes. | Move the value to an environment variable or a secret manager, delete it from the file and from git history, and rotate it. |
| S05 | README exists and explains how to run it | important | At 3 a.m. someone who did not write the code must be able to start it. | Add a README with: what it is, how to install, how to run, how to test, how to deploy. |

Ask a person:

| ID | Question | A good answer |
|---|---|---|
| M02 | Are all production secrets in a secret manager, with an owner and a rotation date? | A named person owns each secret, and a rotation date is written down. |

## Build and dependencies

| ID | Check | Severity | Why it matters | Fix |
|---|---|---|---|---|
| B01 | A lock file is committed | important | Without a lock file two builds a week apart can pull different versions. A fix that worked yesterday breaks today. | Commit your lock file (npm/yarn/pnpm, poetry/uv/Pipfile.lock or pinned requirements.txt, go.sum). Builds must give the same result tomorrow. |

## Tests and CI

| ID | Check | Severity | Why it matters | Fix |
|---|---|---|---|---|
| T01 | Tests exist | important | No tests means every deploy is a guess. | Add tests for the core paths first: login, payment, the main write path. |
| T03 | CI config exists | important | CI is the only place a check cannot be skipped because someone was in a hurry. | Add a CI pipeline that runs on every pull request (GitHub Actions, GitLab CI, CircleCI, Jenkins). |

## Runtime and health

| ID | Check | Severity | Why it matters | Fix |
|---|---|---|---|---|
| R01 | A health endpoint exists | important | Load balancers and orchestrators need a way to ask 'is this copy alive and ready?' Without it, traffic goes to broken copies. | Add GET /health (alive) and GET /ready (can reach its dependencies). Orchestrators and load balancers use them to avoid sending traffic to a broken copy. |
| R02 | SIGTERM is handled (graceful shutdown) | important | Every deploy sends SIGTERM. Without a handler, requests in flight are cut off and users see errors on each release. | On SIGTERM stop accepting new requests, finish the ones in flight, close the database, then exit. Otherwise every deploy drops requests. |
| R03 | Outgoing HTTP calls have timeouts | important | Default HTTP clients wait forever. One slow dependency then fills every thread or connection and takes the whole service down. | Set a timeout on every outgoing HTTP call (requests: timeout=10, fetch: AbortSignal.timeout(10000), Go: http.Client{Timeout: ...}). A hung dependency must not hang your service. |

## Containers and deploy

| ID | Check | Severity | Why it matters | Fix |
|---|---|---|---|---|
| C02 | Container does not run as root | important | A process running as root turns a small bug into full control of the container. | Add a USER instruction with a non-root user before CMD (for example USER node, or create a user with adduser). |
| C03 | Base image tags are pinned | important | ':latest' means your image changes without a commit. You cannot roll back to 'what we had'. | Pin a version in FROM (node:22.11-alpine, python:3.12-slim) instead of :latest or no tag. Better, pin a digest. |

Ask a person:

| ID | Question | A good answer |
|---|---|---|
| M09 | Did you practice a rollback in the last month, and do you know how long it takes? | The last rollback drill took minutes, and the steps are in the rollback plan. |

## Data and migrations

| ID | Check | Severity | Why it matters | Fix |
|---|---|---|---|---|
| D02 | The app does not auto-change the production schema | important | Auto-updating the schema at app start can drop data or lock tables in production with nobody watching. | Do not use ddl-auto=update/create, synchronize: true or sync({force: true}) in production. Run migrations as a separate, reviewed step. |

Ask a person:

| ID | Question | A good answer |
|---|---|---|
| M12 | Are there backups, and did someone restore one successfully this quarter? | A restore into a scratch environment was done and timed. 'We have backups' is not enough. |

## Observability

Ask a person:

| ID | Question | A good answer |
|---|---|---|
| M15 | Do alerts for errors, latency and saturation reach a named person who is on call? | Alerts page a human, who can act, and each alert names a runbook step. |

## Security

| ID | Check | Severity | Why it matters | Fix |
|---|---|---|---|---|
| X01 | TLS certificate checks are not turned off | blocker | Turning off certificate checks removes the protection HTTPS gives. Anyone on the path can read or change the traffic. | Remove verify=False, rejectUnauthorized: false, InsecureSkipVerify: true and NODE_TLS_REJECT_UNAUTHORIZED=0. Fix the certificate instead. |
| X05 | No default or placeholder credentials | important | Default passwords are the first thing attackers try. | Remove admin/admin, changeme and similar. Require a real value from the environment and refuse to start without it. |
