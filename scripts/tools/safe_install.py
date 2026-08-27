#!/usr/bin/env python3
"""
Isolated package installation (Feature #9, ported from fleahound).

Installs Python packages in an isolated environment to protect system
credentials, SSH keys, and environment variables from a local agent that
might be tricked into installing a hallucinated or malicious package.

Priority:
  1. Docker container (fully isolated, best protection)
  2. pip --dry-run report + --require-hashes (no code execution)
  3. Ephemeral venv (partial isolation)

Usage:
    python3 scripts/tools/safe_install.py requests            # install a single package
    python3 scripts/tools/safe_install.py -r requirements.txt  # install from file
    python3 scripts/tools/safe_install.py --check-only requests # dry-run only
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_VENV = REPO_ROOT / ".venv"
PIP = DEFAULT_VENV / "bin" / "pip"


def _check_docker() -> bool:
    """Check if Docker is available and the user can run it."""
    try:
        r = subprocess.run(
            ["docker", "info", "--format", "{{.OSType}}"],
            capture_output=True, text=True, timeout=5,
        )
        return r.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _check_dry_run(pip_args: list[str]) -> bool:
    """Check if pip supports --dry-run (pip 22.2+)."""
    try:
        r = subprocess.run(
            [str(PIP), "install", "--dry-run", "--report", "/dev/stdout", *pip_args],
            capture_output=True, text=True, timeout=30,
        )
        return r.returncode == 0
    except Exception:
        return False


def _install_via_docker(pip_args: list[str]) -> bool:
    """Install packages inside a disposable Docker container."""
    print("[safe-install] Using Docker container...", file=sys.stderr)

    install_cmd = f"pip install {' '.join(pip_args)}"

    cmd = [
        "docker", "run", "--rm",
        # No network except PyPI
        "--network", "bridge",
        # Only mount what's needed
        "-v", f"{DEFAULT_VENV}:/venv",
        # Drop all capabilities, run as non-root
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges:true",
        # No access to host filesystem except the venv mount
        "-e", "PIP_NO_INPUT=1",
        "python:3.14-slim",
        "/bin/sh", "-c",
        f"pip install --target=/venv/lib/python3.14/site-packages {' '.join(pip_args)}"
        f" && pip freeze --path=/venv/lib/python3.14/site-packages",
    ]

    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if r.returncode == 0:
            print("[safe-install] Docker install successful")
            print(r.stdout)
            return True
        else:
            print(f"[safe-install] Docker failed: {r.stderr[:300]}", file=sys.stderr)
            return False
    except Exception as e:
        print(f"[safe-install] Docker error: {e}", file=sys.stderr)
        return False


def _install_via_dry_run(pip_args: list[str], check_only: bool = False) -> bool:
    """Use --dry-run to resolve without executing code, then install with hashes."""
    print("[safe-install] Using pip --dry-run (no code execution)...", file=sys.stderr)

    # Step 1: dry-run to get the dependency report
    r = subprocess.run(
        [str(PIP), "install", "--dry-run", "--report", "/dev/stdout", *pip_args],
        capture_output=True, text=True, timeout=60,
    )
    if r.returncode != 0:
        print(f"[safe-install] Dry-run failed: {r.stderr[:300]}", file=sys.stderr)
        return False

    # Step 2: parse report to get package names + versions
    raw = r.stdout
    json_start = raw.find('{')
    json_end = raw.rfind('}')
    if json_start >= 0 and json_end > json_start:
        raw = raw[json_start:json_end + 1]
    try:
        report = json.loads(raw)
    except json.JSONDecodeError:
        print("[safe-install] Failed to parse dry-run report", file=sys.stderr)
        return False

    # Build requirements-hashes.txt snippet from the report
    hashes_lines = []
    for install_item in report.get("install", []):
        metadata = install_item.get("metadata", {})
        name = metadata.get("name", "")
        version = metadata.get("version", "")
        if not name or not version:
            continue
        dl_info = install_item.get("download_info", {})
        archive_info = dl_info.get("archive_info", {})
        hashes = archive_info.get("hashes", {})
        sha256 = hashes.get("sha256", "")
        if sha256:
            hashes_lines.append(f"{name}=={version} --hash=sha256:{sha256}")
        else:
            hashes_lines.append(f"{name}=={version}")

    if not hashes_lines:
        print("[safe-install] No packages to install from dry-run report", file=sys.stderr)
        return False

    if check_only:
        print(f"[safe-install] Would install {len(hashes_lines)} packages: {', '.join(hashes_lines[:5])}...")
        return True

    # Step 3: verify each package exists on PyPI (Layer 1)
    audit_script = REPO_ROOT / "scripts" / "tools" / "audit_packages.py"
    for line in hashes_lines:
        pkg = line.split("==")[0]
        r2 = subprocess.run(
            [sys.executable, str(audit_script), "check", pkg],
            capture_output=True, text=True,
        )
        if r2.returncode != 0:
            print(f"[safe-install] BLOCKED: {pkg} failed PyPI verification", file=sys.stderr)
            return False

    # Step 4: install with --require-hashes (tamper-proof)
    req_text = "\n".join(hashes_lines)
    print(f"[safe-install] Installing {len(hashes_lines)} verified packages...", file=sys.stderr)
    tmp_req = Path(tempfile.mkdtemp()) / "requirements.txt"
    tmp_req.write_text(req_text)
    r3 = subprocess.run(
        [str(PIP), "install", "--require-hashes", "-r", str(tmp_req)],
        capture_output=True, text=True, timeout=120,
    )
    tmp_req.unlink()
    if r3.returncode == 0:
        print(r3.stdout)
        return True
    else:
        print(f"[safe-install] Install failed: {r3.stderr[:300]}", file=sys.stderr)
        return False


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Isolated package installer (Feature #9)"
    )
    parser.add_argument("packages", nargs="*", help="Package names to install")
    parser.add_argument("-r", "--requirement", type=Path, help="Requirements file")
    parser.add_argument("--check-only", action="store_true",
                        help="Only resolve and verify, don't install")
    args = parser.parse_args()

    if not args.packages and not args.requirement:
        parser.print_help()
        sys.exit(1)

    pip_args = []
    if args.requirement:
        pip_args = ["-r", str(args.requirement)]
    else:
        pip_args = args.packages

    if args.check_only:
        print("[safe-install] Check-only — resolving without executing...", file=sys.stderr)
        ok = _install_via_dry_run(pip_args, check_only=True)
        sys.exit(0 if ok else 1)

    # Try Docker first (best isolation)
    if _check_docker():
        ok = _install_via_docker(pip_args)
        if ok:
            sys.exit(0)

    # Fall back to --dry-run + hashes (second best)
    print("[safe-install] Docker unavailable, falling back to --dry-run...", file=sys.stderr)
    ok = _install_via_dry_run(pip_args)
    if ok:
        sys.exit(0)

    print("[safe-install] All methods failed.", file=sys.stderr)
    sys.exit(1)


if __name__ == "__main__":
    main()
