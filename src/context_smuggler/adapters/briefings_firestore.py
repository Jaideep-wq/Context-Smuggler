"""Durable storage for owner-private live briefing versions."""

import hashlib
import json
from dataclasses import replace
from typing import Literal

from google.cloud import firestore
from google.cloud.firestore_v1.async_document import AsyncDocumentReference
from google.cloud.firestore_v1.async_transaction import AsyncTransaction
from pydantic import BaseModel, ConfigDict, PositiveInt

from context_smuggler.domain.records import BriefingRecord


class _StoredBriefing(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1]
    briefing: BriefingRecord


class _BriefingHead(BaseModel):
    version: PositiveInt


class FirestoreBriefingRepository:
    """Publish immutable versions and their current pointer in one transaction."""

    def __init__(self, client: firestore.AsyncClient) -> None:
        self._client = client
        self._briefings = client.collection("event_briefings")

    def _event_document(self, owner_id: str, event_instance_key: str) -> AsyncDocumentReference:
        key = json.dumps([owner_id, event_instance_key]).encode()
        return self._briefings.document(hashlib.sha256(key).hexdigest())

    async def current_briefing(
        self, owner_id: str, event_instance_key: str
    ) -> BriefingRecord | None:
        event = self._event_document(owner_id, event_instance_key)
        head = await event.get()
        if not head.exists:
            return None
        version = _BriefingHead.model_validate(head.to_dict()).version
        snapshot = await event.collection("versions").document(str(version)).get()
        record = _StoredBriefing.model_validate(snapshot.to_dict()).briefing
        if (
            record.owner_id != owner_id
            or record.event_instance_key != event_instance_key
            or record.version != version
        ):
            raise ValueError("Stored briefing does not match its owner, event, or version")
        return record

    async def save_briefing(self, record: BriefingRecord) -> bool:
        """Save the next version, returning false if another worker advanced the head."""
        event = self._event_document(record.owner_id, record.event_instance_key)
        private_record = replace(record, calendar_description="")
        # The SDK wrapper holds retry state, so each concurrent save needs its own instance.
        save_next = firestore.async_transactional(_save_next_version)
        return await save_next(self._client.transaction(), event, private_record)


async def _save_next_version(
    transaction: AsyncTransaction, event: AsyncDocumentReference, record: BriefingRecord
) -> bool:
    head = await event.get(transaction=transaction)
    current_version = _BriefingHead.model_validate(head.to_dict()).version if head.exists else 0
    if record.version != current_version + 1:
        return False
    version_doc = event.collection("versions").document(str(record.version))
    stored = _StoredBriefing(schema_version=1, briefing=record)
    transaction.create(version_doc, stored.model_dump(mode="json"))
    transaction.set(event, {"version": record.version})
    return True
