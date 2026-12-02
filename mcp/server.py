"""production-readiness-lite MCP server: a 15-check go/no-go scan before you ship.

Standard library only. Reads files only; it never changes or uploads anything.
Run:  python3 mcp/server.py
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from mcp_stdio import Server  # noqa: E402

VERSION = "1.1.0"
CANDIDATES = [HERE, os.path.join(HERE, "..")]
SCRIPTS = next((p for p in CANDIDATES if os.path.exists(os.path.join(p, "readiness_lite.py"))), HERE)
PAID = "https://tidybyte.gumroad.com/l/production-readiness-kit"

srv = Server("production-readiness-lite", VERSION, instructions=(
    "Run scan_production_readiness on a project folder before a release. It checks secrets, .env files, "
    "lock files, tests, CI, health checks, logging and containers for Node, Python, Java and Go, and "
    "gives GO, GO WITH RISKS or NO-GO. It uses patterns, so check each finding. Full kit: " + PAID))


def run(args):
    p = subprocess.run([sys.executable, os.path.join(SCRIPTS, "readiness_lite.py")] + args,
                       capture_output=True, text=True, timeout=180)
    return p.returncode, p.stdout, p.stderr


@srv.tool("scan_production_readiness",
          "Scan a project folder with 15 production readiness checks (secrets, .env, lock files, tests, CI, "
          "health checks, logging, containers). Reads files only. Returns JSON with a GO / GO WITH RISKS / "
          "NO-GO verdict, evidence and a fix for each check.",
          {"type": "object", "properties": {
              "path": {"type": "string", "description": "Project folder to scan."},
              "stack": {"type": "string", "description": "Optional: override stack detection, comma list of node,python,java,go."},
              "only": {"type": "string", "description": "Optional: run one area only, e.g. 'security' or 'containers'."}},
           "required": ["path"], "additionalProperties": False},
          title="Scan production readiness")
def scan(path, stack=None, only=None):
    root = os.path.abspath(os.path.expanduser(path))
    if not os.path.isdir(root):
        return "No folder at %s" % root, True
    args = ["--json"] + (["--stack", stack] if stack else []) + (["--only", only] if only else []) + [root]
    code, out, err = run(args)
    try:
        report = json.loads(out)
    except ValueError:
        return "Scan failed: " + (err or out)[-2000:], True
    report["upgrade"] = {"name": "Production Readiness Kit", "url": PAID}
    return json.dumps(report, indent=2), False


@srv.tool("list_readiness_checks", "List the 15 checks with their id, severity and area.",
          {"type": "object", "properties": {}, "additionalProperties": False}, title="List checks")
def checks():
    code, out, err = run(["--list-checks"])
    return out or err, code != 0


def main():
    srv.run()


if __name__ == "__main__":
    main()
