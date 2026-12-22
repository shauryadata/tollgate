"""Read this project's API key from .env without ever showing it.

Claude Code bills ANTHROPIC_API_KEY to the API account when that name is set, so this project uses its
own name and refuses to run if the other one is present.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from tollgate.paths import ROOT

ENV_FILE = ROOT / ".env"
KEY_NAME = "TOLLGATE_ANTHROPIC_API_KEY"
FORBIDDEN_NAME = "ANTHROPIC_API_KEY"


class KeyProblem(RuntimeError):
    """The key is missing, or a name that this project must not use is set."""


class Secret:
    """Holds the key. Printing, formatting, or logging it shows only a mask."""

    __slots__ = ("_value",)

    def __init__(self, value: str):
        self._value = value

    def reveal(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return "Secret(hidden)"

    __str__ = __repr__

    def __reduce__(self):
        raise TypeError("a Secret is never written anywhere")


def _env_file_values(file: Path) -> dict[str, str]:
    values = {}
    for line in file.read_text().splitlines() if file.exists() else []:
        name, sep, value = line.strip().removeprefix("export ").partition("=")
        if sep and not name.startswith("#"):
            values[name.strip()] = value.strip().strip("'\"")
    return values


def refuse_shared_key(env_file: Path = ENV_FILE, environ: Mapping[str, str] = os.environ) -> None:
    where = [place for place, names in (("the environment", environ), (".env", _env_file_values(env_file)))
             if names.get(FORBIDDEN_NAME)]
    if where:
        raise KeyProblem(f"{FORBIDDEN_NAME} is set in {' and '.join(where)}. Claude Code would bill that key instead "
                         f"of the subscription. Remove it. This project reads {KEY_NAME} from .env.")


def key_present(env_file: Path = ENV_FILE) -> bool:
    return bool(_env_file_values(env_file).get(KEY_NAME))


def load_key(env_file: Path = ENV_FILE, environ: Mapping[str, str] = os.environ) -> Secret:
    refuse_shared_key(env_file, environ)
    value = _env_file_values(env_file).get(KEY_NAME)
    if not value:
        raise KeyProblem(f"{KEY_NAME} is missing from {env_file.name}")
    return Secret(value)
