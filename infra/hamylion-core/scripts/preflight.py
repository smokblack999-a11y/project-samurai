#!/usr/bin/env python3
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENV_FILE = HERE.parent / ".env"
EXAMPLE = HERE.parent / ".env.example"
REQUIRED = ("HAMYLION_API_KEY", "WS_TOKEN_SECRET", "POSTGRES_PASSWORD")
PLACEHOLDERS = ("replace-with-", "changeme", "change-me", "your-secret", "example")


def parse_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def main() -> int:
    errors = []
    warnings = []
    print("SAMURAI deployment preflight")
    print(f"Python: {sys.version.split()[0]}")

    docker_available = bool(shutil.which("docker"))
    if not docker_available:
        errors.append("Docker CLI is not installed or not on PATH.")
    else:
        probe = subprocess.run(
            ["docker", "compose", "version"],
            capture_output=True, text=True, check=False,
        )
        if probe.returncode:
            errors.append("Docker Compose plugin is unavailable.")
        else:
            print("OK    Docker Compose plugin")

    if not ENV_FILE.is_file():
        errors.append(f"Missing {ENV_FILE}. Copy {EXAMPLE.name} to .env and set unique secrets.")
    else:
        values = parse_env(ENV_FILE)
        secrets = []
        for key in REQUIRED:
            value = values.get(key, "")
            if len(value) < 32 or any(marker in value.lower() for marker in PLACEHOLDERS):
                errors.append(f"{key} must be a unique random secret of at least 32 characters.")
            secrets.append(value)
        if len(set(secrets)) != len(secrets):
            errors.append("Required secrets must be distinct.")
        else:
            print("OK    required secrets present (values hidden)")
        if ENV_FILE.stat().st_mode & 0o077:
            warnings.append(".env permissions are broader than owner-only; run chmod 600 .env.")

        if docker_available and not errors:
            config = subprocess.run(
                ["docker", "compose", "--env-file", ".env", "-f", "docker-compose.yml", "config", "--quiet"],
                cwd=HERE.parent, capture_output=True, text=True, check=False,
            )
            if config.returncode:
                errors.append("Docker Compose configuration is invalid; inspect the config error (secrets are not printed by this script).")
            else:
                print("OK    Docker Compose configuration")

    if shutil.disk_usage(HERE).free < 2 * 1024**3:
        warnings.append("Less than 2 GiB free disk space; image builds and database growth may fail.")

    for item in errors:
        print("BLOCKED", item)
    for item in warnings:
        print("WARN  ", item)
    if not errors:
        print("PASS  preflight checks passed")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
