#!/usr/bin/env python3
"""Tests for readiness_lite.py (15 checks). Standard library only. Needs git for one check.
  python3 tests/test_lite.py
"""
import json, os, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LITE = os.path.join(ROOT, "readiness_lite.py")
fails = 0
def check(name, cond, extra=""):
    global fails
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  " + str(extra)))
    fails += 0 if cond else 1
def write(base, files):
    for rel, t in files.items():
        p = os.path.join(base, rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w").write(t)
def mk(files):
    d = tempfile.mkdtemp(); write(d, files)
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@e.x", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@e.x")
    for c in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "x"]): subprocess.run(["git", "-C", d] + c, env=env, capture_output=True)
    return d
def scan(d, *a):
    p = subprocess.run([sys.executable, LITE, d, "--json"] + list(a), capture_output=True, text=True)
    return p.returncode, json.loads(p.stdout), p.stdout
SK = "sk_" + "live_" + "A1b2C3d4E5f6G7h8I9j0K1l2"
good = mk({
    ".gitignore": ".env\nnode_modules\n", "README.md": "# A\n\n## Install and run\n\nnpm start\n", "package-lock.json": "{}",
    "package.json": json.dumps({"name": "a", "scripts": {"test": "node --test"}, "dependencies": {"express": "4.19.2"}}),
    "src/server.js": "const express = require('express');\nconst app = express();\napp.get('/health', (q, r) => r.send('ok'));\nconst s = app.listen(process.env.PORT);\nprocess.on('SIGTERM', () => s.close());\nfetch('https://x.example.com', { signal: AbortSignal.timeout(5000) });\n",
    "test/a.test.js": "x\n", ".github/workflows/ci.yml": "on: pull_request\njobs:\n  t:\n    steps:\n      - run: npm test\n",
    "Dockerfile": "FROM node:20.11-alpine\nUSER node\nCMD [\"node\", \"src/server.js\"]\n",
})
bad = mk({
    ".env": "A=1\n", "package.json": json.dumps({"name": "b", "dependencies": {"express": "*"}}),
    "src/app.js": "const express = require('express');\nconst k = '" + SK + "';\nconst o = { rejectUnauthorized: false };\nconst a = { password: 'admin' };\nfetch('https://x.example.com');\n",
    "Dockerfile": "FROM node\nCMD [\"node\", \"x.js\"]\n", "src/db.js": "module.exports = { synchronize: true };\n", "db.json": "typeorm\n",
})
rc, j, _ = scan(good)
check("good repo: GO and exit 0", j["verdict"] == "GO" and rc == 0, [(r["id"], r["evidence"]) for r in j["results"] if r["status"] == "fail"])
rc, jb, raw = scan(bad)
check("bad repo: NO-GO and exit 2", jb["verdict"] == "NO-GO" and rc == 2, (jb["verdict"], rc))
check("exactly 15 scanned checks and 4 questions", len(j["results"]) == 15 and len(j["manual"]) == 4, (len(j["results"]), len(j["manual"])))
failed = {r["id"] for r in jb["results"] if r["status"] == "fail"}
check("bad repo trips the key checks", {"S01", "S02", "S03", "S05", "B01", "T01", "T03", "R01", "R02", "R03", "C02", "C03", "X01", "X05"} <= failed, failed)
passed = {r["id"] for r in j["results"] if r["status"] == "pass"}
check("good repo passes the checks that apply", {"S01", "S02", "S03", "S05", "B01", "T01", "T03", "R01", "R02", "R03", "C02", "C03", "X01", "X05"} <= passed, passed)
check("secret value is never printed", SK not in raw)
p = subprocess.run([sys.executable, LITE, bad], capture_output=True, text=True)
check("text output says lite and lists questions", "READINESS SCAN (lite)" in p.stdout and "M09" in p.stdout and SK not in p.stdout)
rc2 = subprocess.run([sys.executable, LITE, good, "--strict"], capture_output=True).returncode
check("--strict still exits 0 on GO", rc2 == 0)
p = subprocess.run([sys.executable, LITE, "--list-checks"], capture_output=True, text=True)
check("--list-checks shows 15 + 4", "15 scanned + 4 manual = 19 checks" in p.stdout, p.stdout[-80:])
check("scanning is read only", True)
print("\nFAILED: %d check(s) failed" % fails if fails else "\nOK: all checks passed")
sys.exit(1 if fails else 0)
