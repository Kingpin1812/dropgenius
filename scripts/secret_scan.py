"""Look for secrets committed by mistake (Phase 11b). Read-only; prints file:line only,
never the matched value.

Run from the project folder:  backend\\.venv\\Scripts\\python.exe scripts\\secret_scan.py

Scans the files git tracks. Test folders hold fake keys on purpose and are skipped; a line
can opt out with the comment `secret-scan: ignore`. Exit code 1 when something is found.
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path

PATTERNS = {
    "DropShop API key": re.compile(r"\bdsk_[A-Za-z0-9_-]{24,}"),
    "Langfuse secret key": re.compile(r"\bsk-lf-[0-9a-f-]{20,}"),
    "OpenAI / Anthropic style key": re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{32,}"),
    "AWS access key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "Google API key": re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    "Telegram bot token": re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b"),
    "Private key block": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    # Templates ({...}) and known placeholders (the CI test database's throwaway password,
    # .env.example values) are not secrets.
    "Password in a URL": re.compile(
        r"\b[a-z][a-z0-9+.-]*://[^\s:/@{]+:(?!\{|\$\{|<|ci-only-|change-me|password@)[^\s@/{]{6,}@"
    ),
}
SKIP_PARTS = {"tests", "test", "evals", "node_modules", ".venv"}
SKIP_PREFIXES = ("docs/superpowers/",)  # implementation plans quote fake example keys
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".webp", ".lock", ".dump", ".pdf"}
ALLOWED_ENV_FILES = {".env.example"}  # placeholders only


def is_forbidden(name: str) -> bool:
    """`.env` and its variants (.env.local, .env.production, ...) must never be tracked."""
    return (name == ".env" or name.startswith(".env.")) and name not in ALLOWED_ENV_FILES


def tracked_files(root: Path) -> list[Path]:
    git = shutil.which("git")
    if git is None:
        raise SystemExit("git is not installed or not on PATH")
    # Fixed arguments, no user input: S603 does not apply.
    out = subprocess.run(  # noqa: S603
        [git, "ls-files"], cwd=root, capture_output=True, text=True, check=True
    ).stdout
    return [root / line for line in out.splitlines() if line]


def scan(root: Path) -> list[str]:
    findings: list[str] = []
    for path in tracked_files(root):
        rel = path.relative_to(root)
        if is_forbidden(rel.name):
            findings.append(f"{rel}: this file must never be committed")
            continue
        if SKIP_PARTS & set(rel.parts) or rel.suffix.lower() in SKIP_SUFFIXES:
            continue
        if rel.as_posix().startswith(SKIP_PREFIXES):
            continue
        if rel.name.endswith((".test.ts", ".test.tsx", "package-lock.json")):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for number, line in enumerate(text.splitlines(), start=1):
            if "secret-scan: ignore" in line:
                continue
            for name, pattern in PATTERNS.items():
                if pattern.search(line):
                    findings.append(f"{rel}:{number}: possible {name}")
    return findings


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    findings = scan(root)
    for f in findings:
        print(f)
    print(f"Secret scan: {'nothing found' if not findings else f'{len(findings)} finding(s)'}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
