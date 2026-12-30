"""Exercise Git quoting through the public coverage entrypoint."""

import json
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest

from diff_cover import diff_cover_tool


def git(*args):
    return subprocess.run(
        ["git", *args], check=True, capture_output=True, encoding="utf-8"
    ).stdout


@pytest.mark.parametrize("quote_path", [True, False])
@pytest.mark.parametrize(
    "filename",
    [
        "plain.py",
        "with space.py",
        "東京.py",
        "résumé.py",
        "📚.py",
        pytest.param(
            'résumé"notes.py',
            marks=pytest.mark.skipif(
                sys.platform == "win32", reason="Invalid Windows filename"
            ),
        ),
        pytest.param(
            "tab\tname.py",
            marks=pytest.mark.skipif(
                sys.platform == "win32", reason="Invalid Windows filename"
            ),
        ),
        pytest.param(
            "new\nline.py",
            marks=pytest.mark.skipif(
                sys.platform == "win32", reason="Invalid Windows filename"
            ),
        ),
    ],
)
@pytest.mark.parametrize(
    "state", ["committed", "staged", "unstaged", "diff-file", "untracked"]
)
def test_coverage_for_git_quoted_paths(
    tmp_path, monkeypatch, filename, state, quote_path
):
    """Count the actual uncovered file across all supported Git input modes."""
    monkeypatch.chdir(tmp_path)

    git("init")
    git("config", "user.name", "Diff Cover Test")
    git("config", "user.email", "diff-cover@example.com")
    git("config", "commit.gpgsign", "false")
    git("config", "core.quotePath", "true" if quote_path else "false")
    (tmp_path / ".gitignore").write_text(
        "coverage.xml\nreport.json\ndiff.patch\n",
    )
    source = tmp_path / filename
    if state != "untracked":
        source.write_text("value = 1\n")
    git("add", "--all")
    git("commit", "-m", "Initial source")
    git("branch", "baseline")
    source.write_text("value = 2\n")
    if state in ("staged", "committed"):
        git("add", "--", filename)
    if state == "committed":
        git("commit", "-m", "Change source")

    coverage = ET.Element("coverage")
    sources = ET.SubElement(coverage, "sources")
    ET.SubElement(sources, "source").text = str(tmp_path)
    packages = ET.SubElement(coverage, "packages")
    package = ET.SubElement(packages, "package", name="")
    cls = ET.SubElement(
        ET.SubElement(package, "classes"),
        "class",
        name=filename,
        filename=filename,
    )
    ET.SubElement(ET.SubElement(cls, "lines"), "line", number="1", hits="0")
    ET.ElementTree(coverage).write(
        "coverage.xml", encoding="utf-8", xml_declaration=True
    )

    args = [
        "diff-cover",
        "coverage.xml",
        "--compare-branch",
        "baseline",
        "--fail-under",
        "100",
        "--format",
        "json:report.json",
    ]
    if state == "diff-file":
        (tmp_path / "diff.patch").write_text(
            git("diff", "HEAD"),
            encoding="utf-8",
        )
        args.extend(["--diff-file", "diff.patch"])
    if state == "untracked":
        args.append("--include-untracked")

    assert diff_cover_tool.main(args) == 1
    report = json.loads((tmp_path / "report.json").read_text())
    assert report["total_num_lines"] == 1
    assert report["total_num_violations"] == 1
    assert report["src_stats"][filename]["violation_lines"] == [1]


@pytest.mark.parametrize("directory", [".", "sub"], ids=["root", "subdirectory"])
def test_coverage_for_untracked_files_across_repo(tmp_path, monkeypatch, directory):
    monkeypatch.chdir(tmp_path)
    git("init")
    git("config", "user.name", "Diff Cover Test")
    git("config", "user.email", "diff-cover@example.com")
    git("config", "commit.gpgsign", "false")
    (tmp_path / ".gitignore").write_text("coverage.xml\nreport.json\n")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "old.py").write_text("value = 1\n")
    git("add", "--all")
    git("commit", "-m", "Initial source")
    git("branch", "baseline")

    (tmp_path / "other").mkdir()
    filenames = ["sub/new.py", "other/new file.py"]
    coverage = ET.Element("coverage")
    ET.SubElement(ET.SubElement(coverage, "sources"), "source").text = str(tmp_path)
    package = ET.SubElement(ET.SubElement(coverage, "packages"), "package", name="")
    classes = ET.SubElement(package, "classes")
    for filename in filenames:
        (tmp_path / filename).write_text("value = 2\n")
        cls = ET.SubElement(classes, "class", name=filename, filename=filename)
        ET.SubElement(ET.SubElement(cls, "lines"), "line", number="1", hits="0")
    ET.ElementTree(coverage).write(
        "coverage.xml", encoding="utf-8", xml_declaration=True
    )

    monkeypatch.chdir(tmp_path / directory)
    args = [
        "diff-cover",
        "coverage.xml" if directory == "." else "../coverage.xml",
        "--compare-branch",
        "baseline",
        "--include-untracked",
        "--fail-under",
        "100",
        "--format",
        f"json:{tmp_path / 'report.json'}",
    ]
    assert diff_cover_tool.main(args) == 1
    report = json.loads((tmp_path / "report.json").read_text())
    assert report["total_num_lines"] == 2
    assert set(report["src_stats"]) == set(filenames)
    for filename in filenames:
        assert report["src_stats"][filename]["violation_lines"] == [1]


@pytest.mark.parametrize(
    "entry",
    [
        "nested repository",
        pytest.param(
            "directory symlink",
            marks=pytest.mark.skipif(
                sys.platform == "win32", reason="Symlinks may need extra privileges"
            ),
        ),
        pytest.param(
            "dangling symlink",
            marks=pytest.mark.skipif(
                sys.platform == "win32", reason="Symlinks may need extra privileges"
            ),
        ),
    ],
)
def test_coverage_with_untracked_entry_that_is_not_a_file(tmp_path, monkeypatch, entry):
    """An untracked entry without lines does not stop the report."""
    monkeypatch.chdir(tmp_path)
    git("init")
    git("config", "user.name", "Diff Cover Test")
    git("config", "user.email", "diff-cover@example.com")
    git("config", "commit.gpgsign", "false")
    (tmp_path / ".gitignore").write_text("coverage.xml\nreport.json\n")
    git("add", "--all")
    git("commit", "-m", "Initial commit")
    git("branch", "baseline")

    (tmp_path / "new.py").write_text("value = 1\n")
    if entry == "nested repository":
        git("init", "entry")
        (tmp_path / "entry" / "file.py").write_text("value = 1\n")
    elif entry == "directory symlink":
        (tmp_path / "entry").symlink_to(tmp_path.parent, target_is_directory=True)
    else:
        (tmp_path / "entry").symlink_to("missing")
    assert "entry" in git("ls-files", "--others", "--exclude-standard")

    (tmp_path / "coverage.xml").write_text(
        '<coverage><packages><package><classes><class filename="new.py"><lines>'
        '<line number="1" hits="0"/>'
        "</lines></class></classes></package></packages></coverage>"
    )
    args = [
        "diff-cover",
        "coverage.xml",
        "--compare-branch",
        "baseline",
        "--include-untracked",
        "--format",
        "json:report.json",
    ]
    assert diff_cover_tool.main(args) == 0
    report = json.loads((tmp_path / "report.json").read_text())
    assert report["total_num_lines"] == 1
    assert set(report["src_stats"]) == {"new.py"}
