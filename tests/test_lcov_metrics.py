"""Exercise the opt-in report against actual Git and coverage.py output."""

import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from diff_cover.diff_cover_tool import main
from diff_cover.lcov_metrics import changed_metrics
from diff_cover.violationsreporters import violations_reporter as reporters


def test_changed_metrics(tmp_path, monkeypatch):
    """Check a rename, a shifted decision and an uncalled function."""
    monkeypatch.chdir(tmp_path)
    for key in ("COVERAGE_PROCESS_START", "COVERAGE_FILE", "COVERAGE_RCFILE"):
        monkeypatch.delenv(key, raising=False)

    def git(*args):
        subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=t@t.org", *args],
            check=True,
        )

    def report(base):
        run = ("run", "--branch", "sample.py")
        for args in (run, ("lcov", "-o", "t.info")):
            cmd = [sys.executable, "-m", "coverage", *args]
            subprocess.run(cmd, check=True)
        cli = ["diff-cover", "t.info", "--compare-branch", base, "--format"]
        assert main([*cli, "json:before.json"]) == 0
        assert main([*cli, "json:after.json,lcov-json:metrics.json"]) == 0
        assert (tmp_path / "before.json").read_bytes() == (
            tmp_path / "after.json"
        ).read_bytes()
        return json.loads((tmp_path / "metrics.json").read_bytes())

    git("init")
    original = """def first(x):
    if x is not None:
        return 3

def second():
    return 2

first(True)
second()
"""
    (tmp_path / "old.py").write_text(original, encoding="utf-8")
    (tmp_path / "deleted.py").write_text("pass\n", encoding="utf-8")
    git("add", "old.py", "deleted.py")
    git("commit", "-m", "base")
    git("rm", "deleted.py")
    git("mv", "old.py", "sample.py")
    sample = tmp_path / "sample.py"
    new = "\n" + original.replace("x is not None", "x")
    sample.write_text(new, encoding="utf-8")
    git("commit", "-am", "rename and change first decision")
    assert report("HEAD~1") == {
        "sample.py": {
            "lines": {"covered": 1, "total": 1},
            "functions": {"covered": 1, "total": 1},
            "branches": {"covered": 1, "total": 2},
        }
    }
    assert report("HEAD") == {}
    uncalled = new.removesuffix("second()\n").replace("return 2", "return 4")
    sample.write_text(uncalled, encoding="utf-8")
    assert report("HEAD") == {
        "sample.py": {
            "lines": {"covered": 0, "total": 1},
            "functions": {"covered": 0, "total": 1},
            "branches": None,
        }
    }


def _report(tmp_path, records, changed):
    trace = tmp_path / "t.info"
    data = f"SF:sample.py\n{records}\nend_of_record\n"
    trace.write_text(data, encoding="utf-8")
    files = {}
    reporters.LcovCoverageReporter.parse(trace, metrics=files)
    diff = SimpleNamespace(
        src_paths_changed=lambda: ["sample.py"],
        lines_changed=lambda path: changed,
    )
    return json.loads(changed_metrics(files, diff))["sample.py"]


@pytest.mark.parametrize(
    "functions",
    [
        "FN:1,f\nFNDA:1,f",
        "FN:1,4,f",
        "FN:1,4,f\nFN:2,4,f\nFNDA:1,f",
        "FN:1,4,f\nFNDA:1,f\nFNDA:0,f",
        "FNL:1,2,3\nFNA:1,1,f\nFNF:1",
    ],
)
def test_unknown_functions_and_no_synthetic_lines(tmp_path, functions):
    """Never infer DA hits from functions or exits."""
    records = functions + "\nBRDA:2,0,0,-\nBRDA:2,1,0,7"
    result = _report(tmp_path, records, [1, 2])
    assert result == {
        "lines": None,
        "functions": None,
        "branches": {"covered": 1, "total": 2},
    }


def test_continuation_inside_nested_ranges(tmp_path):
    """Count intersecting ranges without relocating decisions."""
    records = "FN:1,6,f\nFN:2,4,g\nFNDA:1,f\nFNDA:0,g\nDA:2,1\nBRDA:2,0,0,1"
    assert _report(tmp_path, records, [3, 4]) == {
        "lines": None,
        "functions": {"covered": 1, "total": 2},
        "branches": None,
    }


@pytest.mark.parametrize(
    "record",
    [
        "BRDA:2,0,0,1\nBRF:2",
        "FN:4,1,f",
        "FNDA:-1,f",
        "DA:0,2",
        "BRDA:2,0,0,1\nBRDA:2,0,0,0",
        "SF:other.py",
        "end_of_record",
        "end_of_record\nSF:sample.py",
        "end_of_record\nFNL:1,2,4",
    ],
)
def test_bad_metric_records(tmp_path, record):
    """Reject inconsistent or malformed observations."""
    with pytest.raises(ValueError):
        _report(tmp_path, record, [2])


@pytest.mark.parametrize("files", [["a.xml"], ["a.dat", "b.dat"], ["a.dat"]])
def test_reject_invalid_inputs(tmp_path, monkeypatch, files):
    """Reject XML, multiple traces and incomplete records."""
    monkeypatch.chdir(tmp_path)
    subprocess.run(["git", "init"], check=True)
    (tmp_path / "a.dat").write_text("SF:a.py\nDA:1,1\n", encoding="utf-8")
    assert main(["diff-cover", *files, "--format", "lcov-json:out"]) == 1
    assert not (tmp_path / "out").exists()
