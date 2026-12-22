"""How much disk Gate 2A uses. Writes results/live/disk_use.json.

Counts the blocks that files really take, because Docker's disk image is sparse and looks far larger than it is.
"""

from pathlib import Path

from tollgate.live.code_grader import IMAGE
from tollgate.live.config import LIVE_DATA
from tollgate.live.docker import docker
from tollgate.results import Run

DOCKER_DATA = Path.home() / "Library" / "Containers" / "com.docker.docker"
CODE_TESTS = LIVE_DATA / "bank" / "code_tests"
LIMIT_GB = 4


def on_disk(folder: Path) -> int:
    """Links are not followed, so a folder that was moved to another disk is not counted twice."""
    return sum(f.lstat().st_blocks * 512 for f in folder.rglob("*") if f.is_file() and not f.is_symlink())


def main() -> None:
    run = Run(__file__)
    moved = CODE_TESTS.is_symlink()
    parts = {
        "coding_tests": on_disk(CODE_TESTS.resolve()),
        "other_live_data": on_disk(LIVE_DATA) - (0 if moved else on_disk(CODE_TESTS)),
        "docker_data_folder": on_disk(DOCKER_DATA),  # all of Docker, not only this project's image
    }
    total = sum(parts.values())
    run.write("live/disk_use", {
        "bytes": parts | {"total": total}, "limit_gb": LIMIT_GB, "within_the_limit": total < LIMIT_GB * 1e9,
        "grading_image_bytes": int(docker("image", "inspect", IMAGE, "--format", "{{.Size}}").stdout),
        "coding_tests_moved_to_another_disk": moved,
        "not_counted": "the anthropic package and its dependencies inside .venv",
    })
    print("  ".join(f"{k} {v / 1e9:.2f} GB" for k, v in (parts | {"total": total}).items()))


if __name__ == "__main__":
    main()
