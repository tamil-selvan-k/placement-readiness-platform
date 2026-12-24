"""Regression tests for scripts/check_commit_metadata.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "check_commit_metadata.py"


def git(repository: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


class CommitMetadataCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.repository = Path(self.temporary_directory.name)
        git(self.repository, "init", "-q")
        git(self.repository, "config", "user.name", "Metadata Tests")
        git(self.repository, "config", "user.email", "metadata-tests@example.invalid")
        self.write_metadata("0.5.1", "0.5.1", "0.5.1")
        git(self.repository, "add", ".")
        git(self.repository, "commit", "-qm", "initial valid metadata")

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def write_metadata(self, version: str, json_version: str, progress_version: str) -> None:
        (self.repository / "VERSION").write_text(f"{version}\n", encoding="utf-8")
        (self.repository / "version.json").write_text(
            json.dumps({"version": json_version}) + "\n", encoding="utf-8"
        )
        (self.repository / "progress.md").write_text(
            f"# Progress\n> **Platform version:** {progress_version} | **SRS:** 1.3\n",
            encoding="utf-8",
        )

    def run_validator(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=self.repository,
            capture_output=True,
            text=True,
            check=False,
        )

    def stage_next_version(
        self,
        version: str,
        json_version: str | None = None,
        progress_version: str | None = None,
    ) -> None:
        self.write_metadata(version, json_version or version, progress_version or version)
        git(self.repository, "add", "VERSION", "version.json", "progress.md")

    def commit_next_version(
        self,
        version: str,
        json_version: str | None = None,
        progress_version: str | None = None,
    ) -> None:
        self.stage_next_version(version, json_version, progress_version)
        git(self.repository, "commit", "-qm", f"metadata {version}")

    def test_staged_valid_next_patch_passes(self) -> None:
        self.stage_next_version("0.5.2")
        result = self.run_validator("--staged")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_staged_missing_metadata_is_rejected(self) -> None:
        (self.repository / "notes.txt").write_text("change\n", encoding="utf-8")
        git(self.repository, "add", "notes.txt")
        result = self.run_validator("--staged")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("progress.md", result.stderr)

    def test_staged_requires_each_metadata_file_independently(self) -> None:
        required_files = ("progress.md", "VERSION", "version.json")
        for missing_file in required_files:
            with self.subTest(missing_file=missing_file):
                git(self.repository, "reset", "--hard", "HEAD")
                self.write_metadata("0.5.2", "0.5.2", "0.5.2")
                staged_files = [path for path in required_files if path != missing_file]
                git(self.repository, "add", *staged_files)

                result = self.run_validator("--staged")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(missing_file, result.stderr)

    def test_staged_mismatch_between_version_files_is_rejected(self) -> None:
        self.stage_next_version("0.5.2", json_version="0.5.3")
        result = self.run_validator("--staged")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("version.json", result.stderr)

    def test_staged_progress_mismatch_is_rejected(self) -> None:
        self.stage_next_version("0.5.2", progress_version="0.5.0")
        result = self.run_validator("--staged")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("progress.md platform version", result.stderr)

    def test_staged_patch_must_advance_exactly_once(self) -> None:
        self.stage_next_version("0.5.3")
        result = self.run_validator("--staged")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("advance exactly once", result.stderr)

    def test_range_accepts_multiple_valid_commits(self) -> None:
        base = git(self.repository, "rev-parse", "HEAD")
        self.commit_next_version("0.5.2")
        self.commit_next_version("0.5.3")
        head = git(self.repository, "rev-parse", "HEAD")
        result = self.run_validator("--range", f"{base}..{head}")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("2 commit(s)", result.stdout)

    def test_range_allows_squash_commit_patch_jump_only_when_requested(self) -> None:
        base = git(self.repository, "rev-parse", "HEAD")
        self.commit_next_version("0.5.4")
        head = git(self.repository, "rev-parse", "HEAD")

        strict_result = self.run_validator("--range", f"{base}..{head}")
        self.assertNotEqual(strict_result.returncode, 0)
        self.assertIn("advance exactly once", strict_result.stderr)

        squash_result = self.run_validator("--range", f"{base}..{head}", "--allow-patch-jump")
        self.assertEqual(squash_result.returncode, 0, squash_result.stderr)

    def test_range_rejects_bad_intermediate_commit_even_if_tip_is_valid(self) -> None:
        base = git(self.repository, "rev-parse", "HEAD")
        self.commit_next_version("0.5.2", progress_version="0.5.0")
        self.commit_next_version("0.5.3")
        head = git(self.repository, "rev-parse", "HEAD")
        result = self.run_validator("--range", f"{base}..{head}")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("progress.md platform version", result.stderr)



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
