import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast

import pytest
from google.adk.agents import LlmAgent
from google.adk.models import Gemini
from google.genai import types

from context_smuggler.agent.synthesis import (
    AGENT_NAME,
    AdkGeminiSynthesizer,
    ModelSynthesisError,
    build_adk_app,
)
from context_smuggler.config import Settings
from context_smuggler.domain.models import (
    CalendarEvent,
    EventStatus,
    EvidenceRecord,
    EvidenceSource,
)
from context_smuggler.services.retrieval import (
    RetrievalDiagnostics,
    RetrievalResult,
    evidence_fingerprint,
)


def test_one_adk_agent_uses_required_gemini_model_and_structured_output() -> None:
    settings = Settings.model_validate(
        {"MODEL_MODE": "adk", "GOOGLE_CLOUD_PROJECT": "synthetic-project"}
    )

    app = build_adk_app(settings)
    root_agent = cast(LlmAgent, app.root_agent)

    assert root_agent.name == AGENT_NAME
    assert isinstance(root_agent.model, Gemini)
    assert root_agent.model.model == "gemini-3.5-flash"
    assert root_agent.mode == "chat"
    assert root_agent.tools == []
    assert root_agent.output_schema is None
    assert root_agent.generate_content_config is not None
    assert root_agent.generate_content_config.temperature is None
    assert root_agent.generate_content_config.response_mime_type == "application/json"


class FakeSessionService:
    async def create_session(self, **kwargs: object) -> None:
        del kwargs


class FakeRunner:
    def __init__(self, payload: str) -> None:
        self.payload = payload
        self.session_service = FakeSessionService()

    async def run_async(self, **kwargs: object) -> AsyncIterator[object]:
        del kwargs
        yield SimpleNamespace(
            is_final_response=lambda: True,
            output=None,
            content=types.Content(role="model", parts=[types.Part(text=self.payload)]),
        )


def test_invalid_model_json_raises_safe_typed_error() -> None:
    starts_at = datetime(2026, 8, 30, 12, tzinfo=UTC)
    event = CalendarEvent(
        event_id="synthetic-event",
        calendar_id="primary",
        title="Synthetic launch review",
        description="Review launch readiness.",
        start_at=starts_at,
        end_at=starts_at + timedelta(hours=1),
        organizer_email="owner@example.test",
        attendees=(),
        status=EventStatus.CONFIRMED,
        source_url="https://calendar.google.com/calendar/event?eid=synthetic",
        etag="synthetic-etag",
    )
    evidence = (
        EvidenceRecord(
            evidence_id="cal_current_event",
            source=EvidenceSource.CALENDAR,
            title=event.title,
            excerpt="Calendar event for the synthetic launch review.",
            occurred_at=starts_at,
            source_url=event.source_url,
            revision=event.etag,
            metadata={"kind": "current_event"},
        ),
    )
    retrieval = RetrievalResult(
        evidence=evidence,
        missing_sources=(),
        fingerprint=evidence_fingerprint(
            event,
            evidence,
            (),
            (EvidenceSource.CALENDAR,),
        ),
        diagnostics=RetrievalDiagnostics(
            candidate_count=1,
            retained_count=1,
            duplicate_count=0,
            counts_by_source={
                source: int(source is EvidenceSource.CALENDAR) for source in EvidenceSource
            },
        ),
        searched_sources=(EvidenceSource.CALENDAR,),
    )
    synthesizer = object.__new__(AdkGeminiSynthesizer)
    synthesizer.runner = cast(Any, FakeRunner(json.dumps({"title": "incomplete"})))

    with pytest.raises(ModelSynthesisError, match="required schema"):
        asyncio.run(
            synthesizer.synthesize(
                event=event,
                retrieval=retrieval,
                job_id="job_safe_error",
            )
        )
