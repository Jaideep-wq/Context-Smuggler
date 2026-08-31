"""Autonomous, idempotent synthetic meeting briefing workflow."""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta

from context_smuggler.agent.synthesis import Synthesizer
from context_smuggler.domain.calendar_block import MalformedManagedBlock
from context_smuggler.domain.connectors import ConnectorRegistry
from context_smuggler.domain.eligibility import classify_event
from context_smuggler.domain.models import CalendarEvent
from context_smuggler.domain.records import (
    AuditEntry,
    BriefingJob,
    BriefingRecord,
    JobTrigger,
    PublicationStatus,
)
from context_smuggler.domain.state import TERMINAL_STATES, JobState
from context_smuggler.mock_workspace.clock import FakeClock
from context_smuggler.mock_workspace.queue import FakeTaskQueue, ScheduledTask
from context_smuggler.mock_workspace.repository import InMemoryRepository
from context_smuggler.mock_workspace.scenario import SyntheticWorkspace
from context_smuggler.services.publisher import ManagedBlockPublisher, PublicationConflict
from context_smuggler.services.retrieval import RetrievalResult, Retriever
from context_smuggler.services.validation import validate_briefing_with_safe_summary


def _event_revision(event: CalendarEvent) -> str:
    if event.etag is not None:
        return event.etag
    values = (
        event.title,
        event.description,
        event.start_at.isoformat(),
        event.end_at.isoformat(),
        event.status.value,
        event.self_response_status.value,
        *(attendee.email for attendee in event.attendees),
    )
    return hashlib.sha256("\n".join(values).encode()).hexdigest()


def _audit_event_ref(owner_id: str, instance_key: str) -> str:
    """Return an opaque audit identifier instead of a provider event ID."""

    return "audit_evt_" + hashlib.sha256(f"{owner_id}|{instance_key}".encode()).hexdigest()[:16]


class BriefingWorkflow:
    def __init__(
        self,
        *,
        owner_id: str,
        base_url: str,
        briefing_lead_minutes: int,
        lookahead_hours: int,
        workspace: SyntheticWorkspace,
        connectors: ConnectorRegistry,
        clock: FakeClock,
        queue: FakeTaskQueue,
        repository: InMemoryRepository,
        synthesizer: Synthesizer,
    ) -> None:
        self.owner_id = owner_id
        self.base_url = base_url.rstrip("/")
        self.briefing_lead_minutes = briefing_lead_minutes
        self.lookahead_hours = lookahead_hours
        self.workspace = workspace
        self.clock = clock
        self.queue = queue
        self.repository = repository
        self.synthesizer = synthesizer
        self.retriever = Retriever(connectors)
        self.publisher = ManagedBlockPublisher(workspace)

    async def reconcile(self) -> tuple[BriefingJob, ...]:
        now = self.clock.now()
        events = await self.workspace.list_events(
            starts_after=now,
            starts_before=now + timedelta(hours=self.lookahead_hours),
        )
        discovered: list[BriefingJob] = []
        for event in events:
            decision = classify_event(event)
            key = f"{self.owner_id}|{event.instance_key}|initial|{decision.reason.value}"
            due_at = max(now, event.start_at - timedelta(minutes=self.briefing_lead_minutes))
            event_revision = _event_revision(event)
            job = self._job(
                event=event,
                idempotency_key=key,
                trigger=JobTrigger.INITIAL,
                source_fingerprint="pending",
                due_at=due_at,
            )
            job.eligibility_reason = decision.reason
            stored, created = self.repository.add_job(job)
            discovered.append(stored)
            if not created:
                if stored.state is JobState.SCHEDULED and (
                    stored.due_at != due_at or stored.event_revision != event_revision
                ):
                    stored.due_at = due_at
                    stored.event_revision = event_revision
                    self.queue.reschedule(
                        ScheduledTask(
                            task_id=stored.idempotency_key,
                            job_id=stored.job_id,
                            due_at=due_at,
                        )
                    )
                    self.repository.audit(
                        AuditEntry(
                            occurred_at=now,
                            action="event_rescheduled",
                            job_id=stored.job_id,
                            event_id=_audit_event_ref(self.owner_id, event.instance_key),
                        )
                    )
                continue
            self.repository.audit(
                AuditEntry(
                    occurred_at=now,
                    action="event_discovered",
                    job_id=stored.job_id,
                    event_id=_audit_event_ref(self.owner_id, event.instance_key),
                    reason_code=decision.reason.value,
                )
            )
            if not decision.eligible:
                stored.transition(JobState.SKIPPED)
                continue
            stored.transition(JobState.SCHEDULED)
            self.queue.enqueue(
                ScheduledTask(
                    task_id=stored.idempotency_key, job_id=stored.job_id, due_at=stored.due_at
                )
            )
        return tuple(discovered)

    async def run_due(self) -> tuple[BriefingRecord, ...]:
        briefings: list[BriefingRecord] = []
        for task in self.queue.pop_due(self.clock.now()):
            briefing = await self.run_job(task.job_id)
            if briefing is not None:
                briefings.append(briefing)
        return tuple(briefings)

    async def run_job(self, job_id: str) -> BriefingRecord | None:
        job = self.repository.get_job(job_id)
        if job.state in TERMINAL_STATES:
            return self.repository.current_briefing(job.event_instance_key)
        event = self.workspace.event
        decision = classify_event(event)
        if not decision.eligible:
            job.transition(JobState.CANCELLED)
            return None

        job.attempt_count += 1
        job.transition(JobState.RETRIEVING)
        try:
            retrieval = await self.retriever.retrieve(event)
            job.source_fingerprint = retrieval.fingerprint
            job.missing_sources = retrieval.missing_sources
            previous = self.repository.current_briefing(event.instance_key)
            published = self.repository.published_briefing(event.instance_key)
            if (
                previous
                and previous.source_fingerprint == retrieval.fingerprint
                and previous.publication_status is not PublicationStatus.FAILED
            ):
                job.transition(JobState.READY)
                self.repository.audit(
                    AuditEntry(
                        occurred_at=self.clock.now(),
                        action="refresh_no_change",
                        job_id=job.job_id,
                        event_id=_audit_event_ref(self.owner_id, event.instance_key),
                    )
                )
                return previous

            job.transition(JobState.SYNTHESIZING)
            output = await self.synthesizer.synthesize(
                event=event,
                retrieval=retrieval,
                job_id=job.job_id,
            )
            latest_after_synthesis = self.workspace.event
            latest_after_synthesis_decision = classify_event(latest_after_synthesis)
            if (
                _event_revision(latest_after_synthesis) != _event_revision(event)
                and latest_after_synthesis_decision.eligible
                and not latest_after_synthesis_decision.calendar_publishable
            ):
                self.repository.audit(
                    AuditEntry(
                        occurred_at=self.clock.now(),
                        action="status_changed_during_synthesis",
                        job_id=job.job_id,
                        event_id=_audit_event_ref(
                            self.owner_id,
                            latest_after_synthesis.instance_key,
                        ),
                        reason_code=latest_after_synthesis_decision.reason.value,
                    )
                )
                event = latest_after_synthesis
                retrieval = await self.retriever.retrieve(event)
                job.source_fingerprint = retrieval.fingerprint
                job.missing_sources = retrieval.missing_sources
                output = await self.synthesizer.synthesize(
                    event=event,
                    retrieval=retrieval,
                    job_id=job.job_id,
                )
            validated = validate_briefing_with_safe_summary(
                output,
                retrieval.evidence,
                missing_sources=retrieval.missing_sources,
                searched_sources=retrieval.searched_sources,
            )
            output = validated.output
            citations = validated.citations
            version = self.repository.next_version(event.instance_key)
            briefing_id = self._briefing_id(event, retrieval, version)
            publication_status = PublicationStatus.NOT_ATTEMPTED
            latest_event = self.workspace.event
            latest_decision = classify_event(latest_event)
            if not latest_decision.eligible:
                job.transition(JobState.CANCELLED)
                self.repository.audit(
                    AuditEntry(
                        occurred_at=self.clock.now(),
                        action="event_ineligible_before_publish",
                        job_id=job.job_id,
                        event_id=_audit_event_ref(self.owner_id, latest_event.instance_key),
                        reason_code=latest_decision.reason.value,
                    )
                )
                return None

            calendar_description = latest_event.description
            if not latest_decision.calendar_publishable:
                self.repository.audit(
                    AuditEntry(
                        occurred_at=self.clock.now(),
                        action="calendar_publication_suppressed",
                        job_id=job.job_id,
                        event_id=_audit_event_ref(self.owner_id, latest_event.instance_key),
                        reason_code=latest_decision.reason.value,
                    )
                )
            elif _event_revision(latest_event) != _event_revision(event):
                publication_status = PublicationStatus.FAILED
            else:
                try:
                    publication = self.publisher.publish(
                        event=latest_event,
                        output=output,
                        briefing_url=f"{self.base_url}/briefings/{briefing_id}",
                        generated_at=self.clock.now(),
                        expected_previous_description=(
                            published.calendar_description if published is not None else None
                        ),
                    )
                    publication_status = publication.status
                    calendar_description = publication.description
                except (MalformedManagedBlock, PublicationConflict):
                    publication_status = PublicationStatus.FAILED

            record = BriefingRecord(
                briefing_id=briefing_id,
                owner_id=self.owner_id,
                event_instance_key=event.instance_key,
                event_id=event.event_id,
                version=version,
                generated_at=self.clock.now(),
                source_fingerprint=retrieval.fingerprint,
                output=output,
                evidence=retrieval.evidence,
                citations=citations,
                missing_sources=retrieval.missing_sources,
                publication_status=publication_status,
                calendar_description=calendar_description,
            )
            self.repository.save_briefing(record)
            if retrieval.missing_sources or publication_status is PublicationStatus.FAILED:
                job.transition(JobState.PARTIALLY_COMPLETE)
            else:
                job.transition(JobState.READY)
            self._audit_ready(job, retrieval, record, validated.removed_claim_count)
            return record
        except Exception as error:
            job.error_code = type(error).__name__
            if job.state not in TERMINAL_STATES:
                job.transition(JobState.FAILED)
            self.repository.audit(
                AuditEntry(
                    occurred_at=self.clock.now(),
                    action="job_failed",
                    job_id=job.job_id,
                    event_id=_audit_event_ref(self.owner_id, event.instance_key),
                    reason_code=job.error_code,
                )
            )
            raise

    async def refresh(
        self,
        *,
        event: CalendarEvent,
        trigger: JobTrigger,
    ) -> BriefingRecord | None:
        retrieval = await self.retriever.retrieve(event)
        current = self.repository.current_briefing(event.instance_key)
        if (
            current
            and current.source_fingerprint == retrieval.fingerprint
            and current.publication_status is not PublicationStatus.FAILED
        ):
            self.repository.audit(
                AuditEntry(
                    occurred_at=self.clock.now(),
                    action="refresh_no_change",
                    event_id=_audit_event_ref(self.owner_id, event.instance_key),
                )
            )
            return current
        prior_version = current.briefing_id if current is not None else "none"
        key = (
            f"{self.owner_id}|{event.instance_key}|{trigger.value}|"
            f"{prior_version}|{retrieval.fingerprint}"
        )
        job = self._job(
            event=event,
            idempotency_key=key,
            trigger=trigger,
            source_fingerprint=retrieval.fingerprint,
            due_at=self.clock.now(),
        )
        stored, created = self.repository.add_job(job)
        if created:
            stored.transition(JobState.REFRESHING)
            self.queue.enqueue(
                ScheduledTask(
                    task_id=stored.idempotency_key,
                    job_id=stored.job_id,
                    due_at=stored.due_at,
                )
            )
        results = await self.run_due()
        return results[-1] if results else self.repository.current_briefing(event.instance_key)

    def _job(
        self,
        *,
        event: CalendarEvent,
        idempotency_key: str,
        trigger: JobTrigger,
        source_fingerprint: str,
        due_at: datetime,
    ) -> BriefingJob:
        job_id = "job_" + hashlib.sha256(idempotency_key.encode()).hexdigest()[:16]
        return BriefingJob(
            job_id=job_id,
            idempotency_key=idempotency_key,
            owner_id=self.owner_id,
            event_instance_key=event.instance_key,
            event_id=event.event_id,
            trigger=trigger,
            source_fingerprint=source_fingerprint,
            due_at=due_at,
            event_revision=_event_revision(event),
        )

    def _briefing_id(
        self,
        event: CalendarEvent,
        retrieval: RetrievalResult,
        version: int,
    ) -> str:
        value = f"{event.instance_key}|{retrieval.fingerprint}|{version}"
        return "brief_" + hashlib.sha256(value.encode()).hexdigest()[:16]

    def _audit_ready(
        self,
        job: BriefingJob,
        retrieval: RetrievalResult,
        record: BriefingRecord,
        removed_claim_count: int,
    ) -> None:
        self.repository.audit(
            AuditEntry(
                occurred_at=self.clock.now(),
                action="briefing_ready",
                job_id=job.job_id,
                event_id=_audit_event_ref(self.owner_id, job.event_instance_key),
                reason_code=job.state.value,
                counts={
                    "candidates": retrieval.diagnostics.candidate_count,
                    "retained": retrieval.diagnostics.retained_count,
                    "duplicates": retrieval.diagnostics.duplicate_count,
                    "irrelevant": retrieval.diagnostics.irrelevant_count,
                    "suspicious": retrieval.diagnostics.suspicious_count,
                    "citations": len(record.citations),
                    "removed_claims": removed_claim_count,
                },
            )
        )
