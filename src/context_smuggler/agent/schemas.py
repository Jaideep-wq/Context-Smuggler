"""Strict structured output accepted from fake or ADK/Gemini synthesis."""

from pydantic import BaseModel, ConfigDict, Field

from context_smuggler.domain.models import Confidence, EvidenceSource


class Claim(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str = Field(min_length=1, max_length=500)
    evidence_ids: tuple[str, ...] = Field(min_length=1, max_length=5)
    confidence: Confidence


class MeetingBriefOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str = Field(min_length=1, max_length=200)
    why: tuple[Claim, ...] = Field(min_length=1, max_length=3)
    attendees: tuple[Claim, ...] = Field(min_length=1, max_length=20)
    history: tuple[Claim, ...] = Field(max_length=8)
    decisions: tuple[Claim, ...] = Field(max_length=8)
    open_questions: tuple[Claim, ...] = Field(max_length=8)
    commitments: tuple[Claim, ...] = Field(max_length=8)
    relevant_materials: tuple[Claim, ...] = Field(max_length=8)
    talking_points: tuple[Claim, ...] = Field(min_length=1, max_length=8)
    uncertainties: tuple[str, ...] = Field(max_length=8)
    source_coverage: tuple[EvidenceSource, ...]
    short_summary: str = Field(min_length=1, max_length=500)
    short_summary_evidence_ids: tuple[str, ...] = Field(min_length=1, max_length=5)
