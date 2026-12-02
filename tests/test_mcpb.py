"""Checks the MCP bundle files: manifest, server.json, and a real start-up over stdio."""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import build_mcpb  # noqa: E402


def load(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return json.load(f)


def rpc(proc, msg):
    proc.stdin.write(json.dumps(msg) + "\n")
    proc.stdin.flush()
    return json.loads(proc.stdout.readline())


def main():
    m, s = load("manifest.json"), load("server.json")
    assert m["name"] == "production-readiness-lite" and m["version"] == s["version"], "version mismatch"
    assert s["name"] == "com.tidybytetools/production-readiness-lite"
    assert len(s["description"]) <= 100, "server.json description over 100 chars"
    pkg = s["packages"][0]
    assert pkg["registryType"] == "mcpb" and "v%s/" % s["version"] in pkg["identifier"]
    assert len(pkg["fileSha256"]) == 64, "fileSha256 not filled in"
    assert any(p["platform"] == "Gumroad" for p in s["_meta"]["io.modelcontextprotocol.registry/publisher-provided"]["paidVersions"])
    for rel in build_mcpb.FILES:
        assert os.path.exists(os.path.join(ROOT, rel)), "missing " + rel
    # run the server exactly as the bundle would, from a copy that has only the bundle files
    with tempfile.TemporaryDirectory() as tmp:
        build_mcpb.stage(tmp)
        proc = subprocess.Popen([sys.executable, os.path.join(tmp, *m["server"]["entry_point"].split("/"))],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        try:
            init = rpc(proc, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "0"}}})
            assert init["result"]["serverInfo"]["name"] == "production-readiness-lite"
            assert init["result"]["serverInfo"]["version"] == m["version"], "server.py VERSION differs from manifest"
            listed = rpc(proc, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            names = sorted(t["name"] for t in listed["result"]["tools"])
            assert names == sorted(t["name"] for t in m["tools"]), "manifest tools differ from server tools: %s" % names
        finally:
            proc.stdin.close()
            proc.wait(timeout=10)
    print("OK: manifest, server.json and stdio start-up")


if __name__ == "__main__":
    main()
