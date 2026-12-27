"""Native P0/P1/P1R/P2 installer measurements for isolated, non-release builders."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

REPO = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).resolve().parent
BASE = "648c2ff7485daf7dead28cecf21af71e2c9d8710"
PACK = "12a79eb48c0cce3569c2438056be54be7a50055e"
MAC = sys.platform == "darwin"


def archive(commit, target):
    # Archive only tracked files. Never package the user's live profile or a stale build.
    target.mkdir()
    with tempfile.TemporaryFile() as stream:
        subprocess.run(["git", "archive", "--format=tar", commit], cwd=REPO, stdout=stream, check=True)
        stream.seek(0)
        with tarfile.open(fileobj=stream) as contents:
            contents.extractall(target, filter="data")


def align_windows_smoke(current):
    """Backport only the measurement routine, never the product or its dependencies."""
    main = current/"desktop/main.js"
    previous = main.read_text(encoding="utf-8")
    reference = (REPO/"desktop/main.js").read_text(encoding="utf-8")

    def split(source):
        start = source.index("async function runSmokeFull() {")
        end = source.index("async function runSmokeProduction() {", start)
        return source[:start], source[start:end], source[end:]

    before, _, after = split(previous)
    new_before, runner, new_after = split(reference)
    if (before, after) != (new_before, new_after):
        raise RuntimeError("Windows comparison would change code outside --smoke-full")
    main.write_text(before + runner + after, encoding="utf-8", newline="\n")


def fingerprint(root):
    names = ["desktop/main.js", "desktop/package-lock.json", "desktop/package_allowlist.json", "desktop/electron-builder.config.cjs",
             "desktop/scripts/before-pack.cjs", "desktop/scripts/after-pack-macos.cjs",
             "desktop/scripts/native-image-codec.cjs", "web/package-lock.json"]
    return {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in names if (root / name).is_file()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if (sys.platform, platform.machine().lower()) not in (("darwin", "arm64"), ("win32", "amd64")):
        raise SystemExit("Requires macOS arm64 or Windows x64")
    if any(os.getenv(k) for k in ("MATHTUTOR_PUBLIC_RELEASE", "CSC_LINK", "CSC_NAME", "WIN_CSC_LINK")):
        raise SystemExit("Use an isolated runner without signing credentials")
    root = args.output.resolve()
    root.mkdir(exist_ok=False, parents=True)
    runtime = args.runtime.resolve(strict=True)
    os.environ.update(MATHTUTOR_PYTHON_RUNTIME=str(runtime), NEXT_TELEMETRY_DISABLED="1",
                      CSC_IDENTITY_AUTO_DISCOVERY="false")
    node, npm = shutil.which("node"), shutil.which("npm")
    if not node or not npm:
        raise SystemExit("Node.js 24 and npm are required")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip()
    with tempfile.TemporaryDirectory(prefix="mt-build-") as work:
        work = Path(work)
        packages = {}
        for name, commit in (("P0", BASE), ("P1", PACK), ("P1R", BASE), ("P2", head)):
            current = work / name
            archive(commit, current)
            if not MAC and name != "P2":
                align_windows_smoke(current)
            if name == "P1R":
                # Old product + the complete candidate desktop assembly rules.
                # Keep P0 main.js, preload.js, runtime/, and web output intact.
                for relative in ["package_allowlist.json", "electron-builder.config.cjs"]:
                    shutil.copy2(REPO / "desktop" / relative, current / "desktop" / relative)
                shutil.copytree(TOOLS, current / "desktop/scripts", dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))

            def run(*args, cwd=current, capture=None):
                with (root / capture).open("wb") if capture else open(os.devnull, "wb") as out:
                    subprocess.run(args, cwd=cwd, check=True, stdout=out if capture else None)

            frontend = current / "web"
            desktop = current / "desktop"
            if name in ("P1", "P1R"):
                previous = work / ("P0" if name == "P1" else "P1")
                (previous / "web/.next-mathtutor").rename(frontend / ".next-mathtutor")
            else:
                run(npm, "ci", cwd=frontend)
                run(npm, "run", "build", cwd=frontend)
            run(npm, "ci", cwd=desktop)
            run(node, "scripts/verify-distribution-runtime.cjs", cwd=desktop)
            start = time.perf_counter()
            cli = desktop / "node_modules/electron-builder/cli.js"
            if MAC:
                os.environ["MATHTUTOR_ADHOC_SIGN"] = "1"
            target = ["--mac", "dmg", "--arm64"] if MAC else ["--win", "nsis", "--x64"]
            run(node, cli, "--config", "electron-builder.config.cjs", *target, "--publish", "never", cwd=desktop)
            record = dict(source=commit, packaging=head if name == "P1R" else commit, hashes=fingerprint(current),
                          smoke_full_source=commit if MAC else head,
                          build_seconds=round(time.perf_counter()-start, 2), node=subprocess.check_output([node, "-v"], text=True).strip())
            (root / f"{name}-build.json").write_text(json.dumps(record, indent=2))
            dist = desktop / "dist"
            packages[name], = dist.glob("*.dmg" if MAC else "*.exe")
            run(node, TOOLS / "compare-package-size.cjs", packages[name], capture=f"{name}-download.json")
            if name != "P0":
                run(node, TOOLS / "compare-package-size.cjs", packages["P0"], packages[name], capture=f"P0-{name}.json")
        # Record all installer comparisons before launching any product probes.
        failures = []
        for name in packages:
            desktop = work / name / "desktop"
            dist = desktop / "dist"
            app = dist / ("mac-arm64/MathTutor.app" if MAC else "win-unpacked")
            run(sys.executable, TOOLS / "measure-bundle.py", app, capture=f"{name}-inventory.json")
            try:
                run(sys.executable, TOOLS / "measure-bundle.py", app, "--launches", "3", capture=f"{name}-timings.json")
                if MAC:
                    run(npm, "run", "smoke:packaged:mac", cwd=desktop)
            except subprocess.CalledProcessError:
                failures.append(name)
        if not MAC:
            # On the disposable runner, install and uninstall each version
            # sequentially. Only the candidate runs the full startup suite.
            for name, installer in packages.items():
                results = installer.parent / "startup-acceptance"
                try:
                    run(sys.executable, TOOLS / "verify-installed-windows-startup.py", "--installer", installer,
                        "--output", results, "--verify-uninstall",
                        *([] if name == "P2" else ["--measure-install-only"]))
                finally:
                    # Keep only numeric sizes and the named assertions.
                    report = results / "startup-acceptance.json"
                    if report.is_file():
                        raw = json.loads(report.read_text(encoding="utf-8"))
                        fields = ("case", "seconds", "duplicate_exit", "migration", "migration_head",
                                  "expected_failure_reported", "version")
                        keys = ("status", "nsis_uninstall", "expected_migration_head",
                                "installed_bytes", "installed_files")
                        clean = {k: raw[k] for k in keys if k in raw}
                        clean["cases"] = [{k: row[k] for k in fields if k in row} for row in raw.get("cases", [])]
                        (root / f"{name}-installed.json").write_text(json.dumps(clean, indent=2))
        if failures:
            raise SystemExit(f"Failed smoke probes: {failures}")


if __name__ == "__main__":
    main()
