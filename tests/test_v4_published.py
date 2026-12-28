"""Recompute the released experiment in cross-platform CI without any inference."""
from pathlib import Path

from benchmarks.v4.analysis import diagnostics, overview, render, update_readme
from benchmarks.v4.data import PUBLIC
from benchmarks.v4.evidence import read, verify


def test_published_v4_ledger_and_chinese_report():
    verify()
    scores, cal, dev, test = (read(PUBLIC / f"{name}.json") for name in
                              ("test_scores", "calibration", "dev_manifest", "test_manifest"))
    assert dev["n_predictions"] == 6912 and test["n_predictions"] == 3456
    assert dev["environment"] == test["environment"]
    report = render(scores, cal, dev, test, details=diagnostics(scores, cal))
    assert (PUBLIC.parent / "V4.md").read_text(encoding="utf8") == report
    readme = Path("README.md").read_text(encoding="utf8")
    assert update_readme(readme, overview(scores, cal)) == readme
    for name in ("comparison.png", "calibration.png"):
        assert (PUBLIC / name).read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
