"""Load a pandas pickle without letting it run arbitrary code.

A pickle is a small program for a stack machine. It can import any Python function
and call it, so loading an untrusted pickle with `pickle.load` can run anything,
for example `os.system`. Two guards:

1. `scan_globals` reads the opcodes and lists every import the file would make,
   without executing any of them. Anything outside the allowlist stops the load.
2. `RestrictedUnpickler` checks every import again while loading.

The allowlist is the exact set of names the RouterBench file uses: pandas and numpy
classes, the reconstruction helpers pandas and numpy register for pickling, and
`builtins.slice`. A whole-module allowlist would be too loose, because pandas and
numpy also contain functions such as `pandas.read_pickle` and `numpy.load`.
"""

from __future__ import annotations

import io
import pickle
import pickletools
from pathlib import Path

from pandas.compat import pickle_compat

# Every global referenced by routerbench_0shot.pkl (sha256 ba4f77f1...65d36d),
# found with scan_globals before the file was ever loaded.
ALLOWED_GLOBALS: frozenset[tuple[str, str]] = frozenset({
    ("builtins", "slice"),
    ("numpy", "dtype"),
    ("numpy", "ndarray"),
    ("numpy.core.multiarray", "_reconstruct"),
    ("numpy.core.numeric", "_frombuffer"),
    ("pandas._libs.internals", "_unpickle_block"),
    ("pandas.core.frame", "DataFrame"),
    ("pandas.core.indexes.base", "Index"),
    ("pandas.core.indexes.base", "_new_Index"),
    ("pandas.core.indexes.range", "RangeIndex"),
    ("pandas.core.internals.managers", "BlockManager"),
})

_STRING_OPS = {"SHORT_BINUNICODE", "BINUNICODE", "BINUNICODE8", "UNICODE",
               "STRING", "BINSTRING", "SHORT_BINSTRING"}
_GET_OPS = {"GET", "BINGET", "LONG_BINGET"}
_PUT_OPS = {"PUT", "BINPUT", "LONG_BINPUT"}
_NO_STACK_EFFECT = {"FRAME", "PROTO", "STOP", "MEMOIZE"} | _PUT_OPS
UNKNOWN = ("<unknown>", "<unknown>")


def _as_bytes(source: bytes | str | Path) -> bytes:
    return source if isinstance(source, bytes) else Path(source).read_bytes()


def scan_globals(source: bytes | str | Path) -> set[tuple[str, str]]:
    """Return every (module, name) the pickle would import, reading opcodes only.

    STACK_GLOBAL takes its two names from the stack, so the scan tracks string pushes
    and the memo. If a name cannot be resolved it reports UNKNOWN, which no allowlist
    contains, so the loader fails closed.
    """
    found: set[tuple[str, str]] = set()
    memo: dict[int, object] = {}
    recent: list[object] = []
    for op, arg, _pos in pickletools.genops(io.BytesIO(_as_bytes(source))):
        name = op.name
        if name in ("GLOBAL", "INST"):
            module, attr = str(arg).split(" ", 1)
            found.add((module, attr))
            recent.append(None)
        elif name == "STACK_GLOBAL":
            pair = tuple(recent[-2:])
            ok = len(pair) == 2 and all(isinstance(v, str) for v in pair)
            found.add(pair if ok else UNKNOWN)  # type: ignore[arg-type]
            recent.append(None)
        elif name in ("EXT1", "EXT2", "EXT4"):
            found.add(("<copyreg extension>", str(arg)))
            recent.append(None)
        elif name in _STRING_OPS:
            recent.append(arg)
        elif name in _GET_OPS:
            recent.append(memo.get(arg))
        elif name == "MEMOIZE":
            memo[len(memo)] = recent[-1] if recent else None
        elif name in _PUT_OPS:
            memo[arg] = recent[-1] if recent else None
        elif name not in _NO_STACK_EFFECT:
            recent.append(None)
        if len(recent) > 64:
            del recent[:-8]
    return found


class RestrictedUnpickler(pickle_compat.Unpickler):
    """pandas' compatibility unpickler with an exact import allowlist."""

    def __init__(self, file, allowed: frozenset[tuple[str, str]] = ALLOWED_GLOBALS):
        super().__init__(file)
        self.allowed = allowed

    def find_class(self, module: str, name: str):
        if (module, name) not in self.allowed:
            raise pickle.UnpicklingError(f"blocked global {module}.{name}")
        return super().find_class(module, name)


def safe_load(source: bytes | str | Path, allowed: frozenset[tuple[str, str]] = ALLOWED_GLOBALS):
    """Scan first, then load with the restricted unpickler."""
    data = _as_bytes(source)
    blocked = scan_globals(data) - allowed
    if blocked:
        names = ", ".join(f"{m}.{n}" for m, n in sorted(blocked))
        raise pickle.UnpicklingError(f"pickle references names outside the allowlist: {names}")
    return RestrictedUnpickler(io.BytesIO(data), allowed).load()
