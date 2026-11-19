import asyncio
from dataclasses import replace
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from google.cloud import firestore

from context_smuggler.adapters.briefings_firestore import FirestoreBriefingRepository
from context_smuggler.agent.schemas import Claim, MeetingBriefOutput
from context_smuggler.domain.models import Confidence, EvidenceSource
from context_smuggler.domain.records import BriefingRecord, Citation, PublicationStatus


@pytest.fixture
def record() -> BriefingRecord:
    now = datetime(2026, 10, 6, tzinfo=UTC)
    claim = Claim(text="Review the launch", evidence_ids=("event",), confidence=Confidence.HIGH)
    return BriefingRecord(
        briefing_id="briefing-1",
        owner_id="owner",
        event_instance_key="recurring-event:occurrence",
        event_id="event",
        version=1,
        generated_at=now,
        source_fingerprint="fingerprint",
        output=MeetingBriefOutput(
            title="Launch review",
            why=(claim,),
            attendees=(),
            history=(),
            decisions=(),
            open_questions=(),
            commitments=(),
            relevant_materials=(),
            talking_points=(claim,),
            uncertainties=(),
            source_coverage=(EvidenceSource.CALENDAR,),
            short_summary=claim.text,
            short_summary_evidence_ids=("event",),
        ),
        evidence=(),
        citations=(Citation("event", EvidenceSource.CALENDAR, "google", "Launch", "", now),),
        missing_sources=(),
        publication_status=PublicationStatus.NOT_ATTEMPTED,
        calendar_description="",
    )


@pytest.fixture(autouse=True)
def bypass_transaction_transport(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(firestore, "async_transactional", lambda operation: operation)


def test_version_and_pointer_are_written_together_and_can_be_read(record: BriefingRecord) -> None:
    client = MagicMock()
    event = client.collection.return_value.document.return_value
    version_doc = event.collection.return_value.document.return_value
    event.get = AsyncMock(return_value=MagicMock(exists=False))
    transaction = client.transaction.return_value
    repository = FirestoreBriefingRepository(client)

    assert asyncio.run(repository.save_briefing(replace(record, calendar_description="Raw notes")))
    event.get.assert_awaited_once_with(transaction=transaction)
    transaction.set.assert_called_once_with(event, {"version": 1})
    assert transaction.create.call_args.args[0] is version_doc
    payload = transaction.create.call_args.args[1]
    assert payload["schema_version"] == 1

    event.get.return_value = MagicMock(exists=True, to_dict=lambda: {"version": 1})
    version_doc.get = AsyncMock(return_value=MagicMock(to_dict=lambda: payload))
    assert asyncio.run(repository.current_briefing(record.owner_id, record.event_instance_key)) == (
        record
    )
    version_doc.get.assert_awaited_once()

    with pytest.raises(ValueError, match="does not match its owner"):
        asyncio.run(repository.current_briefing("different-owner", record.event_instance_key))
    calls = client.collection.return_value.document.call_args_list
    assert calls[-1] != calls[-2]


def test_already_saved_version_does_not_overwrite_head(record: BriefingRecord) -> None:
    client = MagicMock()
    event = client.collection.return_value.document.return_value
    event.get = AsyncMock(return_value=MagicMock(exists=True, to_dict=lambda: {"version": 1}))
    transaction = client.transaction.return_value

    assert not asyncio.run(FirestoreBriefingRepository(client).save_briefing(record))
    transaction.create.assert_not_called()
    transaction.set.assert_not_called()
