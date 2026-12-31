from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import check_commit_metadata as checker  # noqa: E402


def valid_snapshot() -> dict[str, str]:
    tick = chr(96)
    version_data = {
        "version": "0.5.3",
        "srs_version": "1.3",
        "schema_version": "1.3.2",
        "release_phase": "Phase 15",
        "services": {
            "client": "0.1.0",
            "server": "0.5.0",
            "transcription-service": "0.3.0",
        },
    }
    return {
        "VERSION": "0.5.3\n",
        "version.json": json.dumps(version_data),
        "progress.md": (
            "> **Platform version:** 0.5.3 | **SRS:** 1.3 | "
            "**Schema:** 1.3.2 | **Phase:** 15\n\n"
            + "### client — " + tick + "0.1.0" + tick + " — Client\n"
            + "### server — " + tick + "0.5.0" + tick + " — Server\n"
            + "### transcription-service — " + tick + "0.3.0" + tick
            + " — Transcription\n"
        ),
        "client/package.json": json.dumps({"version": "0.1.0"}),
        "server/pyproject.toml": '[project]\nname = "server"\nversion = "0.5.0"\n',
        "transcription-service/pyproject.toml": (
            '[project]\nname = "transcription"\nversion = "0.3.0"\n'
        ),
        "server/app/main.py": (
            "from fastapi import FastAPI\n"
            '_VERSION = "0.5.3"\n'
            "app = FastAPI(version=_VERSION)\n"
            "async def health():\n"
            '    return {"version": _VERSION}\n'
        ),
        "transcription-service/app/main.py": 'version = "0.3.0",\n',
    }


def dynamic_server_main() -> str:
    return (
        "from fastapi import FastAPI\n"
        "from app.version import get_platform_version\n"
        "PLATFORM_VERSION = get_platform_version()\n"
        "app = FastAPI(version=PLATFORM_VERSION)\n"
        "async def health():\n"
        '    return {"version": PLATFORM_VERSION}\n'
    )


class SnapshotValidationTests(unittest.TestCase):
    def assert_snapshot_invalid(self, snapshot: dict[str, str], expected: str) -> None:
        with self.assertRaisesRegex(checker.MetadataError, expected):
            checker.validate_snapshot(snapshot.__getitem__, "test snapshot")

    def test_consistent_snapshot_passes(self) -> None:
        snapshot = valid_snapshot()
        self.assertEqual(
            checker.validate_snapshot(snapshot.__getitem__, "test snapshot"),
            "0.5.3",
        )

    def test_platform_version_must_match_version_json(self) -> None:
        snapshot = valid_snapshot()
        snapshot["version.json"] = snapshot["version.json"].replace("0.5.3", "0.5.2")
        self.assert_snapshot_invalid(snapshot, "does not match version.json")

    def test_platform_version_must_match_progress(self) -> None:
        snapshot = valid_snapshot()
        snapshot["progress.md"] = snapshot["progress.md"].replace(
            "Platform version:** 0.5.3", "Platform version:** 0.5.2"
        )
        self.assert_snapshot_invalid(snapshot, "progress.md platform version")

    def test_schema_and_phase_must_match_progress(self) -> None:
        snapshot = valid_snapshot()
        data = json.loads(snapshot["version.json"])
        data["schema_version"] = "1.3"
        snapshot["version.json"] = json.dumps(data)
        self.assert_snapshot_invalid(snapshot, "schema_version")

    def test_progress_service_versions_must_match_manifest(self) -> None:
        snapshot = valid_snapshot()
        snapshot["progress.md"] = snapshot["progress.md"].replace(
            "server — " + chr(96) + "0.5.0" + chr(96),
            "server — " + chr(96) + "0.5.1" + chr(96),
        )
        self.assert_snapshot_invalid(snapshot, "progress.md server version")

    def test_package_manifest_must_match_service_version(self) -> None:
        snapshot = valid_snapshot()
        snapshot["client/package.json"] = json.dumps({"version": "0.2.0"})
        self.assert_snapshot_invalid(snapshot, "does not match its package manifest")

    def test_api_version_must_match_platform_version(self) -> None:
        snapshot = valid_snapshot()
        snapshot["server/app/main.py"] = snapshot["server/app/main.py"].replace(
            '_VERSION = "0.5.3"', '_VERSION = "0.5.2"'
        )
        self.assert_snapshot_invalid(snapshot, "does not match platform VERSION")

    def test_dynamic_server_version_source_passes(self) -> None:
        snapshot = valid_snapshot()
        snapshot["server/app/main.py"] = dynamic_server_main()
        self.assertEqual(
            checker.validate_snapshot(snapshot.__getitem__, "dynamic snapshot"),
            "0.5.3",
        )

    def test_server_version_must_load_from_canonical_version_file(self) -> None:
        snapshot = valid_snapshot()
        snapshot["server/app/main.py"] = dynamic_server_main().replace(
            "PLATFORM_VERSION = get_platform_version()",
            'PLATFORM_VERSION = "0.5.3"',
        )
        self.assert_snapshot_invalid(snapshot, "must be loaded by calling get_platform_version")

    def test_openapi_must_use_platform_version(self) -> None:
        snapshot = valid_snapshot()
        snapshot["server/app/main.py"] = dynamic_server_main().replace(
            "FastAPI(version=PLATFORM_VERSION)", "FastAPI()"
        )
        self.assert_snapshot_invalid(snapshot, "FastAPI/OpenAPI version")

    def test_health_must_use_platform_version(self) -> None:
        snapshot = valid_snapshot()
        snapshot["server/app/main.py"] = dynamic_server_main().replace(
            '"version": PLATFORM_VERSION', '"version": "0.5.3"'
        )
        self.assert_snapshot_invalid(snapshot, "/health version")

    def test_transcription_api_version_must_match_service_version(self) -> None:
        snapshot = valid_snapshot()
        snapshot["transcription-service/app/main.py"] = 'version = "0.3.1",\n'
        self.assert_snapshot_invalid(
            snapshot,
            "transcription-service/app/main.py FastAPI version",
        )

class PatchIncrementTests(unittest.TestCase):
    def test_exact_patch_increment_passes(self) -> None:
        checker.validate_patch_increment("0.5.2", "0.5.3", "test commit")

    def test_patch_increment_cannot_be_skipped(self) -> None:
        with self.assertRaisesRegex(checker.MetadataError, "expected 0.5.3"):
            checker.validate_patch_increment("0.5.2", "0.5.4", "test commit")

    def test_minor_or_major_increment_is_not_a_patch_increment(self) -> None:
        for current in ("0.6.0", "1.0.0", "0.5.2"):
            with self.subTest(current=current):
                with self.assertRaises(checker.MetadataError):
                    checker.validate_patch_increment("0.5.2", current, "test commit")

    def test_invalid_semver_is_rejected(self) -> None:
        with self.assertRaisesRegex(checker.MetadataError, "MAJOR.MINOR.PATCH"):
            checker.validate_patch_increment("0.5", "0.5.3", "test commit")

    def test_single_squash_push_can_advance_multiple_patch_versions(self) -> None:
        checker.validate_patch_increment("0.5.4", "0.5.7", "squash", allow_patch_jump=True)

    def test_patch_jump_cannot_change_major_or_minor(self) -> None:
        for current in ("0.6.0", "1.0.0", "0.5.2"):
            with self.subTest(current=current):
                with self.assertRaises(checker.MetadataError):
                    checker.validate_patch_increment(
                        "0.5.3", current, "squash", allow_patch_jump=True
                    )



def git(repository: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


class InstallHooksLauncherTests(unittest.TestCase):
    """Verify hook installation from the main checkout and linked worktrees."""

    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.temporary_root = Path(self.temporary_directory.name)
        self.repository = self.temporary_root / "repository"
        self.worktree = self.temporary_root / "linked-worktree"
        scripts = self.repository / "scripts"
        scripts.mkdir(parents=True)

        git(self.temporary_root, "init", "-q", str(self.repository))
        git(self.repository, "config", "user.name", "Install Hook Tests")
        git(self.repository, "config", "user.email", "install-hooks@example.invalid")

        installer_source = Path(__file__).resolve().parents[1] / "install-hooks.sh"
        (scripts / "install-hooks.sh").write_text(
            installer_source.read_text(encoding="utf-8"), encoding="utf-8"
        )
        (scripts / "pre-commit").write_text(
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            'REPO_ROOT="$(git rev-parse --show-toplevel)"\n'
            'printf "%s\\n" "$REPO_ROOT" >> "$REPO_ROOT/hook-invocations.log"\n',
            encoding="utf-8",
        )
        git(self.repository, "add", ".")
        git(self.repository, "commit", "-qm", "initial hook scripts")

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def install_hook_from(self, worktree: Path) -> Path:
        subprocess.run(
            ["bash", str(worktree / "scripts" / "install-hooks.sh")],
            cwd=self.temporary_root,
            check=True,
            capture_output=True,
            text=True,
        )
        hooks_directory = git(
            worktree, "rev-parse", "--path-format=absolute", "--git-path", "hooks"
        )
        return Path(hooks_directory) / "pre-commit"

    def run_hook_from(self, worktree: Path, hook_path: Path) -> None:
        subprocess.run(
            [str(hook_path)],
            cwd=worktree,
            check=True,
            capture_output=True,
            text=True,
        )

    def test_launcher_survives_linked_worktree_removal(self) -> None:
        main_hook = self.install_hook_from(self.repository)
        self.assertTrue(main_hook.is_file())
        self.assertTrue(main_hook.stat().st_mode & 0o111)
        self.assertFalse(main_hook.is_symlink())

        self.run_hook_from(self.repository, main_hook)
        main_log = self.repository / "hook-invocations.log"
        self.assertEqual(main_log.read_text(encoding="utf-8").splitlines(), [str(self.repository)])

        git(
            self.repository,
            "worktree",
            "add",
            "-q",
            "-b",
            "linked-worktree",
            str(self.worktree),
        )
        worktree_hook = self.install_hook_from(self.worktree)
        self.assertEqual(main_hook, worktree_hook)
        self.assertFalse(worktree_hook.is_symlink())

        self.run_hook_from(self.worktree, worktree_hook)
        worktree_log = self.worktree / "hook-invocations.log"
        self.assertEqual(
            worktree_log.read_text(encoding="utf-8").splitlines(), [str(self.worktree)]
        )

        git(self.repository, "worktree", "remove", "-f", str(self.worktree))
        self.assertFalse(self.worktree.exists())

        self.run_hook_from(self.repository, main_hook)
        self.assertEqual(
            main_log.read_text(encoding="utf-8").splitlines(),
            [str(self.repository), str(self.repository)],
        )


if __name__ == "__main__":
    unittest.main()
