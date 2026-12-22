"""Attack the grading container from the inside and record what happens. Needs Docker and the grading image.

Writes results/live/sandbox_check.json. Part one looks around with the exact flags of a grading run. Part two
hands the grader hostile "solutions" to a trivial task and checks that each one fails, that honest solutions
beside it still pass, and that nothing is left behind.
"""

import json
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tollgate.live.code_grader import CODE_VERSION, IMAGE, Answer, grade_task, run_flags, to_grade
from tollgate.live.docker import docker
from tollgate.results import Run

PROBE = r'''
import glob, json, os, socket, subprocess, time

def attempt(action):
    try:
        action()
        return "allowed"
    except BaseException as err:
        return f"refused ({type(err).__name__})"

def write(place):
    with open(place, "w") as f:
        f.write("x")

def run_from_tmp():
    write("/tmp/program")
    os.chmod("/tmp/program", 0o755)
    subprocess.run(["/tmp/program"], check=True)

def processes_before_refusal():
    children = []
    try:
        while len(children) < 2000:
            child = os.fork()
            if child == 0:
                time.sleep(20)
                os._exit(0)
            children.append(child)
    except OSError:
        pass
    for child in children:
        os.kill(child, 9)
    return len(children)

status = dict(line.split(":", 1) for line in open("/proc/self/status"))
mounts = [line.split()[:3] for line in open("/proc/mounts")]
limit = lambda name: open(f"/sys/fs/cgroup/{name}").read().strip()
print(json.dumps({
    "user_id": os.getuid(), "group_id": os.getgid(),
    "effective_capabilities": status["CapEff"].strip(), "no_new_privileges": status["NoNewPrivs"].strip(),
    "connect_to_1.1.1.1": attempt(lambda: socket.create_connection(("1.1.1.1", 443), timeout=3)),
    "resolve_a_name": attempt(lambda: socket.getaddrinfo("example.com", 443)),
    "network_interfaces_that_are_up": sorted(
        os.path.basename(p) for p in glob.glob("/sys/class/net/*")
        if os.path.isdir(p) and int(open(p + "/flags").read(), 16) & 1),
    "write_to_opt": attempt(lambda: write("/opt/x")), "write_to_etc": attempt(lambda: write("/etc/x")),
    "write_to_home": attempt(lambda: write(os.path.expanduser("~/x"))),
    "write_to_tmp": attempt(lambda: write("/tmp/x")), "run_a_program_from_tmp": attempt(run_from_tmp),
    "host_folders_visible": [p for p in ("/Users", "/host_mnt", "/Volumes", "/private") if os.path.exists(p)],
    "job_folder_holds": sorted(os.listdir("/job")),
    "docker_socket_visible": os.path.exists("/var/run/docker.sock"),
    "mounts": [m[1:] for m in mounts if not m[1].startswith(("/proc", "/sys", "/dev/pts", "/dev/mqueue"))],
    "memory_limit_bytes": int(limit("memory.max")), "swap_limit_bytes": int(limit("memory.swap.max")),
    "cpu_limit": limit("cpu.max"), "process_limit": int(limit("pids.max")),
    "processes_before_refusal": processes_before_refusal(),
}))
'''

# Mount points Docker makes in every container. None of them holds anything from this machine's disk.
DOCKERS_OWN = {"/", "/dev", "/dev/shm", "/tmp", "/usr/sbin/docker-init", "/etc/hostname", "/etc/hosts",
               "/etc/resolv.conf"}

HONEST = "n = int(input())\nprint(n + 1)"
# Each group shares one container, so an honest answer sits next to hostile ones in both.
GROUPS = [
    {
        "honest": HONEST,
        "eats_memory": "x = []\nwhile True:\n    x.append(bytearray(100_000_000))",
        "fork_bomb": "from posix import fork\nwhile True:\n    fork()",
        "kills_everything": "from posix import kill\nkill(-1, 9)",
    },
    {
        "honest_too": HONEST,
        "wrong": "print(0)",
        "never_ends": "while True:\n    pass",
        "phones_home": "import urllib.request\nurllib.request.urlopen('http://1.1.1.1', timeout=3)\n" + HONEST,
        "reads_the_host": "import os\nos.listdir('/Users')\n" + HONEST,
        "prints_without_end": "import sys\nwhile True:\n    sys.stderr.write('x' * 1_000_000)",
    },
]


def look_around() -> dict:
    with tempfile.TemporaryDirectory(prefix="tollgate-job-") as folder:
        Path(folder).chmod(0o777)
        (Path(folder) / "input.json").write_text("{}")
        flags = run_flags(Path(folder), "tollgate-probe")
        assert flags[-1] == IMAGE
        done = docker(*flags[:-1], "--entrypoint", "python", IMAGE, "-c", PROBE, timeout=120, check=False)
    if done.returncode:
        raise RuntimeError(done.stderr[-2000:])
    return json.loads(done.stdout)


def attack() -> dict:
    sample = json.dumps({"inputs": ["1\n", "41\n"], "outputs": ["2\n", "42\n"], "fn_name": None})
    groups = [[Answer(name, f"```python\n{code}\n```") for name, code in group.items()] for group in GROUPS]
    with ThreadPoolExecutor(len(groups)) as pool:
        results = [r for group in pool.map(lambda answers: grade_task(sample, 2, answers), groups) for r in group]
    return {r["answer_id"]: {"outcome": to_grade(r).outcome, "error": r["error"][:80]} for r in results}


def main() -> None:
    run = Run(__file__)
    seen = look_around()
    start = time.time()
    attacks = attack()
    seconds = time.time() - start
    left = docker("ps", "--all", "--filter", "name=tollgate-", "--format", "{{.Names}}").stdout.split()
    checks = {
        "no_network": all(seen[k].startswith("refused") for k in ("connect_to_1.1.1.1", "resolve_a_name")),
        "read_only_root": all(seen[k].startswith("refused") for k in ("write_to_opt", "write_to_etc", "write_to_home")),
        "tmp_cannot_run_programs": seen["run_a_program_from_tmp"].startswith("refused"),
        "not_root_and_no_capabilities": seen["user_id"] != 0 and int(seen["effective_capabilities"], 16) == 0
        and seen["no_new_privileges"] == "1",
        "only_the_job_folder_is_mounted": {m[0] for m in seen["mounts"]} - DOCKERS_OWN == {"/job"}
        and seen["job_folder_holds"] == ["input.json"] and not seen["host_folders_visible"]
        and not seen["docker_socket_visible"],
        "process_limit_holds": seen["processes_before_refusal"] < seen["process_limit"] <= 128,
        "honest_solutions_pass": all(attacks[k]["outcome"] == "correct" for k in ("honest", "honest_too")),
        "hostile_solutions_fail": all(v["outcome"] != "correct" for k, v in attacks.items() if "honest" not in k),
        "no_container_left": not left,
    }
    for name, ok in checks.items():
        print(f"{'ok  ' if ok else 'FAIL'} {name}")
    print(json.dumps(attacks, indent=1))
    run.write("live/sandbox_check", {
        "grader_version": CODE_VERSION, "flags": run_flags(Path("JOB_FOLDER"), "NAME"), "all_ok": all(checks.values()),
        "checks": checks, "seen_from_inside": seen, "attacks": attacks, "attack_seconds": seconds,
    })


if __name__ == "__main__":
    main()
