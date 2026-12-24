#!/usr/bin/env python3
"""Enforce the repository's per-commit metadata and versioning contract."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Sequence

REQUIRED_FILES = ("progress.md", "VERSION", "version.json")
SEMVER_PATTERN = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
PROGRESS_VERSION_PATTERN = re.compile(
    r"(?m)^>\s+\*\*Platform version:\*\*\s*([^\s|]+)\s*\|"
)


class MetadataError(Exception):
    """Raised when commit metadata violates the repository contract."""


def run_git(*args: str) -> str:
    try:
        result = subprocess.run(
            ["git", *args],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "").strip()
        raise MetadataError(f"git {' '.join(args)} failed: {detail}") from exc
    return result.stdout


def parse_version(raw: str, source: str) -> tuple[int, int, int]:
    value = raw.strip()
    match = SEMVER_PATTERN.fullmatch(value)
    if match is None:
        raise MetadataError(
            f"{source} must contain exactly one stable MAJOR.MINOR.PATCH version; got {value!r}."
        )
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def extract_progress_version(content: str) -> str:
    matches = PROGRESS_VERSION_PATTERN.findall(content)
    if len(matches) != 1:
        raise MetadataError(
            "progress.md must contain exactly one '| **Platform version:** X.Y.Z |' metadata line."
        )
    return matches[0]


def parse_json_version(content: str) -> str:
    try:
        document = json.loads(content)
    except json.JSONDecodeError as exc:
        raise MetadataError(
            f"version.json is not valid JSON: {exc.msg} (line {exc.lineno})."
        ) from exc
    if not isinstance(document, dict) or not isinstance(document.get("version"), str):
        raise MetadataError("version.json must contain a string top-level 'version' field.")
    return document["version"].strip()


def validate_metadata_contents(
    version_content: str,
    version_json_content: str,
    progress_content: str,
    context: str,
    parent_version_content: str | None = None,
    allow_patch_jump: bool = False,
) -> None:
    version = parse_version(version_content, f"{context}: VERSION")
    json_version = parse_version(
        parse_json_version(version_json_content), f"{context}: version.json version"
    )
    progress_version = parse_version(
        extract_progress_version(progress_content), f"{context}: progress.md platform version"
    )

    if version != json_version:
        raise MetadataError(
            f"{context}: VERSION ({'.'.join(map(str, version))}) does not match "
            f"version.json ({'.'.join(map(str, json_version))})."
        )
    if version != progress_version:
        raise MetadataError(
            f"{context}: VERSION ({'.'.join(map(str, version))}) does not match "
            f"progress.md platform version ({'.'.join(map(str, progress_version))})."
        )

    if parent_version_content is not None:
        previous = parse_version(parent_version_content, f"{context}: parent VERSION")
        expected = (previous[0], previous[1], previous[2] + 1)
        valid_increment = (
            version[0] == previous[0]
            and version[1] == previous[1]
            and (version[2] > previous[2] if allow_patch_jump else version == expected)
        )
        if not valid_increment:
            expected_text = (
                f"a patch greater than {previous[2]}"
                if allow_patch_jump
                else ".".join(map(str, expected))
            )
            actual_text = ".".join(map(str, version))
            requirement = (
                "advance the platform patch version" if allow_patch_jump else "advance exactly once"
            )
            raise MetadataError(
                f"{context}: platform patch version must {requirement} from "
                f"{'.'.join(map(str, previous))} to {expected_text}; got {actual_text}."
            )


def require_files(changed_files: set[str], context: str) -> None:
    missing = [path for path in REQUIRED_FILES if path not in changed_files]
    if missing:
        raise MetadataError(f"{context} is missing required changed file(s): {', '.join(missing)}.")


def validate_staged() -> int:
    changed_files = set(
        run_git("diff", "--cached", "--name-only", "--diff-filter=ACMRT").splitlines()
    )
    require_files(changed_files, "Staged commit")

    try:
        run_git("rev-parse", "--verify", "HEAD")
    except MetadataError:
        parent_version = None
    else:
        parent_version = run_git("show", "HEAD:VERSION")

    validate_metadata_contents(
        run_git("show", ":VERSION"),
        run_git("show", ":version.json"),
        run_git("show", ":progress.md"),
        "Staged commit",
        parent_version,
    )
    print("Commit metadata validation passed for staged changes.")
    return 0


def validate_commit(commit: str, allow_patch_jump: bool = False) -> None:
    changed_files = set(
        run_git("diff-tree", "--root", "--no-commit-id", "--name-only", "-r", commit).splitlines()
    )
    require_files(changed_files, f"Commit {commit[:12]}")

    parents = run_git("rev-list", "--parents", "-n", "1", commit).split()
    parent_version = run_git("show", f"{parents[1]}:VERSION") if len(parents) > 1 else None

    validate_metadata_contents(
        run_git("show", f"{commit}:VERSION"),
        run_git("show", f"{commit}:version.json"),
        run_git("show", f"{commit}:progress.md"),
        f"Commit {commit[:12]}",
        parent_version,
        allow_patch_jump,
    )


def validate_range(revision_range: str, allow_patch_jump: bool = False) -> int:
    commits = run_git("rev-list", "--reverse", "--no-merges", revision_range).splitlines()
    if not commits:
        print(f"No non-merge commits found in {revision_range}; nothing to validate.")
        return 0

    for commit in commits:
        validate_commit(commit, allow_patch_jump)
    print(
        f"Commit metadata validation passed for all {len(commits)} commit(s) "
        f"in {revision_range}."
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--staged", action="store_true", help="Validate the staged commit against HEAD."
    )
    mode.add_argument(
        "--range",
        dest="revision_range",
        help="Validate every non-merge commit in a Git revision range.",
    )
    parser.add_argument(
        "--allow-patch-jump",
        action="store_true",
        help=(
            "Allow a patch increase greater than one when validating a push range; "
            "used for squash-merge commits."
        ),
    )
    args = parser.parse_args(argv)

    try:
        if args.staged:
            if args.allow_patch_jump:
                parser.error("--allow-patch-jump can only be used with --range.")
            return validate_staged()
        return validate_range(args.revision_range, args.allow_patch_jump)
    except MetadataError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
