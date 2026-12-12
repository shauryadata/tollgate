import os
import pickle

import numpy as np
import pandas as pd
import pytest

from tollgate.data.safe_pickle import ALLOWED_GLOBALS, RestrictedUnpickler, safe_load, scan_globals


def _os_system_pickle(marker) -> bytes:
    # Protocol 0 by hand: import os.system, build an argument tuple, call it.
    return b"cos\nsystem\n(S'touch " + str(marker).encode() + b"'\ntR."


class _Evil:
    def __init__(self, marker):
        self.marker = str(marker)

    def __reduce__(self):
        return (os.system, ("touch " + self.marker,))


def test_rejects_os_system_without_running_it(tmp_path):
    marker = tmp_path / "pwned"
    payload = _os_system_pickle(marker)
    assert ("os", "system") in scan_globals(payload)
    with pytest.raises(pickle.UnpicklingError, match="os.system"):
        safe_load(payload)
    assert not marker.exists()


def test_rejects_reduce_payload_from_pickle_dumps(tmp_path):
    marker = tmp_path / "pwned2"
    payload = pickle.dumps(_Evil(marker), protocol=4)
    found = scan_globals(payload)
    assert any(name == "system" for _, name in found)
    with pytest.raises(pickle.UnpicklingError):
        safe_load(payload)
    assert not marker.exists()


def test_unpickler_blocks_even_without_the_scan(tmp_path):
    import io

    marker = tmp_path / "pwned3"
    with pytest.raises(pickle.UnpicklingError, match="blocked global os.system"):
        RestrictedUnpickler(io.BytesIO(_os_system_pickle(marker))).load()
    assert not marker.exists()


@pytest.mark.parametrize("module,name", [
    ("pandas.io.pickle", "read_pickle"),
    ("numpy", "load"),
    ("builtins", "eval"),
    ("subprocess", "Popen"),
])
def test_rejects_dangerous_functions_inside_allowed_packages(module, name):
    payload = f"c{module}\n{name}\n(S'x'\ntR.".encode()
    assert (module, name) in scan_globals(payload)
    with pytest.raises(pickle.UnpicklingError):
        safe_load(payload)


def test_allowlist_has_no_dangerous_names():
    modules = {m for m, _ in ALLOWED_GLOBALS}
    assert modules <= {"builtins", "numpy", "numpy.core.multiarray", "numpy.core.numeric",
                       "pandas._libs.internals", "pandas.core.frame", "pandas.core.indexes.base",
                       "pandas.core.indexes.range", "pandas.core.internals.managers"}
    assert ("builtins", "slice") in ALLOWED_GLOBALS
    assert not {n for _, n in ALLOWED_GLOBALS} & {"eval", "exec", "system", "read_pickle", "load", "getattr"}


def test_scan_resolves_memoized_names():
    # The same class twice: protocol 4 memoizes the module and name strings.
    payload = pickle.dumps([np.dtype("float64"), np.dtype("int64")], protocol=4)
    assert ("numpy", "dtype") in scan_globals(payload)


def test_round_trip_with_file_specific_allowlist():
    df = pd.DataFrame({"a": [1.0, 2.0], "b": ["x", "y"]})
    payload = pickle.dumps(df, protocol=4)
    allowed = frozenset(scan_globals(payload))
    out = safe_load(payload, allowed)
    pd.testing.assert_frame_equal(out, df)
