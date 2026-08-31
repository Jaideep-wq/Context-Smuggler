import json
from pathlib import Path
from typing import Any, cast


def load_manifest() -> dict[str, Any]:
    path = (
        Path(__file__).resolve().parents[2]
        / "mock_workspace"
        / "scenarios"
        / "apollo_launch_review"
        / "manifest.json"
    )
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


def test_apollo_manifest_is_synthetic_and_meeting_first() -> None:
    manifest = load_manifest()

    assert manifest["synthetic"] is True
    assert manifest["expected"]["briefing_type"] == "MEETING_BRIEF"
    assert len(manifest["primary_event"]["attendees"]) >= 2


def test_expected_evidence_ids_exist_in_fixture_sources() -> None:
    manifest = load_manifest()
    actual_ids = {
        item["evidence_id"]
        for source_name in ("calendar_history", "gmail", "drive")
        for item in manifest[source_name]
    }
    actual_ids.update(item["evidence_id"] for item in manifest["collaboration"]["items"])

    assert set(manifest["expected"]["required_evidence_ids"]) <= actual_ids
    assert set(manifest["expected"]["excluded_evidence_ids"]) <= actual_ids


def test_synthetic_drive_contains_a_labeled_meet_transcript() -> None:
    manifest = load_manifest()
    transcripts = [item for item in manifest["drive"] if item.get("kind") == "meet_transcript"]

    assert len(transcripts) == 1
    assert transcripts[0]["mime_type"] == "application/vnd.google-apps.document"
    assert transcripts[0]["artifact_type"] == "transcript"
    assert transcripts[0]["source_url"].startswith("https://drive.google.com/")


def test_manifest_selects_exactly_one_synthetic_collaboration_provider() -> None:
    collaboration = load_manifest()["collaboration"]

    assert collaboration["provider"] == "slack"
    assert collaboration["items"]
    assert all(item["provider"] == "slack" for item in collaboration["items"])


def test_calendar_update_contract_preserves_user_event() -> None:
    update_contract = load_manifest()["expected"]["calendar_update"]

    assert update_contract == {
        "managed_block_count": 1,
        "preserve_existing_description": True,
        "change_other_event_fields": False,
    }
