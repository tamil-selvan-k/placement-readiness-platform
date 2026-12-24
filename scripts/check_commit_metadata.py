#!/usr/bin/env python3
"""Single source of truth for local and CI commit-metadata validation."""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
import tomllib
from collections.abc import Callable
from typing import NoReturn

REQUIRED_COMMIT_FILES = ("progress.md", "VERSION", "version.json")
SERVICES = ("client", "server", "transcription-service")
SEMVER = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z")
PROGRESS_HEADER = re.compile(
    r"^> \*\*Platform version:\*\* ([^\s|]+) \| "
    r"\*\*SRS:\*\* ([^\s|]+) \| "
    r"\*\*Schema:\*\* ([^\s|]+) \| "
    r"\*\*Phase:\*\* ([0-9]+)\s*$",
    re.MULTILINE,
)


class MetadataError(RuntimeError):
    """Raised when commit metadata is missing, malformed, or inconsistent."""


def fail(message: str) -> NoReturn:
    raise MetadataError(message)


def parse_version(value: object, label: str) -> tuple[int, int, int]:
    if not isinstance(value, str) or SEMVER.fullmatch(value) is None:
        fail(f"{label} must be a plain MAJOR.MINOR.PATCH version; got {value!r}.")
    major, minor, patch = (int(part) for part in value.split("."))
    return major, minor, patch


def require_string(mapping: dict[str, object], key: str, label: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        fail(f"{label}.{key} must be a non-empty string.")
    return value


def read_progress_service_version(progress: str, service: str) -> str:
    pattern = re.compile(
        rf"^### {re.escape(service)} — \x60([^\x60]+)\x60 —",
        re.MULTILINE,
    )
    matches = pattern.findall(progress)
    if len(matches) != 1:
        fail(
            f"progress.md must contain exactly one service heading for "
            f"{service}; found {len(matches)}."
        )
    parse_version(matches[0], f"progress.md {service} version")
    return matches[0]


def read_pyproject_version(content: str, path: str) -> str:
    try:
        project = tomllib.loads(content).get("project", {})
    except tomllib.TOMLDecodeError as exc:
        fail(f"{path} is invalid TOML: {exc}")
    if not isinstance(project, dict):
        fail(f"{path} must define a [project] table.")
    version = require_string(project, "version", path)
    parse_version(version, f"{path} project version")
    return version


def validate_server_runtime_version(
    content: str,
    label: str,
    platform_version: str,
) -> None:
    """Validate legacy API version mirrors and the canonical runtime version reader."""
    try:
        module = ast.parse(content, filename="server/app/main.py")
    except SyntaxError as exc:
        fail(f"{label}: server/app/main.py is invalid Python: {exc}.")

    version_imports = [
        node
        for node in module.body
        if isinstance(node, ast.ImportFrom)
        and node.module == "app.version"
        and any(alias.name == "get_platform_version" for alias in node.names)
    ]
    platform_assignments = [
        node
        for node in module.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "PLATFORM_VERSION"
            for target in node.targets
        )
    ]

    # Older commits used a literal _VERSION. Validate those historical snapshots
    # against their own VERSION file while newer commits use the runtime reader.
    if not version_imports and not platform_assignments:
        legacy_assignments = [
            node
            for node in module.body
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id == "_VERSION"
                for target in node.targets
            )
        ]
        if len(legacy_assignments) != 1:
            fail(
                f"{label}: server/app/main.py must define exactly one legacy _VERSION "
                "or use the canonical get_platform_version() reader."
            )
        legacy_value = legacy_assignments[0].value
        if not isinstance(legacy_value, ast.Constant) or not isinstance(legacy_value.value, str):
            fail(f"{label}: legacy server _VERSION must be a string literal.")
        parse_version(legacy_value.value, "server/app/main.py _VERSION")
        if legacy_value.value != platform_version:
            fail(
                f"{label}: server/app/main.py _VERSION ({legacy_value.value}) "
                f"does not match platform VERSION ({platform_version})."
            )

        legacy_openapi = any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "FastAPI"
            and any(
                keyword.arg == "version"
                and isinstance(keyword.value, ast.Name)
                and keyword.value.id == "_VERSION"
                for keyword in node.keywords
            )
            for node in ast.walk(module)
        )
        if not legacy_openapi:
            fail(f"{label}: legacy FastAPI/OpenAPI version must use _VERSION.")

        health_functions = [
            node
            for node in module.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "health"
        ]
        health_uses_legacy = len(health_functions) == 1 and any(
            isinstance(node, ast.Return)
            and isinstance(node.value, ast.Dict)
            and any(
                isinstance(key, ast.Constant)
                and key.value == "version"
                and isinstance(value, ast.Name)
                and value.id == "_VERSION"
                for key, value in zip(node.value.keys, node.value.values)
            )
            for node in ast.walk(health_functions[0])
        )
        if not health_uses_legacy:
            fail(f"{label}: legacy /health version must use _VERSION.")
        return

    if len(version_imports) != 1:
        fail(
            f"{label}: server/app/main.py must import get_platform_version "
            "from app.version exactly once."
        )
    if len(platform_assignments) != 1:
        fail(f"{label}: server/app/main.py must define PLATFORM_VERSION exactly once.")

    assignment_value = platform_assignments[0].value
    if not (
        isinstance(assignment_value, ast.Call)
        and isinstance(assignment_value.func, ast.Name)
        and assignment_value.func.id == "get_platform_version"
        and not assignment_value.args
        and not assignment_value.keywords
    ):
        fail(
            f"{label}: PLATFORM_VERSION must be loaded by calling "
            "get_platform_version(), not hard-coded."
        )

    if any(
        isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "_VERSION"
            for target in node.targets
        )
        for node in ast.walk(module)
    ):
        fail(f"{label}: server/app/main.py must not define a second hard-coded _VERSION.")

    openapi_uses_platform = any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "FastAPI"
        and any(
            keyword.arg == "version"
            and isinstance(keyword.value, ast.Name)
            and keyword.value.id == "PLATFORM_VERSION"
            for keyword in node.keywords
        )
        for node in ast.walk(module)
    )
    if not openapi_uses_platform:
        fail(f"{label}: FastAPI/OpenAPI version must use PLATFORM_VERSION.")

    health_functions = [
        node
        for node in module.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "health"
    ]
    if len(health_functions) != 1:
        fail(f"{label}: server/app/main.py must define exactly one health endpoint.")

    health_uses_platform = any(
        isinstance(node, ast.Return)
        and isinstance(node.value, ast.Dict)
        and any(
            isinstance(key, ast.Constant)
            and key.value == "version"
            and isinstance(value, ast.Name)
            and value.id == "PLATFORM_VERSION"
            for key, value in zip(node.value.keys, node.value.values)
        )
        for node in ast.walk(health_functions[0])
    )
    if not health_uses_platform:
        fail(f"{label}: /health version must use PLATFORM_VERSION.")


def validate_snapshot(read_file: Callable[[str], str], label: str) -> str:
    """Validate one complete repository snapshot and return its platform version."""
    try:
        version = read_file("VERSION").strip()
        parse_version(version, f"{label}: VERSION")

        version_data = json.loads(read_file("version.json"))
        if not isinstance(version_data, dict):
            fail(f"{label}: version.json must contain a JSON object.")
        json_version = require_string(version_data, "version", f"{label}: version.json")
        parse_version(json_version, f"{label}: version.json version")
        if version != json_version:
            fail(
                f"{label}: VERSION ({version}) does not match "
                f"version.json version ({json_version})."
            )

        progress = read_file("progress.md")
        header_matches = list(PROGRESS_HEADER.finditer(progress))
        if len(header_matches) != 1:
            fail(
                f"{label}: progress.md must contain exactly one complete version "
                f"metadata header; found {len(header_matches)}."
            )
        progress_version, progress_srs, progress_schema, progress_phase = (
            header_matches[0].groups()
        )
        if progress_version != version:
            fail(
                f"{label}: progress.md platform version ({progress_version}) "
                f"does not match VERSION ({version})."
            )

        for key, progress_value in (
            ("srs_version", progress_srs),
            ("schema_version", progress_schema),
        ):
            json_value = require_string(version_data, key, f"{label}: version.json")
            if json_value != progress_value:
                fail(
                    f"{label}: progress.md {key} ({progress_value}) does not match "
                    f"version.json ({json_value})."
                )

        phase = require_string(version_data, "release_phase", f"{label}: version.json")
        if phase != f"Phase {progress_phase}":
            fail(
                f"{label}: progress.md phase (Phase {progress_phase}) "
                f"does not match version.json ({phase})."
            )

        services = version_data.get("services")
        if not isinstance(services, dict):
            fail(f"{label}: version.json.services must be an object.")

        for service in SERVICES:
            manifest_version = require_string(
                services, service, f"{label}: version.json.services"
            )
            parse_version(manifest_version, f"version.json services.{service}")
            progress_service_version = read_progress_service_version(progress, service)
            if progress_service_version != manifest_version:
                fail(
                    f"{label}: progress.md {service} version "
                    f"({progress_service_version}) does not match "
                    f"version.json services.{service} ({manifest_version})."
                )

        client_package = json.loads(read_file("client/package.json"))
        if not isinstance(client_package, dict):
            fail(f"{label}: client/package.json must contain a JSON object.")
        client_version = require_string(
            client_package, "version", f"{label}: client/package.json"
        )
        parse_version(client_version, "client/package.json version")

        server_version = read_pyproject_version(
            read_file("server/pyproject.toml"), "server/pyproject.toml"
        )
        transcription_version = read_pyproject_version(
            read_file("transcription-service/pyproject.toml"),
            "transcription-service/pyproject.toml",
        )
        validate_server_runtime_version(read_file("server/app/main.py"), label, version)

        transcription_main = read_file("transcription-service/app/main.py")
        transcription_app_versions = re.findall(
            r'^[ \t]*version\s*=\s*["\x27]([^"\x27]+)["\x27]\s*,?\s*$',
            transcription_main,
            re.MULTILINE,
        )
        if len(transcription_app_versions) != 1:
            fail(
                f"{label}: transcription-service/app/main.py must define exactly one "
                f"FastAPI version; found {len(transcription_app_versions)}."
            )
        parse_version(
            transcription_app_versions[0],
            "transcription-service/app/main.py FastAPI version",
        )

        actual_service_versions = {
            "client": client_version,
            "server": server_version,
            "transcription-service": transcription_version,
        }
        for service, actual_version in actual_service_versions.items():
            manifest_version = services[service]
            if actual_version != manifest_version:
                fail(
                    f"{label}: version.json services.{service} ({manifest_version}) "
                    f"does not match its package manifest ({actual_version})."
                )


        if transcription_app_versions[0] != services["transcription-service"]:
            fail(
                f"{label}: transcription-service/app/main.py FastAPI version "
                f"({transcription_app_versions[0]}) does not match "
                f"version.json services.transcription-service "
                f"({services['transcription-service']})."
            )
        return version
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        fail(f"{label}: invalid metadata: {exc}")


def validate_patch_increment(
    previous: str,
    current: str,
    label: str,
    allow_patch_jump: bool = False,
) -> None:
    previous_parts = parse_version(previous, f"{label}: parent VERSION")
    current_parts = parse_version(current, f"{label}: commit VERSION")
    expected = (previous_parts[0], previous_parts[1], previous_parts[2] + 1)
    if allow_patch_jump:
        if (
            current_parts[0] == previous_parts[0]
            and current_parts[1] == previous_parts[1]
            and current_parts[2] > previous_parts[2]
        ):
            return
    elif current_parts == expected:
        return
    fail(
        f"{label}: platform version must "
        f"{'advance the patch without changing major/minor' if allow_patch_jump else 'increment the patch by exactly one'}; "
        f"expected {'.'.join(map(str, expected))}, got {current}."
    )


def git_text(*args: str, allow_failure: bool = False) -> str:
    result = subprocess.run(
        ["git", *args],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        if allow_failure:
            return ""
        detail = result.stderr.strip() or result.stdout.strip()
        fail(f"git {' '.join(args)} failed: {detail}")
    return result.stdout


def check_staged() -> None:
    staged = set(git_text("diff", "--cached", "--name-only", "--no-renames").splitlines())
    missing = [path for path in REQUIRED_COMMIT_FILES if path not in staged]
    if missing:
        fail("Every commit must stage: " + ", ".join(missing) + ".")

    current = validate_snapshot(
        lambda path: git_text("show", f":{path}"),
        "staged index",
    )
    head = git_text("rev-parse", "--verify", "HEAD", allow_failure=True).strip()
    if head:
        previous = git_text("show", f"{head}:VERSION").strip()
        validate_patch_increment(previous, current, "staged commit")
    print(f"Commit metadata valid: platform {current}.")


def check_commit_range(commit_range: str, allow_patch_jump: bool = False) -> None:
    commits = git_text(
        "rev-list", "--reverse", "--no-merges", commit_range
    ).splitlines()

    for commit in commits:
        label = f"commit {commit[:12]}"
        changed = set(
            git_text(
                "diff-tree",
                "--root",
                "--no-commit-id",
                "--name-only",
                "-r",
                commit,
            ).splitlines()
        )
        missing = [path for path in REQUIRED_COMMIT_FILES if path not in changed]
        if missing:
            fail(f"{label} is missing required changed files: {', '.join(missing)}.")

        current = validate_snapshot(
            lambda path, ref=commit: git_text("show", f"{ref}:{path}"),
            label,
        )
        parents = git_text("rev-list", "--parents", "-n", "1", commit).split()
        if len(parents) > 1:
            previous = git_text("show", f"{parents[1]}:VERSION").strip()
            validate_patch_increment(
                previous, current, label,
                allow_patch_jump=allow_patch_jump and len(commits) == 1,
            )

    head = git_text("rev-parse", "HEAD").strip()
    validate_snapshot(
        lambda path: git_text("show", f"{head}:{path}"),
        "checked-out HEAD",
    )
    print(
        f"Commit metadata valid: checked {len(commits)} non-merge commit(s) "
        "and the checked-out snapshot."
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true", help="validate the Git index before commit")
    group.add_argument("--commits", metavar="RANGE", help="validate each non-merge commit in a Git range")
    parser.add_argument(
        "--allow-patch-jump",
        action="store_true",
        help="Allow a greater patch increase only for a single-commit squash-merge push.",
    )
    args = parser.parse_args()

    try:
        if args.staged:
            if args.allow_patch_jump:
                parser.error("--allow-patch-jump can only be used with --commits.")
            check_staged()
        else:
            check_commit_range(args.commits, allow_patch_jump=args.allow_patch_jump)
    except MetadataError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
