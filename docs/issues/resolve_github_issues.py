#!/usr/bin/env python3
"""Post prepared OpenCMO issue evidence comments and optionally close issues.

Default mode is dry-run and performs no GitHub writes.
External write modes require explicit flags:

  python docs/issues/resolve_github_issues.py --post-comments
  python docs/issues/resolve_github_issues.py --post-comments --close-issues
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path


REPO = "OpenCMO-geo/OpenCMO"
ROOT = Path(__file__).resolve().parents[2]
DRAFTS = ROOT / "docs" / "issues" / "github-comment-drafts-2026-06-02.md"


def _run(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, check=check, text=True, capture_output=True)


def load_drafts() -> dict[int, str]:
    text = DRAFTS.read_text()
    matches = list(re.finditer(r"^## Issue #(\d+): .+$", text, re.MULTILINE))
    drafts: dict[int, str] = {}
    for index, match in enumerate(matches):
        number = int(match.group(1))
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        if body:
            drafts[number] = body
    return drafts


def open_issue_numbers() -> set[int]:
    result = _run(["gh", "issue", "list", "--repo", REPO, "--state", "open", "--limit", "50", "--json", "number"])
    import json

    return {int(item["number"]) for item in json.loads(result.stdout)}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--post-comments", action="store_true", help="post prepared evidence comments to open issues")
    parser.add_argument("--close-issues", action="store_true", help="close issues after posting comments; implies external write")
    parser.add_argument("--repo", default=REPO)
    args = parser.parse_args(argv)

    if args.repo != REPO:
        raise SystemExit("custom --repo is not supported in this dry-run helper; edit REPO in the script instead")

    drafts = load_drafts()
    expected = set(range(1, 12))
    missing = expected - drafts.keys()
    if missing:
        raise SystemExit(f"missing drafts for issues: {sorted(missing)}")

    open_numbers = open_issue_numbers()
    target_numbers = sorted(expected & open_numbers)
    skipped_closed = sorted(expected - open_numbers)

    print(f"repo: {REPO}")
    print(f"drafts: {len(drafts)}")
    print(f"open targets: {target_numbers}")
    if skipped_closed:
        print(f"already not open: {skipped_closed}")

    if not args.post_comments and not args.close_issues:
        print("dry-run only: no GitHub writes performed")
        for number in target_numbers:
            print(f"would comment issue #{number} ({len(drafts[number])} chars)")
        return 0

    if args.close_issues and not args.post_comments:
        raise SystemExit("--close-issues requires --post-comments so closure has evidence attached")

    for number in target_numbers:
        print(f"posting evidence comment to #{number}")
        _run(["gh", "issue", "comment", str(number), "--repo", REPO, "--body", drafts[number]])
        if args.close_issues:
            print(f"closing #{number}")
            _run(["gh", "issue", "close", str(number), "--repo", REPO, "--comment", "Closing after issue-targeted server verification evidence was posted."])

    remaining = open_issue_numbers() & expected
    print(f"remaining open #1-#11: {sorted(remaining)}")
    return 0 if not remaining or not args.close_issues else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
