import re
from dataclasses import dataclass, field

from diff_parser import FileChange

HIGH, MEDIUM, LOW = "high", "medium", "low"
_RANK = {HIGH: 2, MEDIUM: 1, LOW: 0}
_BASE_SCORE = {HIGH: 10.0, MEDIUM: 3.0, LOW: 0.5}


def _rule(pattern: str, level: str, area: str, reason: str):
    return re.compile(pattern, re.IGNORECASE), level, area, reason


# First match wins. Order matters: LOW rules first, then HIGH, then MEDIUM.
RULES = [
    # --- LOW: docs, tests, assets, generated files ---
    _rule(r"\.env\.(example|sample|template)$", LOW, "docs", "env template"),
    _rule(
        r"(^|/)(tests?|__tests__|spec)/|(^|/)test_[^/]*\.py$|_test\.(py|go)$|\.(test|spec)\.[jt]sx?$",
        LOW, "tests", "test code",
    ),
    _rule(
        r"(^|/)(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|poetry\.lock|Pipfile\.lock|Cargo\.lock|uv\.lock)$",
        LOW, "dependencies", "generated lockfile",
    ),
    _rule(r"\.(md|rst|adoc)$|(^|/)docs?/|(^|/)(LICENSE|CHANGELOG)[^/]*$", LOW, "docs", "documentation"),
    _rule(r"\.(png|jpe?g|gif|svg|ico|webp|woff2?|ttf|eot|mp4)$", LOW, "assets", "static asset"),
    _rule(r"\.(css|scss|sass|less)$", LOW, "styles", "stylesheet"),
    _rule(r"(^|/)\.gitignore$", LOW, "misc", "gitignore"),
    # --- HIGH: critical config, infra, data layer, auth, core utilities ---
    _rule(r"(^|/)\.env(\.[^/]+)?$", HIGH, "configuration", "environment/secrets file"),
    _rule(r"(^|/)Dockerfile[^/]*$|(^|/)docker-compose[^/]*\.ya?ml$", HIGH, "infrastructure", "container configuration"),
    _rule(r"^\.github/workflows/|(^|/)(Jenkinsfile|\.gitlab-ci\.yml)$", HIGH, "CI/CD", "CI/CD pipeline"),
    _rule(r"(^|/)(terraform|k8s|kubernetes|helm|infra)/|\.tf$", HIGH, "infrastructure", "infrastructure as code"),
    _rule(r"(^|/)(settings|config|configuration)(/|\.(py|json|ya?ml|toml|ini|cfg)$)", HIGH, "configuration", "application configuration"),
    _rule(r"(^|/)(migrations?|alembic)/|\.sql$", HIGH, "database", "database migration / SQL"),
    _rule(r"(^|/)(database|db)(/|\.py$)", HIGH, "database", "database layer"),
    _rule(r"(^|/)(models?|schemas?)(/|\.py$)", HIGH, "data model", "core schema / models"),
    _rule(r"(^|/)(auth\w*|security|permissions?|crypto\w*)(/|\.[a-z]+$)", HIGH, "auth/security", "auth / security code"),
    _rule(r"\.(pem|key|crt|p12|pfx)$", HIGH, "auth/security", "key material"),
    _rule(r"(^|/)(core|utils?|common|helpers?|lib)(/|\.[a-z]+$)", HIGH, "core utilities", "high-dependency core utility"),
    # --- MEDIUM: named ---
    _rule(
        r"(^|/)(requirements[^/]*\.txt|pyproject\.toml|Pipfile|package\.json|go\.mod|Cargo\.toml|pom\.xml|build\.gradle)$",
        MEDIUM, "dependencies", "dependency manifest",
    ),
    _rule(r"\.(ya?ml|toml|ini|cfg|json)$", MEDIUM, "configuration", "config file"),
]

BACKEND_EXT = {"py", "go", "java", "rb", "rs", "php", "cs", "kt", "scala", "c", "cpp", "h"}
FRONTEND_EXT = {"js", "jsx", "ts", "tsx", "vue", "svelte", "html"}

# Risky patterns in *added* lines
SUSPICIOUS = [
    (re.compile(r"\b(eval|exec)\s*\("), "dynamic code execution"),
    (re.compile(r"subprocess\.|os\.system\(|shell\s*=\s*True"), "shell execution"),
    (re.compile(r"(password|passwd|secret|api[_-]?key|token)\s*[:=]\s*['\"][^'\"]{6,}['\"]", re.I), "possible hardcoded secret"),
    (re.compile(r"verify\s*=\s*False"), "TLS verification disabled"),
    (re.compile(r"\b(DROP|TRUNCATE)\s+(TABLE|DATABASE)\b", re.I), "destructive SQL"),
    (re.compile(r"BEGIN (RSA |OPENSSH |EC )?PRIVATE KEY"), "private key committed"),
]


@dataclass
class FileRisk:
    change: FileChange
    level: str
    area: str
    reason: str
    score: float
    flags: list[tuple[int, str]] = field(default_factory=list)  # (line, description)

    @property
    def path(self) -> str:
        return self.change.path


@dataclass
class PRRisk:
    level: str
    score: float
    files: list[FileRisk]

    @property
    def additions(self) -> int:
        return sum(f.change.additions for f in self.files)

    @property
    def deletions(self) -> int:
        return sum(f.change.deletions for f in self.files)

    @property
    def flags(self) -> list[tuple[str, int, str]]:
        return [(f.path, ln, desc) for f in self.files for ln, desc in f.flags]


def classify(change: FileChange) -> tuple[str, str, str]:
    for rx, level, area, reason in RULES:
        if rx.search(change.path):
            return level, area, reason
    if change.binary:
        return LOW, "assets", "binary file"
    name = change.path.rsplit("/", 1)[-1]
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext in BACKEND_EXT:
        return MEDIUM, "backend", "application code"
    if ext in FRONTEND_EXT:
        return MEDIUM, "frontend", "application code"
    return MEDIUM, "other", "source file"


def assess_file(change: FileChange) -> FileRisk:
    level, area, reason = classify(change)

    flags: list[tuple[int, str]] = []
    if level != LOW and change.status != "deleted":
        seen: set[str] = set()
        for ln, text in change.added_content:
            for rx, desc in SUSPICIOUS:
                if desc not in seen and rx.search(text):
                    seen.add(desc)
                    flags.append((ln, desc))

    score = _BASE_SCORE[level] + min(change.churn / 40, 5)
    return FileRisk(change, level, area, reason, round(score, 1), flags)


def assess_pr(changes: list[FileChange]) -> PRRisk:
    files = sorted(
        (assess_file(c) for c in changes),
        key=lambda f: (-_RANK[f.level], -f.score, f.path),
    )
    flag_points = min(sum(len(f.flags) for f in files) * 3, 12)
    score = round(sum(f.score for f in files) + flag_points, 1)

    if any(f.level == HIGH for f in files) or score >= 30:
        level = HIGH
    elif score >= 8 or flag_points:
        level = MEDIUM
    else:
        level = LOW
    return PRRisk(level=level, score=score, files=files)
