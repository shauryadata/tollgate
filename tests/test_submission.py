"""The course archive comes from the tag of the submitted commit, whatever the working tree looks like now."""

import importlib.util
import subprocess
import zipfile

import pytest

from tollgate.paths import ROOT

spec = importlib.util.spec_from_file_location("make_submission", ROOT / "tools" / "make_submission.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def test_the_archive_holds_the_tagged_files_and_nothing_newer(tmp_path):
    if subprocess.run(["git", "rev-parse", "-q", "--verify", tool.TAG], cwd=ROOT, capture_output=True).returncode:
        pytest.skip(f"the tag {tool.TAG} is not in this clone")
    count = tool.build(tmp_path / "course.zip")
    with zipfile.ZipFile(tmp_path / "course.zip") as archive:
        names = [n.removeprefix(f"{tool.NAME}/") for n in archive.namelist()]
        tagged = tool.git("ls-tree", "-r", "--name-only", tool.TAG).decode().split("\n")
        assert count == len(names) == len(set(names)) and set(names) <= set(tagged)
        assert not [n for n in names if "/live" in n or n.startswith(("configs/", "infra/", "data/"))]
        for name in ("Makefile", "src/tollgate/optim/dual.py", "figures/fig1_frontier.csv", "results/bank.json"):
            if name in names:
                assert archive.read(f"{tool.NAME}/{name}") == tool.git("show", f"{tool.TAG}:{name}")
        assert archive.comment == b"tollgate commit 7578971"
