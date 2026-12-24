from __future__ import annotations

import json
import sys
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
        "server/app/main.py": '_VERSION = "0.5.3"\n',
        "transcription-service/app/main.py": 'version = "0.3.0",\n',
    }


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
        snapshot["server/app/main.py"] = '_VERSION = "0.5.2"\n'
        self.assert_snapshot_invalid(snapshot, "does not match platform VERSION")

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


if __name__ == "__main__":
    unittest.main()
