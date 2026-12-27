"""Resume one isolated CUDA experiment through local scoring, verification and charts."""
import argparse
from contextlib import contextmanager
from datetime import datetime
from http.client import IncompleteRead
import os
import shutil
import subprocess
import sys
import time

from benchmarks.v4.data import PUBLIC, WORK
from benchmarks.v4.run import atomic, exclusive, run


@contextmanager
def awake():
    """Keep a long computation awake without changing the user's power plan."""
    if os.name == "nt":
        import ctypes
        request = ctypes.windll.kernel32.SetThreadExecutionState
        if not request(0x80000001):  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
            raise OSError("Windows refused the temporary execution request")
    try:
        yield
    finally:
        if os.name == "nt":
            request(0x80000000)


def status(stage, **info):
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    atomic(WORK/"status.json", dict(stage=stage, timestamp=stamp, pid=os.getpid(), **info))
    print(stamp, stage, info, flush=True)


def step(module, *args):
    status(" ".join([module, *args]))
    subprocess.run([sys.executable, "-u", "-m", "benchmarks.v4." + module, *args], check=True)


def infer(split):
    for attempt in range(3):
        status("inference", split=split, attempt=attempt + 1)
        try:
            run(split, backend="cuda")
            return
        except (ConnectionError, TimeoutError, IncompleteRead) as error:
            # A lost connection cannot produce a valid wave. Completed checkpoints stay put.
            # Answer quality, refusals, invalid options and capped outputs never cause retries.
            if attempt == 2:
                raise
            status("interrupted", split=split, reason=type(error).__name__)
            time.sleep(30)


def experiment(regression):
    if not (PUBLIC/"freeze.json").exists():
        if (WORK/"test").exists() or any(PUBLIC.glob("test_*")):
            raise RuntimeError("Existing test run without a development freeze")
        step("data", "dev")
        infer("dev")
        step("evidence", "dev")
        step("data", "pairs")
        step("calibrate", (WORK/"dev_pairs.jsonl").as_posix())
    # With an existing snapshot this recomputes and compares, never overwrites calibration.
    step("evidence", "freeze")
    step("data", "test")
    infer("test")
    step("evidence", "test")
    step("report")
    step("evidence", "verify")
    step("report", "--check")
    step("plot")
    step("analysis", "--update-readme")
    if regression:
        status("regression")
        subprocess.run([sys.executable, "scripts/verify_plugin_node.py"], check=True)
        env = dict(os.environ, MATHTUTOR_PLUGIN_NODE_EXECUTABLE=shutil.which("node") or "")
        subprocess.run([sys.executable, "-u", "scripts/check.py"], env=env, check=True)
    status("complete", regression=regression)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--regression", action="store_true",
                        help="Also run scripts/check.py (requires web and desktop npm ci)")
    args = parser.parse_args()
    os.environ["MPLCONFIGDIR"] = str((WORK/"mpl").resolve())
    os.environ["PYTHONUTF8"] = "1"
    with exclusive(WORK/"pipeline.lock"):
        try:
            with awake():
                experiment(args.regression)
        except BaseException as error:
            status("failed", reason=type(error).__name__)
            raise


if __name__ == "__main__":
    main()
