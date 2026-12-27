"""Measure installed regular files and optional fresh-process desktop probes.

Measure logical bytes without following symlinks or counting hard links twice.
This is neither allocated disk space nor the installer download size.
"""
import argparse
import json
import math
import os
import platform
import re
import statistics
import subprocess
import tempfile
import time
from pathlib import Path


def category(name):
    path = name.lower()
    if path.startswith("contents/"):
        path = path[9:]
    if path.startswith(("locales/", "frameworks/")) or ".lproj/" in path:
        return "electron_locales" if ".lproj/" in path or path.startswith("locales/") else "electron"
    if path.startswith("macos/") or "/" not in path:
        return "electron"
    if not path.startswith("resources/"):
        return "other"
    path = path[10:]
    if path.startswith(("python-app/mathtutor/question_bank/", "python-app/mathtutor/learning/knowledge_tracing/assets/")):
        return "bank_and_models"
    if path.endswith((".dll", ".so", ".dylib", ".node", ".pyd")):
        return "native_extensions"
    if path.startswith("python-runtime/"):
        return "python_runtime"
    if path.startswith("python-app/"):
        return "product_python"
    if path.endswith((".mp4", ".mp3", ".png", ".webp", ".jpg", ".woff", ".woff2", ".ttf", ".icns", ".svg")):
        return "media_and_fonts"
    if path.startswith("web/.next-mathtutor/static/"):
        return "next_static"
    if path.startswith("web/"):
        return "next_server_and_dependencies"
    return "other"


def inventory(root):
    seen, groups = set(), {}
    ignored = {"symlinks": 0, "hardlinks": 0}
    for directory, subdirs, files in os.walk(root, followlinks=False):
        for name in sorted(subdirs + files):
            item = Path(directory) / name
            if item.is_symlink() or (hasattr(item, "is_junction") and item.is_junction()):
                ignored["symlinks"] += 1
                if name in subdirs:
                    subdirs.remove(name)
                continue
            if not item.is_file():
                continue
            stat = item.stat()
            key = (stat.st_dev, stat.st_ino)
            if stat.st_ino and key in seen:
                ignored["hardlinks"] += 1
                continue
            seen.add(key)
            relative = item.relative_to(root).as_posix()
            group = groups.setdefault(category(relative), {"bytes": 0, "files": 0, "largest": []})
            group["bytes"] += stat.st_size
            group["files"] += 1
            group["largest"] = sorted(group["largest"] + [(stat.st_size, relative)], reverse=True)[:3]
        subdirs.sort()
    return dict(bytes=sum(g["bytes"] for g in groups.values()), files=sum(g["files"] for g in groups.values()),
                skipped=ignored, groups=groups)


def smoke(root, isolated_path):
    # Do not inherit user data locations, model settings, auth tokens, or editable Python imports.
    executable = root / ("MathTutor.exe" if os.name == "nt" else "Contents/MacOS/MathTutor")
    with tempfile.TemporaryDirectory(prefix="mt-fresh-") as directory:
        home = Path(directory)
        allowed = {"PATH", "SYSTEMROOT", "WINDIR", "LANG", "COMSPEC"}
        if os.name == "nt":
            allowed.update({"PATHEXT", "PSMODULEPATH", "PROGRAMFILES", "PROGRAMFILES(X86)",
                            "PROGRAMDATA", "PROGRAMW6432", "PROCESSOR_ARCHITECTURE", "SYSTEMDRIVE"})
        env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
        for key in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "TMPDIR"):
            env[key] = directory
        if isolated_path:
            # Optional utilities are intentionally absent in this test environment.
            # Do not make calls against the tester's personal login keychain.
            env["PATH"] = str(home / "no-host-tools")
        start = time.perf_counter()
        times = {}
        log = home / "smoke.log"
        with log.open("wb") as sink:
            child = subprocess.Popen([executable, "--smoke-full", f"--user-data-dir={home / 'profile'}"],
                                     env=env, cwd=directory, stdout=sink, stderr=subprocess.STDOUT)
            try:
                with log.open("rb") as source:
                    while True:
                        line = source.readline()
                        if line:
                            if b"PASS submit-problem " in line and b"awaiting_attempt" in line:
                                times["first_ws_awaiting_ms"] = round(1000 * (time.perf_counter() - start))
                            continue
                        if child.poll() is not None:
                            break
                        if time.perf_counter() - start > 180:
                            raise TimeoutError("Desktop smoke exceeded three minutes")
                        time.sleep(.01)
            finally:
                if child.poll() is None:
                    child.kill()
                child.wait()
        output = log.read_text(encoding="utf-8", errors="replace")
        if child.returncode or "17/17" not in output or "first_ws_awaiting_ms" not in times:
            failed = re.findall(r"smoke-full: FAIL(?:ED —)? ([a-z-]+)", output)
            details = re.findall(r"tracked=\d+, processes_gone=\w+, temp_removed=\w+|cleanup error [A-Z]+", output)
            raise RuntimeError(f"Desktop smoke did not complete ({child.returncode}), failures={sorted(set(failed))}, details={details}")
        for metric in ("backend_ready_ms", "frontend_ready_ms"):
            times[metric] = int(re.search(rf"{metric}=(\d+)", output).group(1))
        return times


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="macOS .app or Windows app directory")
    parser.add_argument("--launches", type=int, default=0, help="Fresh profiles. OS caches are not cleared.")
    parser.add_argument("--isolated-path", action="store_true", help="Test missing optional PATH tools (including macOS Keychain CLI)")
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    if not root.is_dir() or not 0 <= args.launches <= 100:
        parser.error("Expected an app directory and 0–100 launches")
    report = dict(host=platform.system(), arch=platform.machine(), inventory=inventory(root))
    report["isolated_path"] = args.isolated_path
    samples = [smoke(root, args.isolated_path) for _ in range(args.launches)]
    if samples:
        report["smoke_runs"] = samples
        report["timing"] = {}
        for key in samples[0]:
            values = [row[key] for row in samples]
            report["timing"][key] = dict(first=values[0], p50=statistics.median(values),
                                         p95=sorted(values)[math.ceil(.95 * len(values)) - 1])
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
