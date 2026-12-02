#!/usr/bin/env python3
"""readiness_lite.py: the free, 15 check version of the Production Readiness scan.

Reads files only. Never runs your code, never touches the network, never prints a secret value.
Standard library only (Python 3.9+). Uses `git ls-files` when the folder is a git repo.

  python3 readiness_lite.py [PATH] [--json] [--markdown FILE] [--stack node,python,java,go]
                            [--only AREA] [--strict] [--list-checks]

Exit code: 0 = GO, 1 = GO WITH RISKS, 2 = NO-GO. With --strict, GO WITH RISKS also exits 2.

15 scanned checks and 4 questions for a person. The paid kit has 45 and 22.
"""
import argparse, json, os, re, subprocess, sys

VERSION = "1.0.0"
AREAS = ["Source and secrets", "Build and dependencies", "Tests and CI", "Runtime and health",
         "Containers and deploy", "Data and migrations", "Observability", "Security"]
SEV_ORDER = {"blocker": 0, "important": 1, "nice": 2}
SKIP_DIRS = {".git", "node_modules", "vendor", "dist", "build", "target", ".venv", "venv", "env", "__pycache__",
             ".next", ".nuxt", ".tox", "coverage", ".gradle", ".idea", ".mypy_cache", ".pytest_cache", "site-packages", "bin", "obj"}
LOCK_NAMES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb", "poetry.lock", "uv.lock", "Pipfile.lock",
              "go.sum", "gradle.lockfile", "Cargo.lock", "composer.lock", "Gemfile.lock"}
TEXT_EXT = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".py", ".java", ".kt", ".go", ".json", ".yml", ".yaml", ".toml",
            ".properties", ".xml", ".gradle", ".kts", ".cfg", ".ini", ".env", ".sh", ".sql", ".md", ".txt", ".conf", ""}
SRC_EXT = {"node": {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}, "python": {".py"}, "java": {".java", ".kt"}, "go": {".go"}}
MAX_BYTES = 400_000


class Ctx:
    def __init__(self, root, stacks=None):
        self.root = os.path.abspath(root)
        self._cache = {}
        self.git = False
        self.tracked = None
        self.files = self._list_files()
        self.stacks = stacks or self._detect_stacks()
        self.is_service = self._detect_service()
        self.uses_db = self._detect_db()

    # ----- files
    def _list_files(self):
        out = []
        if os.path.isdir(os.path.join(self.root, ".git")):
            try:
                p = subprocess.run(["git", "-C", self.root, "ls-files", "-z"], capture_output=True, timeout=30)
                if p.returncode == 0:
                    self.git = True
                    self.tracked = set(x for x in p.stdout.decode("utf-8", "replace").split("\0") if x)
            except (OSError, subprocess.SubprocessError):
                pass
        for dp, dns, fns in os.walk(self.root):
            dns[:] = sorted(d for d in dns if d not in SKIP_DIRS)
            for fn in sorted(fns):
                out.append(os.path.relpath(os.path.join(dp, fn), self.root).replace(os.sep, "/"))
        return out

    def read(self, rel):
        if rel in self._cache:
            return self._cache[rel]
        path = os.path.join(self.root, rel)
        text = ""
        try:
            if os.path.getsize(path) <= MAX_BYTES:
                with open(path, "rb") as f:
                    raw = f.read()
                if b"\0" not in raw[:2000]:
                    text = raw.decode("utf-8", "replace")
        except OSError:
            pass
        self._cache[rel] = text
        return text

    def has(self, *names):
        s = set(self.files)
        return any(n in s for n in names)

    def find(self, pattern):
        r = re.compile(pattern)
        return [f for f in self.files if r.search(f)]

    @staticmethod
    def is_test(rel):
        low = rel.lower()
        parts = low.split("/")
        base = parts[-1]
        if any(p in ("test", "tests", "__tests__", "spec", "specs", "fixtures", "testdata", "examples", "example", "docs", "e2e", "mocks", "__mocks__") for p in parts[:-1]):
            return True
        if "src/test/" in low:
            return True
        return bool(re.search(r"(^test_.*\.py$|_test\.(py|go)$|\.(test|spec)\.[jt]sx?$|test\.java$|tests\.java$|conftest\.py$|^tests?\.py$)", base))

    def src(self, stacks=None):
        exts = set()
        for s in (stacks or self.stacks):
            exts |= SRC_EXT.get(s, set())
        return [f for f in self.files if os.path.splitext(f)[1] in exts and not self.is_test(f)]

    def text_files(self):
        return [f for f in self.files if os.path.splitext(f)[1] in TEXT_EXT and os.path.basename(f) not in LOCK_NAMES
                and not f.endswith(".min.js")]

    # ----- detection
    def _detect_stacks(self):
        st = set()
        if self.has("package.json"): st.add("node")
        if self.has("pyproject.toml", "setup.py", "Pipfile", "setup.cfg") or self.find(r"(^|/)requirements[^/]*\.txt$"): st.add("python")
        if self.has("pom.xml", "build.gradle", "build.gradle.kts"): st.add("java")
        if self.has("go.mod"): st.add("go")
        return st

    def manifests_text(self):
        names = [f for f in self.files if f.count("/") <= 2 and (os.path.basename(f) in
                 ("package.json", "pyproject.toml", "Pipfile", "setup.py", "pom.xml", "build.gradle", "build.gradle.kts", "go.mod")
                 or re.match(r"requirements[^/]*\.txt$", os.path.basename(f)))]
        return "\n".join(self.read(f) for f in names)

    def _detect_service(self):
        m = self.manifests_text().lower()
        if "node" in self.stacks and re.search(r'"(express|fastify|koa|@nestjs/core|@hapi/hapi|restify|hono)"', m): return True
        if "python" in self.stacks and re.search(r"\b(flask|fastapi|django|aiohttp|starlette|tornado|sanic|uvicorn|gunicorn|bottle)\b", m): return True
        if "java" in self.stacks and re.search(r"spring-boot-starter-web|quarkus|micronaut|javalin|dropwizard", m): return True
        if "go" in self.stacks:
            if re.search(r"gin-gonic/gin|labstack/echo|gofiber/fiber|go-chi/chi|gorilla/mux", m): return True
            for f in self.src(["go"]):
                if "ListenAndServe" in self.read(f): return True
        for f in self.src(["node"]):
            if "http.createServer" in self.read(f): return True
        for f in self.src(["python"]):
            if re.search(r"\bHTTPServer\(|http\.server|socketserver\.TCPServer", self.read(f)): return True
        return False

    def _detect_db(self):
        m = self.manifests_text().lower()
        pats = r"\b(prisma|typeorm|sequelize|knex|mongoose|pg|mysql2|sqlalchemy|django|psycopg2?|alembic|peewee|flyway|liquibase|gorm|sqlx|pgx|spring-boot-starter-data-jpa|spring-boot-starter-jdbc|mybatis|hibernate)\b"
        return bool(re.search(pats, m)) or "gorm.io" in m or "jmoiron/sqlx" in m or "jackc/pgx" in m


def grep(ctx, regex, files, flags=0, skip_comments=True):
    r = re.compile(regex, flags)
    hits = []
    for f in files:
        for i, line in enumerate(ctx.read(f).splitlines(), 1):
            s = line.strip()
            if skip_comments and (s.startswith("#") or s.startswith("//") or s.startswith("*") or s.startswith("/*")):
                continue
            if r.search(line):
                hits.append("%s:%d" % (f, i))
    return hits


def call_text(text, start):
    """Return the text of a call starting at the '(' index, up to the matching ')' (max 800 chars)."""
    depth = 0
    for i in range(start, min(len(text), start + 800)):
        c = text[i]
        if c == "(": depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0: return text[start:i + 1]
    return text[start:start + 800]


def lines_of(text, idx):
    return text.count("\n", 0, idx) + 1


# ===================================================================== checks
CHECKS = []
def check(cid, area, title, sev, fix):
    def deco(fn):
        CHECKS.append({"id": cid, "area": area, "title": title, "severity": sev, "fix": fix, "fn": fn})
        return fn
    return deco

def ev(items, n=3):
    items = list(items)
    return ", ".join(items[:n]) + (" and %d more" % (len(items) - n) if len(items) > n else "")

PASS, FAIL, NA = "pass", "fail", "na"

# ---------- 1 Source and secrets
@check("S01", AREAS[0], ".gitignore exists", "important", "Add a .gitignore for your stack (node_modules, .venv, build output, .env).")
def s01(c):
    return (PASS, ".gitignore found") if c.has(".gitignore") else (FAIL, "no .gitignore")

ENVFILE = re.compile(r"(^|/)\.env(\.[A-Za-z0-9_-]+)?$")
SAFE_ENV = re.compile(r"\.(example|sample|template|dist|defaults?)$")

@check("S02", AREAS[0], "No real .env file is committed", "blocker", "Remove it from git (`git rm --cached .env`), add .env to .gitignore, and rotate every secret that was in it.")
def s02(c):
    envs = [f for f in c.files if ENVFILE.search(f) and not SAFE_ENV.search(f)]
    if not envs:
        return PASS, "no .env files"
    if c.tracked is not None:
        bad = [f for f in envs if f in c.tracked]
        return (FAIL, "tracked by git: " + ev(bad)) if bad else (PASS, ".env exists locally but is not tracked")
    gi = c.read(".gitignore")
    if re.search(r"(?m)^\s*/?\.env(\*|\.\*)?\s*$", gi) or ".env*" in gi:
        return PASS, ".env exists and .gitignore ignores it (not a git repo, so tracking was not checked)"
    return FAIL, "found %s and .gitignore does not ignore .env" % ev(envs)

KEY_PATTERNS = [
    ("private key", re.compile(r"-----BEGIN (RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY")),
    ("AWS access key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("Stripe live key", re.compile(r"\b[sr]k_live_[0-9A-Za-z]{16,}\b")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
]
ASSIGN = re.compile(r"""(?i)\b(password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret)\b["']?\s*[:=]\s*["']([^"'\s]{8,})["']""")
PLACEHOLDER = re.compile(r"(?i)(example|changeme|change_me|your|xxx|<|\{\{|\$\{|process\.env|os\.environ|getenv|placeholder|dummy|sample|redacted|\*\*\*|todo|none|null|true|false)")

def secret_hits(c):
    hits = []
    for f in c.text_files():
        base = os.path.basename(f)
        if SAFE_ENV.search(base) or f.endswith(".md"):
            continue
        text = c.read(f)
        if not text:
            continue
        for kind, rx in KEY_PATTERNS:
            for m in rx.finditer(text):
                hits.append("%s:%d (%s)" % (f, lines_of(text, m.start()), kind))
        if not c.is_test(f):
            for m in ASSIGN.finditer(text):
                if not PLACEHOLDER.search(m.group(2)):
                    hits.append("%s:%d (hard-coded %s)" % (f, lines_of(text, m.start()), m.group(1).lower()))
    return hits

@check("S03", AREAS[0], "No keys, tokens or hard-coded passwords in files", "blocker", "Move the value to an environment variable or a secret manager, delete it from the file and from git history, and rotate it.")
def s03(c):
    h = secret_hits(c)
    return (FAIL, "values are hidden here; look at " + ev(h)) if h else (PASS, "no key patterns or hard-coded secret assignments found")

@check("S04", AREAS[0], ".env.example documents the settings", "nice", "Add a .env.example with every variable name and a harmless sample value.")
def s04(c):
    uses = any(re.search(r"process\.env|os\.environ|os\.getenv|System\.getenv|os\.Getenv", c.read(f)) for f in c.src())
    if not uses:
        return NA, "code does not read environment variables"
    ex = [f for f in c.files if re.search(r"(^|/)\.env\.(example|sample|template)$", f)]
    return (PASS, ex[0]) if ex else (FAIL, "code reads env vars but there is no .env.example")

@check("S05", AREAS[0], "README exists and explains how to run it", "important", "Add a README with: what it is, how to install, how to run, how to test, how to deploy.")
def s05(c):
    r = [f for f in c.files if re.match(r"(?i)readme(\.md|\.rst|\.txt)?$", f)]
    if not r:
        return FAIL, "no README at the top level"
    t = c.read(r[0]).lower()
    if re.search(r"(?m)^#+\s*.*(install|run|usage|getting started|quick ?start|setup|set up|development)", t):
        return PASS, r[0] + " has a run or setup section"
    return FAIL, r[0] + " has no install, run or setup heading"

@check("S06", AREAS[0], "LICENSE file present", "nice", "Add a LICENSE file (or mark the repo as private and proprietary in the README).")
def s06(c):
    return (PASS, "found") if c.find(r"(?i)^(license|licence|copying)(\.md|\.txt)?$") else (FAIL, "no LICENSE")

# ---------- 2 Build and dependencies
@check("B01", AREAS[1], "A lock file is committed", "important", "Commit your lock file (npm/yarn/pnpm, poetry/uv/Pipfile.lock or pinned requirements.txt, go.sum). Builds must give the same result tomorrow.")
def b01(c):
    if not c.stacks:
        return NA, "no known stack found"
    missing = []
    if "node" in c.stacks and not c.has("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb"): missing.append("node")
    if "python" in c.stacks:
        pinned = False
        for f in c.find(r"(^|/)requirements[^/]*\.txt$"):
            lines = [l for l in c.read(f).splitlines() if l.strip() and not l.strip().startswith(("#", "-"))]
            if not lines or sum("==" in l or "@" in l for l in lines) >= max(1, int(0.8 * len(lines))): pinned = True
        if not (c.has("poetry.lock", "uv.lock", "Pipfile.lock") or pinned): missing.append("python")
    if "go" in c.stacks and not c.has("go.sum"):
        gm = c.read("go.mod")
        if "require" in gm: missing.append("go")
    if "java" in c.stacks and c.has("build.gradle", "build.gradle.kts") and not c.has("gradle.lockfile") and not c.has("pom.xml"):
        return NA, "Gradle without a lockfile is common; pin versions in the build file (see B02)"
    if "java" in c.stacks and c.has("pom.xml") and "node" not in c.stacks and "python" not in c.stacks and "go" not in c.stacks:
        return NA, "Maven has no lock file; B02 checks that versions are pinned"
    return (FAIL, "no lock file for: " + ", ".join(missing)) if missing else (PASS, "lock file or pinned requirements found")

@check("B02", AREAS[1], "Dependency versions are pinned or bounded", "important", "Replace '*', 'latest', SNAPSHOT and open ranges with exact or bounded versions.")
def b02(c):
    bad = []
    for f in c.files:
        base = os.path.basename(f)
        if f.count("/") > 2: continue
        t = c.read(f)
        if base == "package.json":
            try:
                d = json.loads(t)
            except ValueError:
                continue
            for sec in ("dependencies", "devDependencies"):
                for k, v in (d.get(sec) or {}).items():
                    if str(v).strip() in ("*", "latest", "", "x"): bad.append("%s %s=%s" % (f, k, v))
        elif re.match(r"requirements[^/]*\.txt$", base):
            for i, l in enumerate(t.splitlines(), 1):
                s = l.strip()
                if s and not s.startswith(("#", "-")) and not re.search(r"==|@|~=|>=.*,.*<|<", s) and not s.startswith(("git+", "http")):
                    bad.append("%s:%d %s" % (f, i, re.split(r"[<>=!~ ]", s)[0]))
        elif base == "pom.xml":
            for blk in re.finditer(r"<(dependency|plugin|parent)>.*?</\1>", t, re.S):
                for m in re.finditer(r"<version>\s*([^<]*(SNAPSHOT|LATEST|RELEASE|[\[\(][^<]*,)[^<]*)</version>", blk.group(0)):
                    bad.append("%s:%d %s" % (f, lines_of(t, blk.start()), m.group(1).strip()))
        elif base in ("build.gradle", "build.gradle.kts"):
            for m in re.finditer(r"""['"][\w.\-]+:[\w.\-]+:([^'"]*(\+|latest\.\w+|SNAPSHOT)[^'"]*)['"]""", t):
                bad.append("%s:%d %s" % (f, lines_of(t, m.start()), m.group(1)))
    if not c.stacks:
        return NA, "no known stack found"
    return (FAIL, ev(bad)) if bad else (PASS, "no wildcard, latest, SNAPSHOT or unpinned entries")

@check("B03", AREAS[1], "Runtime version is declared", "nice", "Declare the runtime version: engines.node or .nvmrc, requires-python or .python-version, the go line in go.mod, java.version in the build file.")
def b03(c):
    if not c.stacks:
        return NA, "no known stack found"
    missing = []
    if "node" in c.stacks:
        ok = c.has(".nvmrc", ".node-version", ".tool-versions")
        try: ok = ok or bool(json.loads(c.read("package.json")).get("engines"))
        except ValueError: pass
        if not ok: missing.append("node")
    if "python" in c.stacks:
        ok = c.has(".python-version", ".tool-versions", "runtime.txt") or "requires-python" in c.read("pyproject.toml") or "python_requires" in c.read("setup.py") + c.read("setup.cfg") or "python_version" in c.read("Pipfile")
        if not ok: missing.append("python")
    if "go" in c.stacks and not re.search(r"(?m)^go\s+\d", c.read("go.mod")): missing.append("go")
    if "java" in c.stacks:
        t = c.read("pom.xml") + c.read("build.gradle") + c.read("build.gradle.kts")
        if not re.search(r"java\.version|maven\.compiler\.(source|target|release)|<release>|sourceCompatibility|JavaVersion|jvmToolchain|languageVersion", t): missing.append("java")
    return (FAIL, "not declared for: " + ", ".join(missing)) if missing else (PASS, "declared")

@check("B04", AREAS[1], "Dependency updates or audits are automated", "nice", "Add dependabot.yml or renovate.json, or run npm audit, pip-audit, govulncheck or OWASP dependency-check in CI.")
def b04(c):
    if c.has(".github/dependabot.yml", ".github/dependabot.yaml", "renovate.json", ".renovaterc", ".renovaterc.json", ".github/renovate.json"):
        return PASS, "update bot configured"
    for f in c.find(r"^\.github/workflows/.*\.ya?ml$") + c.find(r"(^|/)(\.gitlab-ci\.yml|Jenkinsfile)$"):
        if re.search(r"npm audit|pip-audit|govulncheck|dependency-check|snyk|trivy|safety check|osv-scanner|yarn audit|pnpm audit|dependency-review", c.read(f)):
            return PASS, "audit step in " + f
    return FAIL, "no update bot and no audit step in CI"

# ---------- 3 Tests and CI
TEST_FILE = re.compile(r"(^|/)(tests?\.py|test_[^/]*\.py|[^/]*_test\.(py|go)|[^/]*\.(test|spec)\.[jt]sx?|[^/]*Tests?\.java|[^/]*Tests?\.kt)$")

@check("T01", AREAS[2], "Tests exist", "important", "Add tests for the core paths first: login, payment, the main write path.")
def t01(c):
    tf = [f for f in c.files if TEST_FILE.search(f) or "src/test/" in f]
    return (PASS, "%d test file(s), e.g. %s" % (len(tf), tf[0])) if tf else (FAIL, "no test files found")

@check("T02", AREAS[2], "A test command is defined", "important", "Define one command that runs all tests (npm test, pytest, go test ./..., mvn test) and write it in the README.")
def t02(c):
    if not c.stacks:
        return NA, "no known stack found"
    ok = []
    if "node" in c.stacks:
        try:
            s = (json.loads(c.read("package.json")).get("scripts") or {}).get("test", "")
        except ValueError:
            s = ""
        if s and "no test specified" not in s: ok.append("npm test")
    if "python" in c.stacks and (c.has("pytest.ini", "tox.ini", "noxfile.py") or "pytest" in c.read("pyproject.toml") or "unittest" in c.read("Makefile") or c.find(r"(^|/)test_[^/]*\.py$")): ok.append("pytest")
    if "go" in c.stacks and [f for f in c.files if f.endswith("_test.go")]: ok.append("go test")
    if "java" in c.stacks and [f for f in c.files if "src/test/" in f]: ok.append("mvn/gradle test")
    mk = c.read("Makefile")
    if re.search(r"(?m)^test\s*:", mk): ok.append("make test")
    return (PASS, ", ".join(ok)) if ok else (FAIL, "no test command found")

CI_FILES = r"(^\.github/workflows/[^/]+\.ya?ml$|(^|/)\.gitlab-ci\.yml$|(^|/)Jenkinsfile$|^\.circleci/config\.yml$|(^|/)azure-pipelines\.yml$|(^|/)bitbucket-pipelines\.yml$|(^|/)\.travis\.yml$|(^|/)cloudbuild\.ya?ml$)"

@check("T03", AREAS[2], "CI config exists", "important", "Add a CI pipeline that runs on every pull request (GitHub Actions, GitLab CI, CircleCI, Jenkins).")
def t03(c):
    f = c.find(CI_FILES)
    return (PASS, ev(f)) if f else (FAIL, "no CI config found")

@check("T04", AREAS[2], "CI runs the tests", "important", "Add a step that runs the test command and fails the build when it fails.")
def t04(c):
    f = c.find(CI_FILES)
    if not f:
        return FAIL, "no CI config"
    for x in f:
        if re.search(r"(?i)\b(npm (run )?test|npm t\b|yarn test|pnpm (run )?test|pytest|tox|nox|go test|mvn[^\n]*\b(test|verify|package)|gradle[^\n]*\b(test|check|build)|make test|python -m unittest|\./gradlew)", c.read(x)):
            return PASS, "test step in " + x
    return FAIL, "CI config has no test command"

@check("T05", AREAS[2], "CI runs lint or a type check", "nice", "Add lint and type check steps (eslint, tsc, ruff, mypy, go vet, golangci-lint, checkstyle).")
def t05(c):
    f = c.find(CI_FILES)
    if not f:
        return FAIL, "no CI config"
    for x in f:
        if re.search(r"(?i)\b(eslint|lint|tsc\b|mypy|ruff|flake8|pylint|pyright|go vet|golangci|checkstyle|spotbugs|prettier --check|typecheck|type-check)", c.read(x)):
            return PASS, "lint or type check in " + x
    return FAIL, "no lint or type check in CI"

@check("T06", AREAS[2], "CI runs on pull requests", "nice", "Trigger CI on pull requests, not only on pushes to main.")
def t06(c):
    gh = c.find(r"^\.github/workflows/[^/]+\.ya?ml$")
    if gh:
        return (PASS, "pull_request trigger found") if any("pull_request" in c.read(x) for x in gh) else (FAIL, "no workflow runs on pull_request")
    other = c.find(r"(^|/)(\.gitlab-ci\.yml|Jenkinsfile)$|^\.circleci/config\.yml$|azure-pipelines\.yml$|bitbucket-pipelines\.yml$")
    return (NA, "non GitHub CI: check that it runs on merge requests") if other else (FAIL, "no CI config")

@check("T07", AREAS[2], "No focused or disabled-by-accident tests", "important", "Remove .only, fdescribe and fit from tests. A skipped test needs a reason and a ticket.")
def t07(c):
    tests = [f for f in c.files if TEST_FILE.search(f) and os.path.splitext(f)[1] in (".js", ".jsx", ".ts", ".tsx")]
    hits = grep(c, r"\b(describe|it|test)\.only\(|\b(fdescribe|fit)\(", tests)
    return (FAIL, ".only or focused test at " + ev(hits)) if hits else (PASS, "none found")

# ---------- 4 Runtime and health
def svc(c, fn):
    return fn() if c.is_service else (NA, "not a network service")

@check("R01", AREAS[3], "A health endpoint exists", "important", "Add GET /health (alive) and GET /ready (can reach its dependencies). Orchestrators and load balancers use them to avoid sending traffic to a broken copy.")
def r01(c):
    def run():
        if re.search(r"spring-boot-starter-actuator", c.manifests_text()):
            return PASS, "Spring Boot actuator"
        h = grep(c, r"""(?i)["'`/](healthz?|readyz?|livez?|alive|ping|_health)\b["'`/ ]?""", c.src())
        return (PASS, ev(h, 2)) if h else (FAIL, "no /health, /healthz, /ready or /livez route found")
    return svc(c, run)

@check("R02", AREAS[3], "SIGTERM is handled (graceful shutdown)", "important", "On SIGTERM stop accepting new requests, finish the ones in flight, close the database, then exit. Otherwise every deploy drops requests.")
def r02(c):
    def run():
        m = c.manifests_text().lower()
        if "node" in c.stacks and any("SIGTERM" in c.read(f) for f in c.src(["node"])): return PASS, "SIGTERM handler found"
        if "python" in c.stacks:
            if any("SIGTERM" in c.read(f) for f in c.src(["python"])): return PASS, "SIGTERM handler found"
            if re.search(r"\b(gunicorn|uvicorn|hypercorn|daphne)\b", m): return PASS, "app server (gunicorn/uvicorn) handles SIGTERM"
        if "java" in c.stacks:
            cfg = "\n".join(c.read(f) for f in c.files if re.search(r"application[^/]*\.(properties|ya?ml)$", f))
            if re.search(r"server\.shutdown\s*=\s*graceful|shutdown:\s*graceful", cfg): return PASS, "server.shutdown=graceful"
            if grep(c, r"addShutdownHook|@PreDestroy", c.src(["java"])): return PASS, "shutdown hook found"
        if "go" in c.stacks:
            g = "\n".join(c.read(f) for f in c.src(["go"]))
            if re.search(r"signal\.Notify(Context)?\(", g) and ".Shutdown(" in g: return PASS, "signal.Notify and Shutdown found"
        return FAIL, "no SIGTERM handling found for " + ", ".join(sorted(c.stacks))
    return svc(c, run)

@check("R03", AREAS[3], "Outgoing HTTP calls have timeouts", "important", "Set a timeout on every outgoing HTTP call (requests: timeout=10, fetch: AbortSignal.timeout(10000), Go: http.Client{Timeout: ...}). A hung dependency must not hang your service.")
def r03(c):
    hits = []
    for f in c.src(["python"]):
        t = c.read(f)
        for m in re.finditer(r"\brequests\.(get|post|put|patch|delete|head|request)\(", t):
            if "timeout" not in call_text(t, m.end() - 1): hits.append("%s:%d requests without timeout" % (f, lines_of(t, m.start())))
        for m in re.finditer(r"\burlopen\(", t):
            if "timeout" not in call_text(t, m.end() - 1): hits.append("%s:%d urlopen without timeout" % (f, lines_of(t, m.start())))
    node_src = c.src(["node"])
    axios_global = any(re.search(r"axios\.defaults\.timeout|axios\.create\([^)]*timeout", c.read(f)) for f in node_src)
    for f in node_src:
        t = c.read(f)
        for m in re.finditer(r"(?<![\w.])fetch\(", t):
            if not re.search(r"signal", call_text(t, m.end() - 1)): hits.append("%s:%d fetch without signal/timeout" % (f, lines_of(t, m.start())))
        if not axios_global:
            for m in re.finditer(r"\baxios\.(get|post|put|patch|delete|head|request)\(", t):
                if "timeout" not in call_text(t, m.end() - 1): hits.append("%s:%d axios without timeout" % (f, lines_of(t, m.start())))
    for f in c.src(["go"]):
        t = c.read(f)
        for m in re.finditer(r"\bhttp\.(Get|Post|PostForm|Head)\(|http\.DefaultClient", t):
            hits.append("%s:%d default http client has no timeout" % (f, lines_of(t, m.start())))
        for m in re.finditer(r"http\.Client\{", t):
            if "Timeout" not in call_text(t.replace("{", "(").replace("}", ")"), m.end() - 1): hits.append("%s:%d http.Client without Timeout" % (f, lines_of(t, m.start())))
        for m in re.finditer(r"\bhttp\.ListenAndServe\(", t):
            hits.append("%s:%d http.ListenAndServe has no server timeouts; use http.Server{ReadHeaderTimeout: ...}" % (f, lines_of(t, m.start())))
    for f in c.src(["java"]):
        t = c.read(f)
        for m in re.finditer(r"new RestTemplate\(\)|HttpClient\.newHttpClient\(\)", t):
            hits.append("%s:%d client without timeouts" % (f, lines_of(t, m.start())))
    if not (c.src()):
        return NA, "no source files for known stacks"
    return (FAIL, ev(hits)) if hits else (PASS, "every outgoing call found sets a timeout")

@check("R04", AREAS[3], "Port and settings come from the environment", "nice", "Read the port and all settings from environment variables with safe defaults.")
def r04(c):
    def run():
        if "java" in c.stacks and len(c.stacks) == 1:
            return NA, "Spring and most Java frameworks read SERVER_PORT automatically"
        for f in c.src():
            if re.search(r"process\.env\.PORT|os\.environ(\.get)?\W*\[?\(?[\"']PORT|os\.getenv\([\"']PORT|os\.Getenv\([\"']PORT|System\.getenv\([\"']PORT|\$PORT|\$\{PORT", c.read(f)): return PASS, f
        df = "\n".join(c.read(f) for f in c.files if os.path.basename(f) in ("Dockerfile", "Procfile", "docker-compose.yml", "compose.yaml"))
        if re.search(r"\$\{?PORT|\bPORT\b", df): return PASS, "PORT used in Docker or Procfile"
        return FAIL, "no PORT setting found; the port looks hard-coded"
    return svc(c, run)

@check("R05", AREAS[3], "Debug mode is not switched on", "important", "Turn debug off in production. Debug pages show source code, settings and sometimes secrets.")
def r05(c):
    hits = grep(c, r"\bdebug\s*=\s*True\b|^\s*DEBUG\s*=\s*True\b|\.run\([^)]*debug\s*=\s*True|NODE_ENV\s*=\s*development|spring\.devtools\.restart\.enabled\s*=\s*true", [f for f in c.text_files() if not c.is_test(f) and not f.endswith(".md")])
    return (FAIL, "debug on at " + ev(hits)) if hits else (PASS, "none found")

@check("R06", AREAS[3], "No hard-coded localhost addresses in app code", "nice", "Read hosts for databases and other services from configuration.")
def r06(c):
    rx = re.compile(r"""["'](https?|postgres(ql)?|mysql|redis|mongodb|amqp)://(localhost|127\.0\.0\.1)""")
    hits = []
    for f in c.src():
        for i, line in enumerate(c.read(f).splitlines(), 1):
            if line.strip().startswith(("#", "//", "*")): continue
            if rx.search(line) and not re.search(r"(?i)config|settings|default|health|ready|ping|probe", line):
                hits.append("%s:%d" % (f, i))
    return (FAIL, ev(hits)) if hits else (PASS, "none found")

# ---------- 5 Containers and deploy
def dockerfiles(c): return [f for f in c.files if not f.startswith(".devcontainer/") and re.match(r"(?i)(.*/)?(dockerfile|[^/]*\.dockerfile)(\.[\w-]+)?$", f)]
DEPLOY_FILES = ("Procfile", "fly.toml", "render.yaml", "app.yaml", "serverless.yml", "serverless.yaml", "vercel.json", "netlify.toml", "railway.json", "railway.toml", "docker-compose.yml", "compose.yaml", "Jenkinsfile", "cloudbuild.yaml", "wrangler.toml", "wrangler.jsonc")

@check("C01", AREAS[4], "A way to deploy is in the repo", "nice", "Commit the deploy config: a Dockerfile, Kubernetes manifests, a Procfile, or the platform file (fly.toml, render.yaml, serverless.yml).")
def c01(c):
    def run():
        if dockerfiles(c) or c.has(*DEPLOY_FILES) or c.find(r"(^|/)(k8s|kubernetes|helm|charts|deploy|terraform)/") or c.find(r"\.tf$"):
            return PASS, "deploy config found"
        return FAIL, "no Dockerfile, platform file, Kubernetes manifests or Terraform"
    return svc(c, run)

def last_from_lines(t):
    return [l.strip() for l in t.splitlines() if re.match(r"(?i)\s*FROM\s", l)]

@check("C02", AREAS[4], "Container does not run as root", "important", "Add a USER instruction with a non-root user before CMD (for example USER node, or create a user with adduser).")
def c02(c):
    d = dockerfiles(c)
    if not d: return NA, "no Dockerfile"
    bad = []
    for f in d:
        t = c.read(f)
        users = re.findall(r"(?im)^\s*USER\s+(\S+)", t)
        if not users or users[-1].lower() in ("root", "0", "0:0", "root:root"): bad.append(f)
    return (FAIL, "runs as root: " + ev(bad)) if bad else (PASS, "USER set in " + ev(d))

@check("C03", AREAS[4], "Base image tags are pinned", "important", "Pin a version in FROM (node:22.11-alpine, python:3.12-slim) instead of :latest or no tag. Better, pin a digest.")
def c03(c):
    d = dockerfiles(c)
    if not d: return NA, "no Dockerfile"
    bad = []
    for f in d:
        t = c.read(f); aliases = set(a.lower() for a in re.findall(r"(?im)^\s*FROM\s+\S+\s+AS\s+(\S+)", t))
        for i, l in enumerate(t.splitlines(), 1):
            m = re.match(r"(?i)\s*FROM\s+(--\S+\s+)*(\S+)", l)
            if not m: continue
            img = m.group(2)
            if img.lower() in aliases or img.lower() == "scratch" or img.startswith("$") or "@sha256:" in img: continue
            tag = img.split(":", 1)[1] if ":" in img.rsplit("/", 1)[-1] else ""
            if not tag or tag == "latest": bad.append("%s:%d %s" % (f, i, img))
    return (FAIL, ev(bad)) if bad else (PASS, "all FROM lines pinned")

@check("C04", AREAS[4], "A health check is defined for the container", "nice", "Add HEALTHCHECK to the Dockerfile, or livenessProbe and readinessProbe in your Kubernetes manifest.")
def c04(c):
    def run():
        txt = "\n".join(c.read(f) for f in dockerfiles(c) + c.find(r"\.ya?ml$") if not f.startswith(".github/"))
        if not dockerfiles(c) and not re.search(r"kind:\s*Deployment", txt): return NA, "no Dockerfile or Deployment manifest"
        return (PASS, "HEALTHCHECK or probe found") if re.search(r"(?m)^\s*HEALTHCHECK\b|readinessProbe:|livenessProbe:|healthcheck:", txt) else (FAIL, "no HEALTHCHECK or probe")
    return svc(c, run)

@check("C05", AREAS[4], ".dockerignore keeps junk and secrets out of the image", "nice", "Add .dockerignore with .git, node_modules, .env, *.pem and build output.")
def c05(c):
    if not dockerfiles(c): return NA, "no Dockerfile"
    di = c.read(".dockerignore")
    if not di: return FAIL, "no .dockerignore"
    return (PASS, ".dockerignore ignores .git and .env") if ".git" in di and ".env" in di else (FAIL, ".dockerignore should list .git and .env")

@check("C06", AREAS[4], "No secrets baked into the image", "blocker", "Never put secrets in ENV, ARG or COPY .env. Pass them at run time from a secret store.")
def c06(c):
    hits = []
    for f in dockerfiles(c):
        for i, l in enumerate(c.read(f).splitlines(), 1):
            s = l.strip()
            if re.match(r"(?i)(ENV|ARG)\s+\w*(PASSWORD|SECRET|TOKEN|API_?KEY|PRIVATE_?KEY)\w*\s*[= ]\s*[^\s$][^\s]*", s) and not re.search(r"\$\{?\w+", s.split("=", 1)[-1]): hits.append("%s:%d" % (f, i))
            if re.match(r"(?i)(COPY|ADD)\s+.*\.env\b(?!\.example)", s) or re.match(r"(?i)(COPY|ADD)\s+.*\.(pem|key)\b", s): hits.append("%s:%d copies a secret file" % (f, i))
    if not dockerfiles(c): return NA, "no Dockerfile"
    return (FAIL, ev(hits)) if hits else (PASS, "none found")

@check("C07", AREAS[4], "Compiled apps use a multi-stage build", "nice", "Build in one stage and copy only the result into a small runtime image. Smaller image, fewer attack surfaces.")
def c07(c):
    d = dockerfiles(c)
    if not d or not ({"go", "java"} & c.stacks): return NA, "no Dockerfile or not a compiled stack"
    return (PASS, "multi-stage") if any(len(last_from_lines(c.read(f))) >= 2 for f in d) else (FAIL, "single stage image for a compiled app")

@check("C08", AREAS[4], "Kubernetes manifests set limits, probes and a pinned image", "important", "In each Deployment set resources.limits, a readinessProbe, and an image tag that is not :latest.")
def c08(c):
    ms = [f for f in c.files if re.search(r"\.ya?ml$", f) and not f.startswith(".github/") and re.search(r"(?m)^kind:\s*(Deployment|StatefulSet)", c.read(f))]
    if not ms: return NA, "no Deployment manifests"
    bad = []
    for f in ms:
        t = c.read(f)
        if not re.search(r"limits:", t): bad.append(f + " has no resource limits")
        if "readinessProbe:" not in t: bad.append(f + " has no readinessProbe")
        if re.search(r"image:\s*\S+:latest\b|image:\s*[^\s:@]+\s*$", t, re.M): bad.append(f + " uses an unpinned image")
    return (FAIL, ev(bad)) if bad else (PASS, "limits, probes and pinned images in " + ev(ms))

# ---------- 6 Data and migrations
MIG_DIRS = r"(^|/)(migrations?|alembic/versions|db/migrate|prisma/migrations|flyway|liquibase|src/main/resources/db/(migration|changelog)|sql/migrations)/"

@check("D01", AREAS[5], "Database changes are in migrations", "important", "Use a migration tool (Prisma, Alembic, Django, Flyway, Liquibase, goose, golang-migrate) so every schema change is a reviewed file.")
def d01(c):
    if not c.uses_db: return NA, "no database library found"
    m = c.find(MIG_DIRS) + c.find(r"(^|/)(changelog[^/]*\.(xml|ya?ml)|schema\.rb)$")
    return (PASS, ev(m, 1)) if m else (FAIL, "database library found but no migrations folder")

@check("D02", AREAS[5], "The app does not auto-change the production schema", "important", "Do not use ddl-auto=update/create, synchronize: true or sync({force: true}) in production. Run migrations as a separate, reviewed step.")
def d02(c):
    if not c.uses_db: return NA, "no database library found"
    hits = grep(c, r"ddl-auto\s*[=:]\s*(create|create-drop|update)\b|\bsynchronize\s*:\s*true|\.sync\(\s*\{\s*(force|alter)\s*:\s*true|db\.drop_all\(|AutoMigrate\(", [f for f in c.text_files() if not c.is_test(f) and not f.endswith(".md")])
    return (FAIL, ev(hits)) if hits else (PASS, "none found")

@check("D03", AREAS[5], "Destructive migration steps are flagged", "nice", "Dropping a column or table breaks the old app version during a deploy. Do it in two releases: stop using it, then drop it.")
def d03(c):
    m = [f for f in c.files if re.search(MIG_DIRS, f) and os.path.splitext(f)[1] in (".sql", ".py", ".js", ".ts", ".xml", ".java", ".kt", ".rb")]
    if not m: return NA, "no migration files"
    pat = re.compile(r"(?i)\bDROP\s+(TABLE|COLUMN)\b|\bTRUNCATE\b|drop_table|drop_column|dropColumn|dropTable|DeleteModel|RemoveField")
    hits = []
    for f in m:
        text = c.read(f)
        if f.endswith(".py") and "def downgrade" in text:
            text = text.split("def downgrade")[0]
        for i, line in enumerate(text.splitlines(), 1):
            if not line.strip().startswith(("#", "//", "--")) and pat.search(line): hits.append("%s:%d" % (f, i))
    return (FAIL, "destructive step at " + ev(hits)) if hits else (PASS, "none found")

# ---------- 7 Observability
@check("O01", AREAS[6], "A logging library is used instead of print or console.log", "nice", "Use a real logger (pino, winston, logging, structlog, slog, zap, slf4j) with levels and JSON output, and send logs to one place.")
def o01(c):
    def run():
        s = c.src()
        if not s: return NA, "no source files"
        node = "node" in c.stacks and re.search(r'"(pino|winston|bunyan|log4js|loglevel|signale)"', c.manifests_text())
        py = "python" in c.stacks and any(re.search(r"^\s*(import logging|from logging|import structlog|from loguru|import loguru)", c.read(f), re.M) for f in c.src(["python"]))
        go = "go" in c.stacks and any(re.search(r'"(log/slog|log|go\.uber\.org/zap|github\.com/rs/zerolog|github\.com/sirupsen/logrus)"', c.read(f)) for f in c.src(["go"]))
        java = "java" in c.stacks and any(re.search(r"org\.slf4j|java\.util\.logging|log4j|lombok\.extern", c.read(f)) for f in c.src(["java"]))
        if node or py or go or java: return PASS, "logging library in use"
        raw = grep(c, r"\bconsole\.(log|error)\(|^\s*print\(|System\.out\.print|fmt\.Print", s)
        return (FAIL, "%d print-style calls and no logging library, e.g. %s" % (len(raw), ev(raw, 2))) if len(raw) >= 3 else (PASS, "very little output code")
    return svc(c, run)

@check("O02", AREAS[6], "Errors or metrics go somewhere you can see", "nice", "Add error tracking or metrics: Sentry, OpenTelemetry, Prometheus client, Micrometer, Datadog, New Relic.")
def o02(c):
    def run():
        t = c.manifests_text().lower()
        return (PASS, "monitoring library in manifest") if re.search(r"sentry|opentelemetry|prom-client|prometheus|micrometer|datadog|dd-trace|newrelic|new_relic|honeycomb|elastic-apm|bugsnag|rollbar|spring-boot-starter-actuator|promhttp", t) else (FAIL, "no error tracking or metrics library")
    return svc(c, run)

@check("O03", AREAS[6], "Logs do not print secrets", "important", "Never log passwords, tokens or Authorization headers. Mask them or leave them out.")
def o03(c):
    hits = grep(c, r"(?i)\b(log|logger|logging|console|print|println|printf|Printf|Println)\w*[.(].*\b(password|passwd|secret|api[_-]?key|authorization|access[_-]?token|bearer)\b", c.src())
    return (FAIL, "may log a secret at " + ev(hits)) if hits else (PASS, "none found")

# ---------- 8 Security
@check("X01", AREAS[7], "TLS certificate checks are not turned off", "blocker", "Remove verify=False, rejectUnauthorized: false, InsecureSkipVerify: true and NODE_TLS_REJECT_UNAUTHORIZED=0. Fix the certificate instead.")
def x01(c):
    hits = grep(c, r"verify\s*=\s*False|rejectUnauthorized\s*:\s*false|InsecureSkipVerify\s*:\s*true|NODE_TLS_REJECT_UNAUTHORIZED\s*[=:]\s*[\"']?0|TrustAllCerts|ALLOW_ALL_HOSTNAME_VERIFIER|CURLOPT_SSL_VERIFYPEER\s*,\s*(false|0)", [f for f in c.text_files() if not c.is_test(f) and not f.endswith(".md")])
    return (FAIL, ev(hits)) if hits else (PASS, "none found")

@check("X02", AREAS[7], "CORS is not open to everyone with credentials", "important", "List the exact allowed origins. Never combine a wildcard origin with credentials.")
def x02(c):
    bad = []
    for f in c.src():
        t = c.read(f)
        if re.search(r"""origin\s*:\s*(["']\*["']|true)|allow_origins\s*=\s*\[\s*["']\*["']|allowedOrigins\s*\(\s*"\*"|AllowAllOrigins\s*:\s*true|setAllowedOrigins\(.*"\*"|@CrossOrigin\s*\(\s*(origins\s*=\s*)?"\*"\s*\)""", t) and re.search(r"credentials\s*:\s*true|allow_credentials\s*=\s*True|allowCredentials\(\s*true|AllowCredentials\s*:\s*true|setAllowCredentials\(true|allowCredentials\s*=\s*\"true\"", t):
            bad.append(f)
    return (FAIL, "wildcard origin with credentials in " + ev(bad)) if bad else (PASS, "none found")

@check("X03", AREAS[7], "No eval or shell string building", "important", "Avoid eval, exec with user text, shell=True, pickle.loads and yaml.load on untrusted data. Use argument lists and safe loaders.")
def x03(c):
    pats = r"\beval\(|new Function\(|\bshell\s*=\s*True|\bpickle\.loads?\(|\byaml\.load\((?![^)]*Safe)|\bos\.system\(|child_process\.exec(Sync)?\(\s*[`\"'].*(\$\{|\+)|exec\.Command\(\s*\"(sh|bash)\"\s*,\s*\"-c\"|Runtime\.getRuntime\(\)\.exec\("
    hits = grep(c, pats, c.src())
    return (FAIL, ev(hits)) if hits else (PASS, "none found")

@check("X04", AREAS[7], "SQL is not built by joining strings", "important", "Use parameters (? or $1 or :name) for every value. Never build SQL with +, f-strings, template strings or Sprintf.")
def x04(c):
    pats = (r"""(?i)\.(execute|query|raw|exec)\w*\(\s*f["']|\.(execute|query)\(\s*["'][^"']*(select|insert|update|delete)[^"']*["']\s*(%|\+)"""
            r"""|\.(query|raw|execute)\(\s*`[^`]*\$\{|Sprintf\(\s*"[^"]*(SELECT|INSERT|UPDATE|DELETE)\b|(createQuery|createNativeQuery|prepareStatement|executeQuery)\(\s*"[^"]*(select|insert|update|delete)[^"]*"\s*\+""")
    hits = grep(c, pats, c.src())
    return (FAIL, ev(hits)) if hits else (PASS, "none found")

@check("X05", AREAS[7], "No default or placeholder credentials", "important", "Remove admin/admin, changeme and similar. Require a real value from the environment and refuse to start without it.")
def x05(c):
    files = [f for f in c.text_files() if not c.is_test(f) and not f.endswith(".md") and not SAFE_ENV.search(f)]
    hits = grep(c, r"""(?i)["']?(password|passwd|secret|pwd)["']?\s*[:=]\s*["'](admin|root|password|password123|changeme|change_me|secret|123456|letmein|default|test1234)["']|admin:admin\b|:changeme@""", files)
    return (FAIL, ev(hits)) if hits else (PASS, "none found")

@check("X06", AREAS[7], "Debug and management endpoints are not exposed", "important", "Expose only health (and metrics on a private port). Do not expose '*' actuator endpoints or /debug routes.")
def x06(c):
    files = [f for f in c.text_files() if not c.is_test(f) and not f.endswith(".md")]
    hits = grep(c, r"""management\.endpoints\.web\.exposure\.include\s*=\s*\*|exposure:\s*\n?\s*include:\s*["']?\*|["']/debug/pprof|import\s+_\s+"net/http/pprof"|["']/(debug|console|admin/shell)["']""", files)
    for f in c.files:
        if re.search(r"application[^/]*\.ya?ml$", f) and re.search(r"include:\s*[\"']?\*", c.read(f)): hits.append(f)
    return (FAIL, ev(hits)) if hits else (PASS, "none found")

@check("X07", AREAS[7], "Rate limiting exists in the app (or you can name where it lives)", "nice", "Add rate limits on login and write endpoints, in the app or at the gateway. If it is at the gateway, record that in the go/no-go sheet.")
def x07(c):
    def run():
        t = c.manifests_text().lower()
        if re.search(r"express-rate-limit|rate-limiter-flexible|@fastify/rate-limit|@nestjs/throttler|slowapi|flask-limiter|django-ratelimit|djangorestframework|bucket4j|resilience4j|golang\.org/x/time|tollbooth|ulule/limiter|didip/tollbooth", t): return PASS, "rate limit library found"
        return FAIL, "no rate limit library found"
    return svc(c, run)

@check("X08", AREAS[7], "A security policy file exists", "nice", "Add SECURITY.md that says how to report a problem and who answers.")
def x08(c):
    return (PASS, "found") if c.find(r"(?i)(^|/)(SECURITY\.md|security\.txt)$") else (FAIL, "no SECURITY.md or security.txt")


# ===================================================================== manual questions
MANUAL = [
    ("M01", 0, "Is the main branch protected, with a review needed before merge?"),
    ("M02", 0, "Are all production secrets in a secret manager, with an owner and a rotation date?"),
    ("M03", 1, "Can you rebuild the exact release from a tag or commit?"),
    ("M04", 1, "Does production run the same build artifact that passed in staging?"),
    ("M05", 2, "Did you run the main user paths on staging with production-like data?"),
    ("M06", 2, "Did you load test at about twice the expected peak, and do you know the limit?"),
    ("M07", 3, "Do you know the CPU, memory and connection numbers at normal load?"),
    ("M08", 3, "Do you know what happens when each dependency is down (database, cache, payment, email)?"),
    ("M09", 4, "Did you practice a rollback in the last month, and do you know how long it takes?"),
    ("M10", 4, "Can you deploy with no downtime, or is the downtime window announced?"),
    ("M11", 4, "Is there a feature flag or kill switch for the riskiest new part?"),
    ("M12", 5, "Are there backups, and did someone restore one successfully this quarter?"),
    ("M13", 5, "Is each migration safe for the previous app version to run against?"),
    ("M14", 5, "Do you know how long data is kept and how personal data gets deleted on request?"),
    ("M15", 6, "Do alerts for errors, latency and saturation reach a named person who is on call?"),
    ("M16", 6, "Is there one dashboard showing traffic, errors, latency and saturation?"),
    ("M17", 6, "Can you search the logs of the last 7 days in under a minute?"),
    ("M18", 7, "Has every role been tested against what it must not be able to do?"),
    ("M19", 7, "Is abuse covered at the edge (WAF, gateway, bot rules) for login and signup?"),
    ("M20", 7, "Are third-party licenses and data processing agreements checked for the new parts?"),
    ("M21", 3, "Is there a runbook with the first five minutes of steps and a named owner?"),
    ("M22", 4, "Is the rollback owner named, and is there a status page and customer message ready?"),
]


LITE_IDS = {'S01', 'C02', 'R03', 'D02', 'T03', 'X05', 'S02', 'T01', 'S03', 'R02', 'S05', 'R01', 'X01', 'B01', 'C03'}
LITE_MANUAL = {'M02', 'M12', 'M09', 'M15'}
CHECKS[:] = [c for c in CHECKS if c["id"] in LITE_IDS]
MANUAL[:] = [m for m in MANUAL if m[0] in LITE_MANUAL]

# ===================================================================== run and report
def run_checks(ctx, only=None):
    results = []
    for ch in CHECKS:
        if only and only.lower() not in ch["area"].lower():
            continue
        try:
            status, evidence = ch["fn"](ctx)
        except Exception as e:  # a bug in a check must not hide the rest
            status, evidence = "error", "check crashed: %s" % e
        results.append({"id": ch["id"], "area": ch["area"], "title": ch["title"], "severity": ch["severity"],
                        "status": status, "evidence": evidence, "fix": ch["fix"] if status == FAIL else ""})
    return results

def verdict(results):
    fails = [r for r in results if r["status"] == FAIL]
    if any(r["severity"] == "blocker" for r in fails): return "NO-GO"
    if any(r["severity"] == "important" for r in fails): return "GO WITH RISKS"
    return "GO"

def render_text(root, ctx, results, only=None):
    out = []
    v = verdict(results)
    cnt = {s: sum(1 for r in results if r["status"] == s) for s in (PASS, FAIL, NA, "error")}
    out.append("READINESS SCAN (lite)  %s" % root)
    out.append("stacks: %s   service: %s   database: %s   git: %s" % (", ".join(sorted(ctx.stacks)) or "none found", "yes" if ctx.is_service else "no", "yes" if ctx.uses_db else "no", "yes" if ctx.git else "no"))
    out.append("")
    out.append("VERDICT: %s    (%d pass, %d fail, %d not applicable)" % (v, cnt[PASS], cnt[FAIL], cnt[NA]))
    if v == "NO-GO": out.append("Fix every BLOCKER below before release.")
    elif v == "GO WITH RISKS": out.append("No blockers. Fix the IMPORTANT items or accept each one in writing in the go/no-go sheet.")
    else: out.append("No blockers or important gaps found by the scan. Now answer the manual questions below.")
    out.append("")
    for area in AREAS:
        rs = [r for r in results if r["area"] == area]
        if not rs: continue
        out.append("== " + area)
        for r in rs:
            tag = {PASS: "PASS", FAIL: "FAIL", NA: "n/a ", "error": "ERR "}[r["status"]]
            out.append("  %s %-4s %-9s %s" % (tag, r["id"], r["severity"], r["title"]))
            if r["status"] == FAIL:
                out.append("       found: %s" % r["evidence"])
                out.append("       fix:   %s" % r["fix"])
        out.append("")
    todo = sorted((r for r in results if r["status"] == FAIL), key=lambda r: (SEV_ORDER[r["severity"]], r["id"]))[:5]
    if todo:
        out.append("FIX FIRST")
        for i, r in enumerate(todo, 1):
            out.append("  %d. [%s] %s %s" % (i, r["severity"], r["id"], r["title"]))
        out.append("")
    if not only:
        out.append("MANUAL QUESTIONS (a scan cannot answer these; answer each yes, no or unsure in the go/no-go sheet)")
        for mid, a, q in MANUAL:
            out.append("  %s [%s] %s" % (mid, AREAS[a], q))
    return "\n".join(out) + "\n"

def render_md(root, ctx, results):
    v = verdict(results)
    L = ["# Readiness report", "", "- Folder: `%s`" % os.path.basename(os.path.abspath(root)), "- Stacks: %s" % (", ".join(sorted(ctx.stacks)) or "none found"),
         "- Verdict: **%s**" % v, "- Scan version: %s" % VERSION, ""]
    for area in AREAS:
        rs = [r for r in results if r["area"] == area]
        if not rs: continue
        L += ["## " + area, "", "| ID | Check | Severity | Result | Evidence |", "|---|---|---|---|---|"]
        for r in rs:
            L.append("| %s | %s | %s | %s | %s |" % (r["id"], r["title"], r["severity"], r["status"].upper() if r["status"] != NA else "n/a", r["evidence"].replace("|", "/")))
        L.append("")
    L += ["## Manual questions", "", "| ID | Area | Question | Answer (yes / no / unsure) | Owner |", "|---|---|---|---|---|"]
    for mid, a, q in MANUAL:
        L.append("| %s | %s | %s |  |  |" % (mid, AREAS[a], q))
    return "\n".join(L) + "\n"

def main(argv=None):
    ap = argparse.ArgumentParser(description="Production readiness scan. Reads files only.")
    ap.add_argument("path", nargs="?", default=".")
    ap.add_argument("--json", action="store_true", help="print JSON instead of text")
    ap.add_argument("--markdown", metavar="FILE", help="also write a Markdown report (with the manual questions table)")
    ap.add_argument("--stack", help="comma list to override detection: node,python,java,go")
    ap.add_argument("--only", help="only run one area, e.g. 'security' or 'containers'")
    ap.add_argument("--strict", action="store_true", help="treat GO WITH RISKS as a failure (exit 2)")
    ap.add_argument("--list-checks", action="store_true")
    a = ap.parse_args(argv)
    if a.list_checks:
        for ch in CHECKS: print("%s  %-9s %-24s %s" % (ch["id"], ch["severity"], ch["area"], ch["title"]))
        for mid, ai, q in MANUAL: print("%s  %-9s %-24s %s" % (mid, "manual", AREAS[ai], q))
        print("\n%d scanned + %d manual = %d checks" % (len(CHECKS), len(MANUAL), len(CHECKS) + len(MANUAL)))
        return 0
    if not os.path.isdir(a.path):
        print("not a folder: %s" % a.path, file=sys.stderr)
        return 2
    stacks = set(x.strip() for x in a.stack.split(",")) if a.stack else None
    ctx = Ctx(a.path, stacks)
    results = run_checks(ctx, a.only)
    v = verdict(results)
    if a.markdown:
        with open(a.markdown, "w", encoding="utf-8") as f: f.write(render_md(a.path, ctx, results))
    if a.json:
        print(json.dumps({"version": VERSION, "stacks": sorted(ctx.stacks), "service": ctx.is_service, "database": ctx.uses_db, "verdict": v,
                          "results": results, "manual": [{"id": m, "area": AREAS[i], "question": q} for m, i, q in MANUAL]}, indent=2))
    else:
        sys.stdout.write(render_text(a.path, ctx, results, a.only))
    return {"GO": 0, "GO WITH RISKS": 2 if a.strict else 1, "NO-GO": 2}[v]

if __name__ == "__main__":
    sys.exit(main())
