import re
from dataclasses import dataclass, field

DIFF_HEADER = re.compile(r"^diff --git a/(.+?) b/(.+)$")
HUNK_HEADER = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


@dataclass
class FileChange:
    path: str
    status: str = "modified"  # added | deleted | renamed | modified
    additions: int = 0
    deletions: int = 0
    binary: bool = False
    changed_lines: list[int] = field(default_factory=list)  # new-file line numbers
    added_content: list[tuple[int, str]] = field(default_factory=list)  # (line, text)

    @property
    def churn(self) -> int:
        return self.additions + self.deletions

    def line_ranges(self, max_ranges: int = 3, gap: int = 2) -> list[tuple[int, int]]:
        """Collapse changed line numbers into ranges, e.g. [(42, 50), (80, 82)]."""
        lines = sorted(set(self.changed_lines))
        if not lines:
            return []
        ranges = []
        start = prev = lines[0]
        for ln in lines[1:]:
            if ln - prev <= gap:
                prev = ln
            else:
                ranges.append((start, prev))
                start = prev = ln
        ranges.append((start, prev))
        return ranges[:max_ranges]


def parse_diff(diff_text: str) -> list[FileChange]:
    """Parse a unified git diff into per-file changes."""
    files: list[FileChange] = []
    current: FileChange | None = None
    in_hunk = False
    new_line = 0

    for line in diff_text.splitlines():
        m = DIFF_HEADER.match(line)
        if m:
            current = FileChange(path=m.group(2))
            files.append(current)
            in_hunk = False
            continue
        if current is None:
            continue

        h = HUNK_HEADER.match(line)
        if h:
            in_hunk = True
            new_line = int(h.group(1))
            continue

        if not in_hunk:
            # Extended header lines (before the first @@)
            if line.startswith("new file mode"):
                current.status = "added"
            elif line.startswith("deleted file mode"):
                current.status = "deleted"
            elif line.startswith("rename to "):
                current.status = "renamed"
            elif line.startswith("Binary files") or line.startswith("GIT binary patch"):
                current.binary = True
            continue

        # Inside a hunk
        if line.startswith("+"):
            current.additions += 1
            current.changed_lines.append(new_line)
            current.added_content.append((new_line, line[1:]))
            new_line += 1
        elif line.startswith("-"):
            current.deletions += 1
            current.changed_lines.append(new_line)
        elif line.startswith("\\"):  # "\ No newline at end of file"
            continue
        else:  # context line
            new_line += 1

    return files
