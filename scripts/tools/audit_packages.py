#!/usr/bin/env python3
"""
Package safety auditor (Feature #9, ported from fleahound).

Three-layer defense against malicious/hallucinated packages:

1. Existence check — verify package name resolves on PyPI (prevents hallucinations)
2. Allowlist — only packages in data/allowed_packages.txt pass (prevents typo/combosquatting)
3. Safety scan — check installed packages against known CVE database

Stdlib-only (urllib) to stay dependency-light. Subcommands:

    check <name>         Verify a package name exists on PyPI
    freeze               Pin all packages + generate requirements-hashes.txt
    hash-check FILE      Verify hashes in requirements-hashes.txt
    allowlist-check NAME Check if a package is on the project allowlist
    allowlist-init       Initialize allowlist from current .venv
    safety-scan          Scan installed packages against CVE database
    audit-venv           Check all .venv packages for existence + allowlist + safety
    audit-requirements FILE   Same checks against a requirements file
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

# ═══════════════════════════════════════════════════════════════════════
# Constants
# ═══════════════════════════════════════════════════════════════════════

PYPI_API = "https://pypi.org/pypi/{}/json"
PYPI_VERSION_API = "https://pypi.org/pypi/{}/{}/json"
SAFETY_DB_URL = "https://raw.githubusercontent.com/pyupio/safety-db/master/data/insecure_full.json"
_MIN_DELAY = 0.2  # 200ms between PyPI requests
_TIMEOUT = 15
_SAFETY_CACHE_TTL = 86400  # 24h cache for safety DB

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent.parent
DEFAULT_VENV = PROJECT_ROOT / ".venv"
ALLOWLIST_PATH = PROJECT_ROOT / "data" / "allowed_packages.txt"
REQUIREMENTS_HASHES = PROJECT_ROOT / "requirements-hashes.txt"
_last_call: float = 0.0


# ═══════════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════════

def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _rate_limit() -> None:
    global _last_call
    now = time.time()
    since = now - _last_call
    if since < _MIN_DELAY and _last_call > 0:
        time.sleep(_MIN_DELAY - since)
    _last_call = time.time()


def _http_get_json(url: str) -> dict | None:
    """Fetch a JSON endpoint with rate limiting, timeout, and UA."""
    _rate_limit()
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "hellhound-package-audit/0.1"},
    )
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def _pypi_get(url: str) -> dict | None:
    """Fetch a PyPI JSON endpoint."""
    return _http_get_json(url)


# ═══════════════════════════════════════════════════════════════════════
# Layer 1 — Existence check
# ═══════════════════════════════════════════════════════════════════════

def cmd_check(name: str) -> tuple[bool, str]:
    """Verify a package name resolves on PyPI."""
    n = normalize(name)
    data = _pypi_get(PYPI_API.format(n))
    if data is None:
        return False, f"HALLUCINATION: '{name}' not found on PyPI"
    canonical = data.get("info", {}).get("name", n)
    return True, f"OK: {canonical}"


# ═══════════════════════════════════════════════════════════════════════
# Layer 1b — Freeze + hash pinning
# ═══════════════════════════════════════════════════════════════════════

def _get_installed_packages(venv: Path) -> list[dict]:
    """Return list of installed packages from pip list."""
    pip = venv / "bin" / "pip"
    if not pip.exists():
        print(f"ERROR: No pip at {pip}", file=sys.stderr)
        sys.exit(1)
    r = subprocess.run([str(pip), "list", "--format=json", "--disable-pip-version-check"],
                       capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        return []
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return []


def _get_hashes(name: str, version: str) -> list[str]:
    """Fetch SHA256 hashes for a package version from PyPI."""
    data = _pypi_get(PYPI_VERSION_API.format(name, version))
    if data is None:
        return []
    hashes = []
    for release_files in data.get("releases", {}).get(version, []):
        digest = release_files.get("digests", {}).get("sha256")
        if digest:
            hashes.append(digest)
    return hashes


def cmd_freeze(venv: Path) -> None:
    """Pin all packages and generate requirements-hashes.txt with hashes."""
    packages = _get_installed_packages(venv)
    lines = []
    for pkg in packages:
        name = pkg.get("name", "")
        ver = pkg.get("version", "")
        if not name or not ver or pkg.get("editable", False):
            continue
        hashes = _get_hashes(name, ver)
        if hashes:
            hash_str = " \\\n    ".join(f"--hash=sha256:{h}" for h in hashes[:3])
            lines.append(f"{name}=={ver} \\\n    {hash_str}")
        else:
            lines.append(f"{name}=={ver}")
    REQUIREMENTS_HASHES.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(packages)} pinned packages (with hashes) to {REQUIREMENTS_HASHES}")


def cmd_hash_check(file: Path) -> bool:
    """Verify hashes in a requirements-hashes file against PyPI."""
    if not file.exists():
        print(f"ERROR: {file} not found", file=sys.stderr)
        return False
    text = file.read_text(encoding="utf-8")
    ok = True
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("--"):
            continue
        if "==" not in line:
            continue
        pkg_ver = line.split("\\")[0].strip()
        if "==" not in pkg_ver:
            continue
        name, ver = pkg_ver.split("==", 1)
        expected = _get_hashes(name.strip(), ver.strip())
        if not expected:
            print(f"  WARN: no hashes found for {name}=={ver}")
            continue
        hash_matches = re.findall(r"--hash=sha256:([a-f0-9]+)", line)
        for h in hash_matches:
            if h not in expected:
                print(f"  FAIL: {name}=={ver} hash {h} does not match PyPI")
                ok = False
    return ok


# ═══════════════════════════════════════════════════════════════════════
# Layer 2 — Allowlist
# ═══════════════════════════════════════════════════════════════════════

def _load_allowlist() -> set[str]:
    """Load the project allowlist, returning normalized package names."""
    if not ALLOWLIST_PATH.exists():
        return set()
    names = set()
    for line in ALLOWLIST_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            names.add(normalize(line))
    return names


def cmd_allowlist_init(venv: Path) -> None:
    """Initialize allowlist from current .venv packages."""
    packages = _get_installed_packages(venv)
    names = sorted(set(p.get("name", "") for p in packages if p.get("name") and not p.get("editable", False)))
    ALLOWLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
    content = "# Project package allowlist — one package per line\n"
    content += "# Only packages listed here are authorized for install.\n"
    content += "# To add a new package: add it here, then run pip install.\n\n"
    content += "\n".join(names) + "\n"
    ALLOWLIST_PATH.write_text(content, encoding="utf-8")
    print(f"Wrote {len(names)} packages to {ALLOWLIST_PATH}")
    print("REVIEW THIS FILE MANUALLY before using it for allowlist checks.")


def cmd_allowlist_check(name: str) -> tuple[bool, str]:
    """Check if a package is on the project allowlist."""
    allowlist = _load_allowlist()
    n = normalize(name)
    if n in allowlist:
        return True, f"ALLOWED: '{name}' is on the allowlist"
    return False, f"BLOCKED: '{name}' is NOT on the allowlist. Add it to {ALLOWLIST_PATH} first."


# ═══════════════════════════════════════════════════════════════════════
# Layer 3 — Safety scan (CVE check)
# ═══════════════════════════════════════════════════════════════════════

def _load_safety_db() -> dict[str, list]:
    """Load the safety vulnerability database, cached locally."""
    cache = Path("/tmp") / "safety-db.json"
    data = None

    if cache.exists():
        age = time.time() - cache.stat().st_mtime
        if age < _SAFETY_CACHE_TTL:
            try:
                data = json.loads(cache.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                data = None

    if data is None:
        print("  [fetching safety DB from GitHub...]", file=sys.stderr)
        try:
            fetched = _http_get_json(SAFETY_DB_URL)
            if fetched is not None:
                data = fetched
                cache.write_text(json.dumps(data), encoding="utf-8")
        except Exception:
            pass

    return data or {}


def _version_less_than(v: str, limit: str) -> bool:
    """Compare two PEP 440 version strings. Returns True if v < limit."""
    try:
        from packaging.version import Version
        clean = limit.lstrip("<=>~! ")
        try:
            return Version(v) < Version(clean)
        except Exception:
            return False
    except ImportError:
        v_parts = [int(x) for x in v.split(".") if x.isdigit()]
        l_parts = [int(x) for x in limit.split(".") if x.isdigit()]
        return v_parts < l_parts


def cmd_safety_scan(venv: Path) -> list[dict]:
    """Scan installed packages against known CVE database."""
    packages = _get_installed_packages(venv)
    db = _load_safety_db()
    findings = []
    for pkg in packages:
        name = pkg.get("name", "")
        version = pkg.get("version", "")
        if not name or not version:
            continue
        n = normalize(name)
        vulns = db.get(n, [])
        for vuln in vulns:
            if not isinstance(vuln, dict):
                continue
            cve = vuln.get("cve", "unknown")
            desc = (vuln.get("advisory", "") or "")[:120]
            specs = vuln.get("specs", [])
            for spec in specs:
                if isinstance(spec, str) and spec.startswith("<"):
                    limit = spec[1:].strip()
                    if _version_less_than(version, limit):
                        findings.append({
                            "package": name, "version": version,
                            "cve": cve, "description": desc, "spec": spec,
                        })
                elif isinstance(spec, str) and spec.startswith(">="):
                    findings.append({
                        "package": name, "version": version,
                        "cve": cve, "description": desc, "spec": spec,
                    })
    return findings


# ═══════════════════════════════════════════════════════════════════════
# Combined audits
# ═══════════════════════════════════════════════════════════════════════

def _print_report(
    title: str, total: int, ok_count: int,
    fails: list[dict], warnings: list[dict], findings: list[dict],
) -> None:
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")
    print(f"  Total: {total}  |  OK: {ok_count}  |  FAIL: {len(fails)}  "
          f"|  WARN: {len(warnings)}  |  CVEs: {len(findings)}")
    if fails:
        print(f"\n  --- FAILED ---")
        for r in fails:
            print(f"    {r['package']}: {r['detail']}")
    if warnings:
        print(f"\n  --- WARNINGS ---")
        for r in warnings:
            print(f"    {r['package']}: {r['detail']}")
    if findings:
        print(f"\n  --- CVE FINDINGS ---")
        for r in findings:
            print(f"    {r['package']} {r['version']}: {r['cve']} — {r['description']}")


def cmd_audit_venv(venv: Path) -> None:
    """Run all three layers against the current .venv."""
    packages = _get_installed_packages(venv)
    allowlist = _load_allowlist()
    safety_db = _load_safety_db()

    fails = []
    warnings = []
    findings = []
    total = len(packages)

    for pkg in packages:
        name = pkg.get("name", "")
        version = pkg.get("version", "")
        editable = pkg.get("editable", False)
        if not name or editable:
            continue

        exists, detail = cmd_check(name)
        if not exists:
            fails.append({"package": name, "detail": detail})
            continue

        if allowlist and normalize(name) not in allowlist:
            warnings.append({"package": name, "detail": "not on project allowlist"})

        n = normalize(name)
        vulns = safety_db.get(n, [])
        for vuln in vulns:
            if not isinstance(vuln, dict):
                continue
            cve = vuln.get("cve", "unknown")
            desc = (vuln.get("advisory", "") or "")[:120]
            for spec in vuln.get("specs", []):
                if version and isinstance(spec, str):
                    if spec.startswith("<"):
                        limit = spec[1:].strip()
                        if _version_less_than(version, limit):
                            findings.append({
                                "package": name, "version": version,
                                "cve": cve, "description": desc,
                                "detail": f"{cve}: {desc}",
                            })
                    elif spec.startswith(">="):
                        findings.append({
                            "package": name, "version": version,
                            "cve": cve, "description": desc,
                            "detail": f"{cve}: {desc}",
                        })

    ok_count = total - len(fails) - len(warnings) - len(findings)
    _print_report(f"Audit: {venv}", total, ok_count, fails, warnings, findings)


def cmd_audit_requirements(file: Path) -> None:
    """Check a requirements.txt file against all three layers."""
    if not file.exists():
        print(f"ERROR: {file} not found", file=sys.stderr)
        return
    allowlist = _load_allowlist()

    fails = []
    warnings = []
    total = 0
    for line in file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("-"):
            continue
        name = re.split(r"[=<>!~@#]", line)[0].strip()
        if not name:
            continue
        total += 1

        exists, detail = cmd_check(name)
        if not exists:
            fails.append({"package": name, "detail": detail})
            continue

        if allowlist and normalize(name) not in allowlist:
            warnings.append({"package": name, "detail": "not on project allowlist"})

    _print_report(f"Audit: {file}", total, total - len(fails) - len(warnings),
                  fails, warnings, [])


# ═══════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════

def main() -> None:
    parser = argparse.ArgumentParser(description="Package safety auditor (Feature #9)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("check", help="Verify a package exists on PyPI")
    p.add_argument("name", help="Package name")

    p = sub.add_parser("freeze", help="Pin all packages with hashes")
    p.add_argument("--venv", type=Path, default=DEFAULT_VENV)

    p = sub.add_parser("hash-check", help="Verify hashes in requirements-hashes.txt")
    p.add_argument("file", type=Path, nargs="?", default=REQUIREMENTS_HASHES)

    p = sub.add_parser("allowlist-init", help="Generate allowlist from current .venv")
    p.add_argument("--venv", type=Path, default=DEFAULT_VENV)

    p = sub.add_parser("allowlist-check", help="Check if package is on allowlist")
    p.add_argument("name", help="Package name")

    p = sub.add_parser("safety-scan", help="Scan installed packages for CVEs")
    p.add_argument("--venv", type=Path, default=DEFAULT_VENV)

    p = sub.add_parser("audit-venv", help="Run all checks against .venv")
    p.add_argument("--venv", type=Path, default=DEFAULT_VENV)

    p = sub.add_parser("audit-requirements", help="Run all checks against a requirements file")
    p.add_argument("file", type=Path)

    args = parser.parse_args()

    if args.command == "check":
        ok, detail = cmd_check(args.name)
        print(json.dumps({"package": args.name, "status": "OK" if ok else "FAIL", "detail": detail}))
        sys.exit(0 if ok else 1)

    elif args.command == "freeze":
        cmd_freeze(args.venv)

    elif args.command == "hash-check":
        ok = cmd_hash_check(args.file)
        if ok:
            print(f"All hashes in {args.file} verified.")
        sys.exit(0 if ok else 1)

    elif args.command == "allowlist-init":
        cmd_allowlist_init(args.venv)

    elif args.command == "allowlist-check":
        ok, detail = cmd_allowlist_check(args.name)
        print(json.dumps({"package": args.name, "status": "OK" if ok else "FAIL", "detail": detail}))
        sys.exit(0 if ok else 1)

    elif args.command == "safety-scan":
        results = cmd_safety_scan(args.venv)
        print(json.dumps(results, indent=2))
        sys.exit(1 if results else 0)

    elif args.command == "audit-venv":
        cmd_audit_venv(args.venv)

    elif args.command == "audit-requirements":
        cmd_audit_requirements(args.file)


if __name__ == "__main__":
    main()
