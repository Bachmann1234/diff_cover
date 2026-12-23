"""Independent changed-line, function and branch counts for one LCOV trace."""

import json
from bisect import bisect_left
from dataclasses import dataclass, field

from diff_cover import util
from diff_cover.git_path import GitPathTool


def _counts(hits):
    values = list(hits)
    if not values:
        return None
    covered = sum(value > 0 for value in values)
    return {"covered": covered, "total": len(values)}


@dataclass
class FileMetrics:
    """Keep original observations separate from LCOV's line fallbacks."""

    lines: dict = field(default_factory=dict)
    branches: dict = field(default_factory=dict)
    ranges: dict = field(default_factory=dict)
    calls: dict = field(default_factory=dict)
    unknown_functions: bool = False
    totals: dict = field(default_factory=dict)

    def validate(self):
        """Reject incomplete data when the producer declares a total."""
        sizes = {
            "LF": len(self.lines),
            "BRF": len(self.branches),
            "FNF": len(self.ranges),
        }
        for key, total in self.totals.items():
            if key == "FNF" and self.unknown_functions:
                continue
            if sizes[key] != total:
                raise ValueError(f"Inconsistent LCOV total: {key}")

    def line(self, number, hits):
        """Store only measured DA lines."""
        if number < 1 or hits < 0 or number in self.lines:
            raise ValueError(f"Invalid or duplicate DA at line {number}")
        self.lines[number] = hits

    def function_hits(self, name, hits):
        """Match FNDA by name regardless of record order."""
        if hits < 0 or not name:
            raise ValueError("Invalid FNDA")
        if name in self.calls:
            self.unknown_functions = True
        self.calls[name] = hits

    def function(self, name, start, end):
        """Keep explicit inclusive ranges and flag ambiguous names."""
        if not name or start < 1 or (end is not None and end < start):
            raise ValueError("Invalid LCOV function range")
        if end is None or name in self.ranges:
            self.unknown_functions = True
        self.ranges[name] = (start, end)

    def branch(self, line, block, branch, taken):
        """Identify an exit by source line, block and branch label."""
        key = (line, block, branch)
        invalid = line < 1 or not block or not branch or taken < 0
        if invalid or key in self.branches:
            raise ValueError(f"Invalid or duplicate BRDA at line {line}")
        self.branches[key] = taken

    def _changed_functions(self, changed):
        if self.unknown_functions or self.ranges.keys() != self.calls.keys():
            return None
        # A range can include blank lines and nested functions. Count each
        # reported range once, without expanding it or guessing an end.
        hits = []
        for name, (start, end) in self.ranges.items():
            index = bisect_left(changed, start)
            if index < len(changed) and changed[index] <= end:
                hits.append(self.calls[name])
        return _counts(hits)

    def report(self, changed):
        """Count each metric independently on post-image lines."""
        measured = changed.intersection(self.lines)
        exits = self.branches.items()
        return {
            "lines": _counts(self.lines[n] for n in measured),
            "functions": self._changed_functions(sorted(changed)),
            "branches": _counts(
                hits for (line, _, _), hits in exits if line in changed
            ),
        }


def changed_metrics(files, diff):
    """Report each post-image path, including unmeasured files."""
    result = {}
    for path in diff.src_paths_changed():
        changed = set(diff.lines_changed(path))
        if changed:
            key = util.to_unix_path(GitPathTool.relative_path(path))
            result[path] = files.get(key, FileMetrics()).report(changed)
    return json.dumps(result, sort_keys=True).encode("utf-8")
