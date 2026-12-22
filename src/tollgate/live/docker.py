"""Find Docker. Docker Desktop does not always put its commands on PATH."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

PLACES = (Path.home() / ".docker/bin/docker", Path("/Applications/Docker.app/Contents/Resources/bin/docker"))


def docker_command() -> str | None:
    return shutil.which("docker") or next((str(p) for p in PLACES if p.exists()), None)


def docker(*args: str, timeout: float | None = None, check: bool = True) -> subprocess.CompletedProcess:
    """Run one docker command. Its own folder goes on PATH, because docker calls a helper that lives there."""
    command = docker_command()
    if command is None:
        raise FileNotFoundError("Docker is not installed")
    env = {**os.environ, "PATH": f"{Path(command).parent}{os.pathsep}{os.environ.get('PATH', '')}"}
    return subprocess.run([command, *args], capture_output=True, text=True, timeout=timeout, check=check, env=env)


def docker_version(timeout: float = 20) -> str | None:
    """The server's version, or None if Docker is not installed or not running."""
    try:
        done = docker("version", "--format", "{{.Server.Version}}", timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.strip() or None if done.returncode == 0 else None
