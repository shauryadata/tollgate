"""Decode LiveCodeBench test cases without trusting them.

The private tests are stored as base64, then zlib, then a pickle of one JSON string. A pickle can import and
call any function while it loads, so a changed dataset file could run code on this machine. This decoder
allows no imports at all. A plain string needs none, so an honest field loads and anything else is refused.
LiveCodeBench's own loader calls `pickle.loads` and is never used here.
"""

from __future__ import annotations

import base64
import binascii
import json
import pickle
import zlib

from tollgate.data.safe_pickle import safe_load

MAX_DECODED_BYTES = 1_000_000_000  # the largest honest field in the manifest is about a fifth of this


class BadTestCases(ValueError):
    """The field is not what LiveCodeBench stores there."""


def decode_private(field: str) -> list[dict]:
    try:
        return _check(json.loads(field))
    except json.JSONDecodeError:
        pass
    stream = zlib.decompressobj()
    try:
        data = stream.decompress(base64.b64decode(field, validate=True), MAX_DECODED_BYTES)
    except (binascii.Error, zlib.error) as err:
        raise BadTestCases(f"refused to decode: {err}") from err
    if stream.unconsumed_tail:
        raise BadTestCases(f"the field unpacks to more than {MAX_DECODED_BYTES} bytes")
    try:
        text = safe_load(data, allowed=frozenset())
    except (pickle.UnpicklingError, ValueError, EOFError, IndexError) as err:  # a damaged pickle raises the others
        raise BadTestCases(f"refused to decode: {err}") from err
    if not isinstance(text, str):
        raise BadTestCases(f"the pickle holds a {type(text).__name__}, not a string")
    return _check(json.loads(text))


def _check(tests) -> list[dict]:
    if not isinstance(tests, list) or not all(
            isinstance(t, dict) and isinstance(t.get("input"), str) and isinstance(t.get("output"), str)
            and t.get("testtype") in ("stdin", "functional") for t in tests):
        raise BadTestCases("not a list of tests")
    return tests


def public_sample(evaluation: dict) -> tuple[str, int]:
    """The same for the public tests alone, which the task's own prompt shows. The private field is not decoded.

    Gate 2C runs them on a probe's code as a signal. They are never a grade.
    """
    tests = _check(json.loads(evaluation["public_test_cases"]))
    if not tests:
        raise BadTestCases("the task shows no public test")
    sample = {"inputs": [t["input"] for t in tests], "outputs": [t["output"] for t in tests],
              "fn_name": json.loads(evaluation["metadata"]).get("func_name")}
    return json.dumps(sample), len(tests)


def evaluation_sample(evaluation: dict) -> tuple[str, int]:
    """The `input_output` string LiveCodeBench's metric takes, and the number of tests.

    Public tests first, then private ones, as in `CodeGenerationProblem.get_evaluation_sample`.
    """
    tests = _check(json.loads(evaluation["public_test_cases"])) + decode_private(evaluation["private_test_cases"])
    if not tests:
        raise BadTestCases("a task without tests would pass any code")
    sample = {"inputs": [t["input"] for t in tests], "outputs": [t["output"] for t in tests],
              "fn_name": json.loads(evaluation["metadata"]).get("func_name")}
    return json.dumps(sample), len(tests)
