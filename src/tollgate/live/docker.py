"""Find Docker. Docker Desktop does not always put its command on PATH."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

PLACES = (Path.home() / ".docker/bin/docker", Path("/Applications/Docker.app/Contents/Resources/bin/docker"))


def docker_command() -> str | None:
    return shutil.which("docker") or next((str(p) for p in PLACES if p.exists()), None)


def docker_version(timeout: float = 20) -> str | None:
    """The server's version, or None if Docker is not installed or not running."""
    command = docker_command()
    if command is None:
        return None
    try:
        done = subprocess.run([command, "version", "--format", "{{.Server.Version}}"], capture_output=True, text=True,
                              timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.strip() or None if done.returncode == 0 else None
