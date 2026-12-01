# pylint: disable=missing-function-docstring,protected-access

"""Test for diff_cover.diff_reporter"""

from pathlib import Path
from textwrap import dedent

import pytest

from diff_cover.diff_reporter import GitDiffReporter
from diff_cover.git_diff import GitDiffError, GitDiffTool
from diff_cover.util import to_unix_paths
from tests.helpers import git_diff_output, line_numbers

NO_NEWLINE = "\\ No newline at end of file"


@pytest.fixture
def git_diff(mocker):
    m = mocker.MagicMock(GitDiffTool)
    m.range_notation = "..."
    return m


@pytest.fixture
def diff(git_diff):
    return GitDiffReporter(git_diff=git_diff)


def test_name(diff):
    # Expect that diff report is named after its compare branch
    assert diff.name() == "origin/main...HEAD, staged and unstaged changes"


def test_name_compare_branch(git_diff):
    # Override the default branch
    assert (
        GitDiffReporter(git_diff=git_diff, compare_branch="release").name()
        == "release...HEAD, staged and unstaged changes"
    )


def test_name_ignore_staged(git_diff):
    # Override the default branch
    assert (
        GitDiffReporter(git_diff=git_diff, ignore_staged=True).name()
        == "origin/main...HEAD and unstaged changes"
    )


def test_name_ignore_unstaged(git_diff):
    # Override the default branch
    assert (
        GitDiffReporter(git_diff=git_diff, ignore_unstaged=True).name()
        == "origin/main...HEAD and staged changes"
    )


def test_name_ignore_staged_and_unstaged(git_diff):
    # Override the default branch
    assert (
        GitDiffReporter(
            git_diff=git_diff, ignore_staged=True, ignore_unstaged=True
        ).name()
        == "origin/main...HEAD"
    )


def test_name_include_untracked(git_diff):
    # Override the default branch
    assert (
        GitDiffReporter(git_diff=git_diff, include_untracked=True).name()
        == "origin/main...HEAD, staged, unstaged and untracked changes"
    )


@pytest.mark.parametrize(
    "include,exclude,expected",
    [
        # no include/exclude --> use all paths
        (
            [],
            [],
            to_unix_paths(
                ["file3.py", "README.md", "subdir1/file1.py", "subdir2/file2.py"]
            ),
        ),
        # specified exclude without include
        (
            [],
            ["file1.py"],
            to_unix_paths(["file3.py", "README.md", "subdir2/file2.py"]),
        ),
        # specified include (folder) without exclude
        (["subdir1/**"], [], to_unix_paths(["subdir1/file1.py"])),
        # specified include (file) without exclude
        (["subdir1/file1.py"], [], to_unix_paths(["subdir1/file1.py"])),
        # specified include and exclude
        (
            ["subdir1/**", "subdir2/**"],
            ["file1.py", "file3.py"],
            to_unix_paths(["subdir2/file2.py"]),
        ),
        # exclude by a path pattern rather than a bare filename
        (
            [],
            ["subdir1/*"],
            to_unix_paths(["file3.py", "README.md", "subdir2/file2.py"]),
        ),
        # the same shape the README shows for include patterns
        (
            [],
            ["subdir1/**"],
            to_unix_paths(["file3.py", "README.md", "subdir2/file2.py"]),
        ),
        # a path pattern that matches nothing leaves every path in place
        (
            [],
            ["subdir3/*"],
            to_unix_paths(
                ["file3.py", "README.md", "subdir1/file1.py", "subdir2/file2.py"]
            ),
        ),
        # several path patterns at once
        (
            [],
            ["subdir1/*", "subdir2/*"],
            to_unix_paths(["file3.py", "README.md"]),
        ),
    ],
)
def test_git_path_selection(
    monkeypatch, tmp_path, diff, git_diff, include, exclude, expected
):
    monkeypatch.chdir(tmp_path)
    diff = GitDiffReporter(git_diff=git_diff, exclude=exclude, include=include)

    main_dir = Path(tmp_path)
    (main_dir / "file3.py").touch()

    subdir1 = main_dir / "subdir1"
    subdir1.mkdir()
    (subdir1 / "file1.py").touch()

    subdir2 = main_dir / "subdir2"
    subdir2.mkdir()
    (subdir2 / "file2.py").touch()

    # Configure the git diff output
    _set_git_diff_output(
        diff,
        git_diff,
        git_diff_output(
            {"subdir1/file1.py": line_numbers(3, 10) + line_numbers(34, 47)}
        ),
        git_diff_output({"subdir2/file2.py": line_numbers(3, 10), "file3.py": [0]}),
        git_diff_output({}, deleted_files=["README.md"]),
    )

    # Get the source paths in the diff
    source_paths = diff.src_paths_changed()

    # Validate the source paths
    # They should be in alphabetical order
    assert source_paths == expected


def test_git_source_paths(diff, git_diff):
    # Configure the git diff output
    _set_git_diff_output(
        diff,
        git_diff,
        git_diff_output(
            {"subdir/file1.py": line_numbers(3, 10) + line_numbers(34, 47)}
        ),
        git_diff_output({"subdir/file2.py": line_numbers(3, 10), "file3.py": [0]}),
        git_diff_output({}, deleted_files=["README.md"]),
    )

    # Get the source paths in the diff
    source_paths = diff.src_paths_changed()

    # Validate the source paths
    assert source_paths == to_unix_paths(
        ["file3.py", "README.md", "subdir/file1.py", "subdir/file2.py"]
    )


def test_git_source_paths_with_space(diff, git_diff):
    _set_git_diff_output(
        diff,
        git_diff,
        git_diff_output({" weird.py": [0]}),
    )

    source_paths = diff.src_paths_changed()

    assert source_paths == to_unix_paths([" weird.py"])


def test_duplicate_source_paths(diff, git_diff):
    # Duplicate the output for committed, staged, and unstaged changes
    diff_output = git_diff_output(
        {"subdir/file1.py": line_numbers(3, 10) + line_numbers(34, 47)}
    )
    _set_git_diff_output(diff, git_diff, diff_output, diff_output, diff_output)

    # Get the source paths in the diff
    source_paths = diff.src_paths_changed()

    # Should see only one copy of source files
    assert source_paths == to_unix_paths(["subdir/file1.py"])


def test_git_source_paths_with_supported_extensions(diff, git_diff):
    # Configure the git diff output
    _set_git_diff_output(
        diff,
        git_diff,
        git_diff_output(
            {"subdir/file1.py": line_numbers(3, 10) + line_numbers(34, 47)}
        ),
        git_diff_output({"subdir/file2.py": line_numbers(3, 10), "file3.py": [0]}),
        git_diff_output({"README.md": line_numbers(3, 10)}),
    )

    # Set supported extensions
    diff._supported_extensions = ["py"]

    # Get the source paths in the diff
    source_paths = diff.src_paths_changed()

    # Validate the source paths, README.md should be left out
    assert source_paths == to_unix_paths(
        ["file3.py", "subdir/file1.py", "subdir/file2.py"]
    )


def test_git_lines_changed(diff, git_diff):
    # Configure the git diff output
    _set_git_diff_output(
        diff,
        git_diff,
        git_diff_output(
            {"subdir/file1.py": line_numbers(3, 10) + line_numbers(34, 47)}
        ),
        git_diff_output({"subdir/file2.py": line_numbers(3, 10), "file3.py": [0]}),
        git_diff_output({}, deleted_files=["README.md"]),
    )

    # Get the lines changed in the diff
    lines_changed = diff.lines_changed("subdir/file1.py")

    # Validate the lines changed
    assert lines_changed == line_numbers(3, 10) + line_numbers(34, 47)


def test_ignore_lines_outside_src(diff, git_diff):
    # Add some lines at the start of the diff, before any
    # source files are specified
    diff_output = git_diff_output({"subdir/file1.py": line_numbers(3, 10)})
    main_diff = "\n".join(["- deleted line", "+ added line", diff_output])

    # Configure the git diff output
    _set_git_diff_output(diff, git_diff, main_diff, "", "")

    # Get the lines changed in the diff
    lines_changed = diff.lines_changed("subdir/file1.py")

    # Validate the lines changed
    assert lines_changed == line_numbers(3, 10)


def test_one_line_file(diff, git_diff):
    # Files with only one line have a special format
    # in which the "length" part of the hunk is not specified
    diff_str = dedent("""
        diff --git a/diff_cover/one_line.txt b/diff_cover/one_line.txt
        index 0867e73..9daeafb 100644
        --- a/diff_cover/one_line.txt
        +++ b/diff_cover/one_line.txt
        @@ -1,3 +1 @@
        test
        -test
        -test
        """).strip()

    # Configure the git diff output
    _set_git_diff_output(diff, git_diff, diff_str, "", "")

    # Get the lines changed in the diff
    lines_changed = diff.lines_changed("one_line.txt")

    # Expect that no lines are changed
    assert not lines_changed


def test_git_deleted_lines(diff, git_diff):
    # Configure the git diff output
    _set_git_diff_output(
        diff,
        git_diff,
        git_diff_output(
            {"subdir/file1.py": line_numbers(3, 10) + line_numbers(34, 47)}
        ),
        git_diff_output({"subdir/file2.py": line_numbers(3, 10), "file3.py": [0]}),
        git_diff_output({}, deleted_files=["README.md"]),
    )

    # Get the lines changed in the diff
    lines_changed = diff.lines_changed("README.md")

    # Validate no lines changed
    assert not lines_changed


def test_git_unicode_filename(diff, git_diff):
    # Filenames with unicode characters have double quotes surrounding them
    # in the git diff output.
    diff_str = dedent(r"""
        diff --git "a/unic\303\270\342\210\202e\314\201.txt" "b/unic\303\270\342\210\202e\314\201.txt"
        new file mode 100644
        index 0000000..248ebea
        --- /dev/null
        +++ "b/unic\303\270\342\210\202e\314\201.txt"
        @@ -0,0 +1,13 @@
        +μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος
        +οὐλομένην, ἣ μυρί᾽ Ἀχαιοῖς ἄλγε᾽ ἔθηκε,
        +πολλὰς δ᾽ ἰφθίμους ψυχὰς Ἄϊδι προΐαψεν
        """).strip()

    _set_git_diff_output(diff, git_diff, diff_str, "", "")
    # Get the lines changed in the diff
    lines_changed = diff.lines_changed("unicø∂é.txt")

    # Expect that three lines changed
    assert lines_changed == [1, 2, 3]


def test_git_repeat_lines(diff, git_diff):
    # Same committed, staged, and unstaged lines
    diff_output = git_diff_output(
        {"subdir/file1.py": line_numbers(3, 10) + line_numbers(34, 47)}
    )
    _set_git_diff_output(diff, git_diff, diff_output, diff_output, diff_output)

    # Get the lines changed in the diff
    lines_changed = diff.lines_changed("subdir/file1.py")

    # Validate the lines changed
    assert lines_changed == line_numbers(3, 10) + line_numbers(34, 47)


def test_git_overlapping_lines(diff, git_diff):
    main_diff = git_diff_output(
        {"subdir/file1.py": line_numbers(3, 10) + line_numbers(34, 47)}
    )

    # Overlap, extending the end of the hunk (lines 3 to 10)
    overlap_1 = git_diff_output({"subdir/file1.py": line_numbers(5, 14)})

    # Overlap, extending the beginning of the hunk (lines 34 to 47)
    overlap_2 = git_diff_output({"subdir/file1.py": line_numbers(32, 37)})

    # Lines in staged / unstaged overlap with lines in main
    _set_git_diff_output(diff, git_diff, main_diff, overlap_1, overlap_2)

    # Get the lines changed in the diff
    lines_changed = diff.lines_changed("subdir/file1.py")

    # Validate the lines changed
    assert lines_changed == line_numbers(3, 14) + line_numbers(32, 47)


def test_git_line_within_hunk(diff, git_diff):
    main_diff = git_diff_output(
        {"subdir/file1.py": line_numbers(3, 10) + line_numbers(34, 47)}
    )

    # Surround hunk in main (lines 3 to 10)
    surround = git_diff_output({"subdir/file1.py": line_numbers(2, 11)})

    # Within hunk in main (lines 34 to 47)
    within = git_diff_output({"subdir/file1.py": line_numbers(35, 46)})

    # Lines in staged / unstaged overlap with hunks in main
    _set_git_diff_output(diff, git_diff, main_diff, surround, within)

    # Get the lines changed in the diff
    lines_changed = diff.lines_changed("subdir/file1.py")

    # Validate the lines changed
    assert lines_changed == line_numbers(2, 11) + line_numbers(34, 47)


def _file_diff(*hunks):
    """Return `git diff` output for `file.py` made of the given hunks."""
    return "\n".join(
        [
            "diff --git a/file.py b/file.py",
            "index 629e8ad..91b8c0a 100644",
            "--- a/file.py",
            "+++ b/file.py",
            *hunks,
        ]
    )


COMMITTED_LINE_20 = _file_diff("@@ -20 +20 @@", "-old", "+new")
FIVE_LINES_ADDED_AT_TOP = "\n".join(["@@ -0,0 +1,5 @@"] + ["+added"] * 5)


def test_lines_added_above_move_earlier_changes(diff, git_diff):
    # Line 20 was changed in a commit, then five lines were added
    # at the top of the file without being committed
    unstaged = _file_diff(FIVE_LINES_ADDED_AT_TOP)
    _set_git_diff_output(diff, git_diff, COMMITTED_LINE_20, "", unstaged)

    # The committed change is now on line 25
    assert diff.lines_changed("file.py") == [1, 2, 3, 4, 5, 25]


def test_lines_deleted_above_move_earlier_changes(diff, git_diff):
    # Line 20 was changed in a commit, then lines 3 and 4 were deleted
    staged = _file_diff("@@ -3,2 +2,0 @@", "-deleted", "-deleted")
    _set_git_diff_output(diff, git_diff, COMMITTED_LINE_20, staged, "")

    # The committed change is now on line 18
    assert diff.lines_changed("file.py") == [18]


def test_earlier_change_deleted_after_lines_were_added_above(diff, git_diff):
    # Line 20 was changed in a commit. Then five lines were added at the top
    # of the file and the changed line was deleted, so the hunk that deletes it
    # starts at line 20 in the old file and at line 24 in the new one
    unstaged = _file_diff(FIVE_LINES_ADDED_AT_TOP, "@@ -20 +24,0 @@", "-new")
    _set_git_diff_output(diff, git_diff, COMMITTED_LINE_20, "", unstaged)

    assert diff.lines_changed("file.py") == [1, 2, 3, 4, 5]


def test_earlier_changes_move_through_every_later_diff(diff, git_diff):
    # Line 20 was changed in a commit, two lines were staged at the top
    # of the file and then the first of them was deleted
    staged = _file_diff("@@ -0,0 +1,2 @@", "+added", "+added")
    unstaged = _file_diff("@@ -1 +0,0 @@", "-added")
    _set_git_diff_output(diff, git_diff, COMMITTED_LINE_20, staged, unstaged)

    assert diff.lines_changed("file.py") == [1, 21]


@pytest.mark.parametrize(
    ("lines", "added", "deleted", "expected"),
    [
        # A line added right before line 20 pushes it down, one added after does not
        ([20], [20], [], [21]),
        ([20], [21], [], [20]),
        # Lines 20 and 21 are replaced with three lines
        ([21, 30], [20, 21, 22], [20, 21], [31]),
        # Lines added in several places
        ([4, 5, 50], [1, 5, 100], [], [6, 7, 52]),
        # The whole file is deleted
        ([3, 9, 20], [], list(range(1, 31)), []),
        ([3, 9], [], [], [3, 9]),
    ],
)
def test_shift_lines(lines, added, deleted, expected):
    assert GitDiffReporter._shift_lines(lines, added, deleted) == expected


@pytest.mark.parametrize(
    ("ignored", "expected"),
    [
        ({}, [1, 2, 3, 4, 5, 6, 7, 27]),
        ({"ignore_unstaged": True}, [3, 4, 5, 6, 7, 27]),
        ({"ignore_staged": True}, [1, 2, 27]),
        ({"ignore_staged": True, "ignore_unstaged": True}, [27]),
    ],
)
def test_ignored_diffs_still_move_earlier_changes(git_diff, ignored, expected):
    # Line 20 was changed in a commit, five lines were staged at the top
    # of the file and two more were added above them without being staged,
    # so the committed change is on line 27 of the file on disk
    reporter = GitDiffReporter(git_diff=git_diff, **ignored)
    staged = _file_diff(FIVE_LINES_ADDED_AT_TOP)
    unstaged = _file_diff("@@ -0,0 +1,2 @@", "+added", "+added")
    _set_git_diff_output(reporter, git_diff, COMMITTED_LINE_20, staged, unstaged)

    assert reporter.lines_changed("file.py") == expected


def test_ignored_diff_drops_the_earlier_changes_it_deleted(git_diff):
    # Line 20 was changed in a commit and deleted without being staged
    reporter = GitDiffReporter(git_diff=git_diff, ignore_unstaged=True)
    unstaged = _file_diff("@@ -20 +19,0 @@", "-new")
    _set_git_diff_output(reporter, git_diff, COMMITTED_LINE_20, "", unstaged)

    assert reporter.lines_changed("file.py") == []


def test_file_changed_only_in_ignored_diff_is_not_reported(git_diff):
    reporter = GitDiffReporter(git_diff=git_diff, ignore_unstaged=True)
    unstaged = _file_diff(FIVE_LINES_ADDED_AT_TOP).replace("file.py", "other.py")
    _set_git_diff_output(reporter, git_diff, COMMITTED_LINE_20, "", unstaged)

    assert reporter.src_paths_changed() == ["file.py"]
    assert reporter.lines_changed("other.py") == []


def test_inter_diff_conflict(diff, git_diff):
    # Commit changes to lines 3 through 10
    added_diff = git_diff_output({"file.py": line_numbers(3, 10)})

    # Delete the lines we modified
    deleted_lines = []
    for line in added_diff.split("\n"):
        # Any added line becomes a deleted line
        if line.startswith("+"):
            deleted_lines.append(line.replace("+", "-"))

        # No need to include lines we already deleted
        elif line.startswith("-"):
            pass

        # Keep any other line
        else:
            deleted_lines.append(line)

    deleted_diff = "\n".join(deleted_lines)

    # Try all combinations of diff conflicts
    combinations = [
        (added_diff, deleted_diff, ""),
        (added_diff, "", deleted_diff),
        ("", added_diff, deleted_diff),
        (added_diff, deleted_diff, deleted_diff),
    ]

    for main_diff, staged_diff, unstaged_diff in combinations:
        # Set up so we add lines, then delete them
        _set_git_diff_output(diff, git_diff, main_diff, staged_diff, unstaged_diff)
        assert diff.lines_changed("file.py") == []


def test_git_no_such_file(diff, git_diff):
    diff_output = git_diff_output(
        {"subdir/file1.py": [1], "subdir/file2.py": [2], "file3.py": [3]}
    )

    # Configure the git diff output
    _set_git_diff_output(diff, git_diff, diff_output, "", "")

    lines_changed = diff.lines_changed("no_such_file.txt")
    assert not lines_changed


def test_no_diff(diff, git_diff):
    # Configure the git diff output
    _set_git_diff_output(diff, git_diff, "", "", "")

    # Expect no files changed
    source_paths = diff.src_paths_changed()
    assert source_paths == []


def test_git_diff_error(
    diff,
    git_diff,
):
    invalid_hunk_str = dedent("""
        diff --git a/subdir/file1.py b/subdir/file1.py
        @@ invalid @@ Text
    """).strip()

    no_src_line_str = "@@ -33,10 +34,13 @@ Text"

    non_numeric_lines = dedent("""
        diff --git a/subdir/file1.py b/subdir/file1.py
        @@ -1,2 +a,b @@
    """).strip()

    missing_line_num = dedent("""
        diff --git a/subdir/file1.py b/subdir/file1.py
        @@ -1,2 +  @@
    """).strip()

    missing_src_str = "diff --git "

    # List of (stdout, stderr) git diff pairs that should cause
    # a GitDiffError to be raised.
    err_outputs = [
        invalid_hunk_str,
        no_src_line_str,
        non_numeric_lines,
        missing_line_num,
        missing_src_str,
    ]

    for diff_str in err_outputs:
        # Configure the git diff output
        _set_git_diff_output(diff, git_diff, diff_str, "", "")

        # Expect that both methods that access git diff raise an error
        with pytest.raises(GitDiffError):
            diff.src_paths_changed()

        with pytest.raises(GitDiffError):
            diff.lines_changed("subdir/file1.py")


def test_plus_sign_in_hunk_bug(diff, git_diff):
    # This was a bug that caused a parse error
    diff_str = dedent("""
        diff --git a/file.py b/file.py
        @@ -16,16 +16,7 @@ 1 + 2
        + test
        + test
        + test
        + test
        """)

    _set_git_diff_output(diff, git_diff, diff_str, "", "")

    lines_changed = diff.lines_changed("file.py")
    assert lines_changed == [16, 17, 18, 19]


def test_terminating_chars_in_hunk(diff, git_diff):
    # Check what happens when there's an @@ symbol after the
    # first terminating @@ symbol
    diff_str = dedent("""
        diff --git a/file.py b/file.py
        @@ -16,16 +16,7 @@ and another +23,2 @@ symbol
        + test
        + test
        + test
        + test
        """)

    _set_git_diff_output(diff, git_diff, diff_str, "", "")

    lines_changed = diff.lines_changed("file.py")
    assert lines_changed == [16, 17, 18, 19]


@pytest.mark.parametrize(
    ("hunk", "expected"),
    [
        pytest.param(
            ["@@ -3 +3 @@ b = 2", "-c = 3", NO_NEWLINE, "+c = 30", NO_NEWLINE],
            [3],
            id="last line changed",
        ),
        pytest.param(
            [
                "@@ -2,2 +2,2 @@ a = 1",
                "-b = 2",
                "-c = 3",
                NO_NEWLINE,
                "+b = 20",
                "+c = 30",
            ],
            [2, 3],
            id="last two lines changed",
        ),
        pytest.param(
            ["@@ -3 +3,2 @@ b = 2", "-c = 3", NO_NEWLINE, "+c = 3", "+d = 4"],
            [3, 4],
            id="line appended",
        ),
        pytest.param(
            ["@@ -3 +3 @@ b = 2", "-c = 3", "+c = 30", NO_NEWLINE],
            [3],
            id="newline removed",
        ),
    ],
)
def test_no_newline_at_end_of_file_marker(diff, git_diff, hunk, expected):
    # The marker that git prints for a missing final newline is not a line
    # of the file, so it must not shift the lines that follow it in the hunk
    diff_str = "\n".join(
        [
            "diff --git a/file.py b/file.py",
            "index ee16b27..2d24206 100644",
            "--- a/file.py",
            "+++ b/file.py",
            *hunk,
        ]
    )

    _set_git_diff_output(diff, git_diff, diff_str, "", "")

    assert diff.lines_changed("file.py") == expected


def test_merge_conflict_diff(diff, git_diff):
    # Handle different git diff format when in the middle
    # of a merge conflict
    diff_str = dedent("""
        diff --cc subdir/src.py
        index d2034c0,e594d54..0000000
        diff --cc subdir/src.py
        index d2034c0,e594d54..0000000
        --- a/subdir/src.py
        +++ b/subdir/src.py
        @@@ -16,88 -16,222 +16,7 @@@ text
        + test
        ++<<<<<< HEAD
        + test
        ++=======
    """)

    _set_git_diff_output(diff, git_diff, diff_str, "", "")

    lines_changed = diff.lines_changed("subdir/src.py")
    assert lines_changed == [16, 17, 18, 19]


def test_inclusion_list(diff, git_diff):
    unstaged_input = git_diff_output(
        {"subdir/file1.py": line_numbers(3, 10) + line_numbers(34, 47)}
    )
    _set_git_diff_output(diff, git_diff, "", "", unstaged_input)

    assert diff._get_included_diff_results() == ["", "", unstaged_input]


def test_ignore_staged_inclusion(git_diff):
    reporter = GitDiffReporter(git_diff=git_diff, ignore_staged=True)

    staged_input = git_diff_output(
        {"subdir/file1.py": line_numbers(3, 10) + line_numbers(34, 47)}
    )
    _set_git_diff_output(reporter, git_diff, "", staged_input, "")

    assert reporter._get_included_diff_results() == ["", ""]


def test_ignore_unstaged_inclusion(git_diff):
    reporter = GitDiffReporter(git_diff=git_diff, ignore_unstaged=True)

    unstaged_input = git_diff_output(
        {"subdir/file1.py": line_numbers(3, 10) + line_numbers(34, 47)}
    )
    _set_git_diff_output(reporter, git_diff, "", "", unstaged_input)

    assert reporter._get_included_diff_results() == ["", ""]


def test_ignore_staged_and_unstaged_inclusion(git_diff):
    reporter = GitDiffReporter(
        git_diff=git_diff, ignore_staged=True, ignore_unstaged=True
    )

    staged_input = git_diff_output(
        {"subdir/file1.py": line_numbers(3, 10) + line_numbers(34, 47)}
    )
    unstaged_input = git_diff_output(
        {"subdir/file2.py": line_numbers(3, 10) + line_numbers(34, 47)}
    )
    _set_git_diff_output(reporter, git_diff, "", staged_input, unstaged_input)

    assert reporter._get_included_diff_results() == [""]


def test_fnmatch(diff):
    """Verify that our fnmatch wrapper works as expected."""
    assert diff._fnmatch("foo.py", [])
    assert not diff._fnmatch("foo.py", ["*.pyc"])
    assert diff._fnmatch("foo.pyc", ["*.pyc"])
    assert diff._fnmatch("foo.pyc", ["*.swp", "*.pyc", "*.py"])


def test_fnmatch_returns_the_default_with_empty_default(diff):
    """The default parameter should be returned when no patterns are given."""
    sentinel = object()
    assert diff._fnmatch("file.py", [], default=sentinel) is sentinel


def test_include_untracked(mocker, git_diff):
    reporter = GitDiffReporter(git_diff=git_diff, include_untracked=True)
    diff_output = git_diff_output(
        {"subdir/file1.py": line_numbers(3, 10) + line_numbers(34, 47)}
    )
    _set_git_diff_output(
        reporter,
        git_diff,
        staged_diff=diff_output,
        untracked=["u1.py", " u2.py", "binary1.bin"],
    )

    base_open_mock = mocker.mock_open(read_data="1\n2\n3\n")
    raise_count = 0

    def open_side_effect(*args, **kwargs):
        if args[0] == "binary1.bin":
            nonlocal raise_count
            raise_count += 1

            raise UnicodeDecodeError("utf-8", b"", 0, 1, "invalid start byte")
        return base_open_mock(*args, **kwargs)

    mocker.patch("diff_cover.diff_reporter.open", open_side_effect)
    changed = reporter.src_paths_changed()

    assert sorted(changed) == [" u2.py", "binary1.bin", "subdir/file1.py", "u1.py"]
    assert reporter.lines_changed("u1.py") == [1, 2, 3]
    assert reporter.lines_changed(" u2.py") == [1, 2, 3]
    assert reporter.lines_changed("binary1.bin") == []

    assert raise_count == 1


@pytest.mark.parametrize(
    "excluded, supported_extensions, path",
    [
        (["file.bin"], ["py"], "file.bin"),
        ([], ["py"], "file.bin"),
    ],
)
def test_include_untracked__not_valid_path__not_include_it(
    git_diff, excluded, supported_extensions, path
):
    reporter = GitDiffReporter(
        git_diff=git_diff,
        include_untracked=True,
        supported_extensions=supported_extensions,
        exclude=excluded,
    )
    diff_output = git_diff_output(
        {"subdir/file1.py": line_numbers(3, 10) + line_numbers(34, 47)}
    )
    _set_git_diff_output(
        reporter,
        git_diff,
        staged_diff=diff_output,
        untracked=[path],
    )

    changed = reporter.src_paths_changed()

    assert sorted(changed) == ["subdir/file1.py"]


def _set_git_diff_output(
    reporter,
    diff_tool,
    committed_diff="",
    staged_diff="",
    unstaged_diff="",
    untracked=None,
):
    """
    Configure the git diff tool to return `committed_diff`,
    `staged_diff`, and `unstaged_diff` as outputs from
    `git diff`
    """
    reporter.clear_cache()
    diff_tool.diff_committed.return_value = committed_diff
    diff_tool.diff_staged.return_value = staged_diff
    diff_tool.diff_unstaged.return_value = unstaged_diff
    diff_tool.untracked.return_value = untracked


def test_name_with_default_range(git_diff):
    reporter = GitDiffReporter(git_diff=git_diff, ignore_staged=True)
    assert reporter.name() == "origin/main...HEAD and unstaged changes"


def test_name_different_range(mocker):
    diff_tool = mocker.MagicMock(GitDiffTool)
    diff_tool.range_notation = ".."
    reporter = GitDiffReporter(git_diff=diff_tool, ignore_staged=True)
    assert reporter.name() == "origin/main..HEAD and unstaged changes"
