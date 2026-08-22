"""In-memory repositories with deterministic unique keys and versioning."""

from context_smuggler.domain.records import (
    AuditEntry,
    BriefingJob,
    BriefingRecord,
    PublicationStatus,
)


class InMemoryRepository:
    def __init__(self) -> None:
        self.jobs_by_id: dict[str, BriefingJob] = {}
        self.job_ids_by_key: dict[str, str] = {}
        self.briefings_by_id: dict[str, BriefingRecord] = {}
        self.current_briefing_id_by_event: dict[str, str] = {}
        self.published_briefing_id_by_event: dict[str, str] = {}
        self.audit_entries: list[AuditEntry] = []

    def add_job(self, job: BriefingJob) -> tuple[BriefingJob, bool]:
        existing_id = self.job_ids_by_key.get(job.idempotency_key)
        if existing_id is not None:
            return self.jobs_by_id[existing_id], False
        self.jobs_by_id[job.job_id] = job
        self.job_ids_by_key[job.idempotency_key] = job.job_id
        return job, True

    def get_job(self, job_id: str) -> BriefingJob:
        return self.jobs_by_id[job_id]

    def save_briefing(self, briefing: BriefingRecord) -> None:
        self.briefings_by_id[briefing.briefing_id] = briefing
        self.current_briefing_id_by_event[briefing.event_instance_key] = briefing.briefing_id
        if briefing.publication_status in {
            PublicationStatus.PUBLISHED,
            PublicationStatus.UNCHANGED,
        }:
            self.published_briefing_id_by_event[briefing.event_instance_key] = briefing.briefing_id

    def current_briefing(self, event_instance_key: str) -> BriefingRecord | None:
        briefing_id = self.current_briefing_id_by_event.get(event_instance_key)
        return self.briefings_by_id.get(briefing_id) if briefing_id else None

    def published_briefing(self, event_instance_key: str) -> BriefingRecord | None:
        """Return the last record whose Calendar publication succeeded."""

        briefing_id = self.published_briefing_id_by_event.get(event_instance_key)
        return self.briefings_by_id.get(briefing_id) if briefing_id else None

    def briefing(self, briefing_id: str) -> BriefingRecord | None:
        return self.briefings_by_id.get(briefing_id)

    def next_version(self, event_instance_key: str) -> int:
        current = self.current_briefing(event_instance_key)
        return 1 if current is None else current.version + 1

    def audit(self, entry: AuditEntry) -> None:
        self.audit_entries.append(entry)
