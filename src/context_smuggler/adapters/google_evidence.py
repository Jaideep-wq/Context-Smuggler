"""Read-only, bounded Gmail and Drive evidence connectors."""

from __future__ import annotations

import html
import re
from base64 import urlsafe_b64decode
from binascii import Error as BinasciiError
from collections.abc import Awaitable, Callable, Mapping, Sequence
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import parse_qs, quote, urlparse

import httpx

from context_smuggler.domain.connectors import (
    EvidenceSearchRequest,
    SourceProvider,
    SourceUnavailable,
)
from context_smuggler.domain.models import EvidenceRecord, EvidenceSource

GMAIL_API_ROOT = "https://gmail.googleapis.com/gmail/v1"
DRIVE_API_ROOT = "https://www.googleapis.com/drive/v3"
MAX_QUERY_COUNT = 4
MAX_PAGES_PER_QUERY = 2
MAX_PROVIDER_RESULTS = 20
MAX_TRANSCRIPT_CANDIDATES = 5
MAX_EXCERPT_INPUT_CHARS = 4000
GMAIL_HTTP_TIMEOUT_SECONDS = 25
GOOGLE_REQUEST_ATTEMPTS = 2
RETRYABLE_GOOGLE_STATUS_CODES = {429, 500, 502, 503, 504}
EMAIL_PATTERN = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$", re.IGNORECASE)
DRIVE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{5,}$")
SAFE_PROVIDER_REASON = re.compile(r"^[A-Za-z0-9_.:-]{1,120}$")
GOOGLE_DOC_MIME = "application/vnd.google-apps.document"
TEXT_MIME_TYPES = {"text/plain", "text/markdown", "text/csv"}
HTML_BLOCK_PATTERN = re.compile(r"<(script|style)\b.*?>.*?</\1>", re.I | re.S)
HTML_TAG_PATTERN = re.compile(r"<[^>]+>")
MAX_GMAIL_MIME_PARTS = 50
MAX_GMAIL_ENCODED_BODY_CHARS = MAX_EXCERPT_INPUT_CHARS * 8


def build_gmail_queries(request: EvidenceSearchRequest) -> tuple[str, ...]:
    """Create a few escaped Gmail queries from trusted normalized signals."""

    date_filter = f"after:{request.starts_after:%Y/%m/%d} before:{request.starts_before:%Y/%m/%d}"
    quoted_terms = [f'"{term}"' for term in request.terms[:4] if term.isalnum()]
    term_group = f"{{{' '.join(quoted_terms)}}}" if quoted_terms else ""
    queries: list[str] = []
    if term_group:
        queries.append(" ".join((date_filter, term_group)))
    for attendee in request.attendees:
        if not EMAIL_PATTERN.fullmatch(attendee):
            continue
        participant = f"{{from:{attendee} to:{attendee}}}"
        attendee_terms = f"{{{' '.join(quoted_terms[:2])}}}" if quoted_terms else ""
        queries.append(
            " ".join(value for value in (date_filter, participant, attendee_terms) if value)
        )
        if len(queries) == MAX_QUERY_COUNT:
            break
    if not queries:
        queries.append(date_filter)
    return tuple(dict.fromkeys(queries))[:MAX_QUERY_COUNT]


def build_drive_queries(request: EvidenceSearchRequest) -> tuple[str, ...]:
    """Create bounded Drive queries, including a small Meet transcript pass."""

    modified = request.starts_after.astimezone(UTC).isoformat().replace("+00:00", "Z")
    base = f"trashed = false and modifiedTime >= '{modified}'"
    terms = tuple(term for term in request.terms if term.isalnum())
    transcript_query = (
        f"{base} and mimeType = '{GOOGLE_DOC_MIME}' and "
        "(name contains 'Transcript' or fullText contains 'transcript')"
    )
    generic_queries = [
        f"{base} and (name contains '{term}' or fullText contains '{term}')" for term in terms[:2]
    ]
    return (transcript_query, *generic_queries) if terms else (base,)


class GoogleGmailConnector:
    source = EvidenceSource.GMAIL
    provider = SourceProvider.GMAIL

    def __init__(
        self,
        access_token: Callable[[], Awaitable[str]],
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._access_token = access_token
        self._transport = transport

    async def search(
        self,
        *,
        request: EvidenceSearchRequest,
        limit: int,
    ) -> Sequence[EvidenceRecord]:
        capped_limit = min(max(limit, 0), MAX_PROVIDER_RESULTS)
        if capped_limit == 0:
            return ()
        token = await self._access_token()
        message_refs: list[dict[str, Any]] = []
        seen: set[str] = set()
        async with httpx.AsyncClient(
            transport=self._transport,
            timeout=GMAIL_HTTP_TIMEOUT_SECONDS,
        ) as client:
            for query_value in build_gmail_queries(request):
                page_token: str | None = None
                for _ in range(MAX_PAGES_PER_QUERY):
                    params = {
                        "q": query_value,
                        "maxResults": str(capped_limit),
                        "fields": "messages(id,threadId),nextPageToken",
                    }
                    if page_token is not None:
                        params["pageToken"] = page_token
                    payload = await _get_json(
                        client,
                        f"{GMAIL_API_ROOT}/users/me/messages",
                        token=token,
                        params=params,
                        source=self.source,
                        provider=self.provider,
                    )
                    for item in _list_of_mappings(payload.get("messages")):
                        message_id = _string(item.get("id"))
                        if message_id and message_id not in seen:
                            seen.add(message_id)
                            message_refs.append(item)
                        if len(message_refs) == capped_limit:
                            break
                    if len(message_refs) == capped_limit:
                        break
                    page_token = _string(payload.get("nextPageToken")) or None
                    if page_token is None:
                        break
                if len(message_refs) == capped_limit:
                    break

            records: list[EvidenceRecord] = []
            for item in message_refs:
                message_id = _string(item.get("id"))
                payload = await _get_json(
                    client,
                    f"{GMAIL_API_ROOT}/users/me/messages/{quote(message_id, safe='')}",
                    token=token,
                    params={"format": "full"},
                    source=self.source,
                    provider=self.provider,
                )
                if not payload:
                    continue
                records.append(_gmail_record(payload, fallback=request.starts_after))
            return tuple(records)


class GoogleDriveConnector:
    source = EvidenceSource.DRIVE
    provider = SourceProvider.DRIVE

    def __init__(
        self,
        access_token: Callable[[], Awaitable[str]],
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._access_token = access_token
        self._transport = transport

    async def search(
        self,
        *,
        request: EvidenceSearchRequest,
        limit: int,
    ) -> Sequence[EvidenceRecord]:
        capped_limit = min(max(limit, 0), MAX_PROVIDER_RESULTS)
        if capped_limit == 0:
            return ()
        token = await self._access_token()
        files: list[dict[str, Any]] = []
        seen: set[str] = set()
        async with httpx.AsyncClient(transport=self._transport, timeout=10) as client:
            for attachment in request.attachment_refs:
                file_id = _drive_file_id(attachment)
                if file_id is None or file_id in seen:
                    continue
                payload = await _get_json(
                    client,
                    f"{DRIVE_API_ROOT}/files/{quote(file_id, safe='')}",
                    token=token,
                    params={"fields": _drive_fields()},
                    source=self.source,
                    provider=self.provider,
                )
                payload["_direct_attachment"] = "true"
                seen.add(file_id)
                files.append(payload)
                if len(files) == capped_limit:
                    break

            for query_value in build_drive_queries(request):
                if len(files) == capped_limit:
                    break
                page_token: str | None = None
                for _ in range(MAX_PAGES_PER_QUERY):
                    transcript_query = "fullText contains 'transcript'" in query_value
                    query_limit = (
                        min(MAX_TRANSCRIPT_CANDIDATES, capped_limit - len(files))
                        if transcript_query
                        else capped_limit - len(files)
                    )
                    if query_limit <= 0:
                        break
                    params = {
                        "q": query_value,
                        "pageSize": str(query_limit),
                        "orderBy": "modifiedTime desc",
                        "fields": f"nextPageToken,files({_drive_fields()})",
                    }
                    if page_token is not None:
                        params["pageToken"] = page_token
                    payload = await _get_json(
                        client,
                        f"{DRIVE_API_ROOT}/files",
                        token=token,
                        params=params,
                        source=self.source,
                        provider=self.provider,
                    )
                    for item in _list_of_mappings(payload.get("files")):
                        file_id = _string(item.get("id"))
                        if file_id and file_id not in seen:
                            if transcript_query:
                                item["_meet_transcript_candidate"] = "true"
                            seen.add(file_id)
                            files.append(item)
                        if len(files) == capped_limit:
                            break
                    if len(files) == capped_limit:
                        break
                    page_token = _string(payload.get("nextPageToken")) or None
                    if page_token is None:
                        break

            records: list[EvidenceRecord] = []
            for item in files:
                body = await self._text_excerpt(client, token, item)
                excerpt = _combine_drive_excerpt(body, _string(item.get("description")))
                if item.get("_meet_transcript_candidate") == "true" and not _matches_event_signals(
                    item, excerpt, request
                ):
                    continue
                records.append(_drive_record(item, excerpt, fallback=request.starts_after))
            return tuple(records)

    async def _text_excerpt(
        self,
        client: httpx.AsyncClient,
        token: str,
        item: dict[str, Any],
    ) -> str:
        file_id = _string(item.get("id"))
        mime_type = _string(item.get("mimeType"))
        if mime_type == GOOGLE_DOC_MIME:
            url = f"{DRIVE_API_ROOT}/files/{quote(file_id, safe='')}/export"
            params = {"mimeType": "text/plain"}
        elif mime_type in TEXT_MIME_TYPES:
            url = f"{DRIVE_API_ROOT}/files/{quote(file_id, safe='')}"
            params = {"alt": "media"}
        else:
            return ""
        try:
            response = await client.get(
                url,
                params=params,
                headers={"Authorization": f"Bearer {token}", "Accept": "text/plain"},
            )
        except httpx.HTTPError as error:
            raise SourceUnavailable(
                self.source,
                self.provider,
                reason=type(error).__name__,
            ) from error
        if response.is_error:
            raise SourceUnavailable(
                self.source,
                self.provider,
                status_code=response.status_code,
                reason=_provider_error_reason(response),
            )
        return response.text[:MAX_EXCERPT_INPUT_CHARS]


def _combine_drive_excerpt(body: str, description: str) -> str:
    """Prefer file content while retaining a distinct metadata description."""

    normalized_body = body.strip()
    normalized_description = description.strip()
    if not normalized_description or normalized_description in normalized_body:
        return normalized_body[:MAX_EXCERPT_INPUT_CHARS]
    if not normalized_body:
        return normalized_description[:MAX_EXCERPT_INPUT_CHARS]
    combined = f"{normalized_body}\n\nFile description: {normalized_description}"
    return combined[:MAX_EXCERPT_INPUT_CHARS]


async def _get_json(
    client: httpx.AsyncClient,
    url: str,
    *,
    token: str,
    params: Mapping[str, str | list[str]],
    source: EvidenceSource,
    provider: SourceProvider,
) -> dict[str, Any]:
    response: httpx.Response | None = None
    for attempt in range(GOOGLE_REQUEST_ATTEMPTS):
        try:
            response = await client.get(
                url,
                params=params,
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            )
            if (
                response.status_code in RETRYABLE_GOOGLE_STATUS_CODES
                and attempt + 1 < GOOGLE_REQUEST_ATTEMPTS
            ):
                continue
            break
        except httpx.TimeoutException as error:
            if attempt + 1 == GOOGLE_REQUEST_ATTEMPTS:
                raise SourceUnavailable(
                    source,
                    provider,
                    reason=type(error).__name__,
                ) from error
        except httpx.HTTPError as error:
            raise SourceUnavailable(
                source,
                provider,
                reason=type(error).__name__,
            ) from error
    if response is None:  # pragma: no cover - the bounded loop always returns or raises
        raise SourceUnavailable(source, provider, reason="NoResponse")
    if response.status_code == 204:
        return {}
    if response.is_error:
        raise SourceUnavailable(
            source,
            provider,
            status_code=response.status_code,
            reason=_provider_error_reason(response),
        )
    try:
        payload = response.json()
    except ValueError as error:
        raise SourceUnavailable(
            source,
            provider,
            status_code=response.status_code,
            reason="InvalidJSON",
        ) from error
    if not isinstance(payload, dict):
        raise SourceUnavailable(source, provider, reason="InvalidPayload")
    return payload


def _gmail_record(payload: dict[str, Any], *, fallback: datetime) -> EvidenceRecord:
    message_id = _string(payload.get("id"))
    thread_id = _string(payload.get("threadId")) or message_id
    headers = {
        _string(item.get("name")).casefold(): _string(item.get("value"))
        for item in _list_of_mappings(_mapping(payload.get("payload")).get("headers"))
    }
    subject = headers.get("subject") or "Gmail conversation"
    participants = " ".join(value for key in ("from", "to") if (value := headers.get(key)))
    snippet = _string(payload.get("snippet"))
    body = _gmail_body_excerpt(_mapping(payload.get("payload")))
    excerpt_parts = [participants]
    if body:
        excerpt_parts.append(body)
    if snippet and snippet not in body:
        excerpt_parts.append(snippet)
    excerpt = " ".join(value for value in excerpt_parts if value)[:MAX_EXCERPT_INPUT_CHARS]
    internal_date = _string(payload.get("internalDate"))
    occurred_at = fallback
    if internal_date.isdigit():
        occurred_at = datetime.fromtimestamp(int(internal_date) / 1000, tz=UTC)
    elif date_header := headers.get("date"):
        try:
            occurred_at = parsedate_to_datetime(date_header).astimezone(UTC)
        except (TypeError, ValueError, OverflowError):
            occurred_at = fallback
    return EvidenceRecord(
        evidence_id=f"gmail_{message_id}",
        source=EvidenceSource.GMAIL,
        title=subject,
        excerpt=excerpt,
        occurred_at=occurred_at,
        source_url=f"https://mail.google.com/mail/u/0/#all/{quote(thread_id, safe='')}",
        revision=internal_date or None,
        metadata={
            "provider": SourceProvider.GMAIL.value,
            "kind": "email_message",
            "thread_id": thread_id,
        },
    )


def _gmail_body_excerpt(root: dict[str, Any]) -> str:
    plain_parts: list[str] = []
    html_parts: list[str] = []
    pending = [root]
    visited = 0
    while pending and visited < MAX_GMAIL_MIME_PARTS:
        part = pending.pop()
        visited += 1
        pending.extend(reversed(_list_of_mappings(part.get("parts"))))
        mime_type = _string(part.get("mimeType")).casefold()
        data = _string(_mapping(part.get("body")).get("data"))
        if not data or mime_type not in {"text/plain", "text/html"}:
            continue
        decoded = _decode_gmail_body(data)
        if not decoded:
            continue
        if mime_type == "text/plain":
            plain_parts.append(decoded)
        else:
            html_parts.append(decoded)
    selected = plain_parts if plain_parts else html_parts
    text = " ".join(selected)
    if not plain_parts:
        text = HTML_TAG_PATTERN.sub(" ", HTML_BLOCK_PATTERN.sub(" ", text))
        text = html.unescape(text)
    return " ".join(text.split())[:MAX_EXCERPT_INPUT_CHARS]


def _decode_gmail_body(data: str) -> str:
    bounded = data[:MAX_GMAIL_ENCODED_BODY_CHARS]
    bounded += "=" * (-len(bounded) % 4)
    try:
        return urlsafe_b64decode(bounded.encode("ascii")).decode("utf-8", errors="replace")
    except (BinasciiError, ValueError, UnicodeEncodeError):
        return ""


def _drive_record(
    payload: dict[str, Any],
    excerpt: str,
    *,
    fallback: datetime,
) -> EvidenceRecord:
    file_id = _string(payload.get("id"))
    modified = _string(payload.get("modifiedTime"))
    try:
        occurred_at = datetime.fromisoformat(modified.replace("Z", "+00:00"))
    except ValueError:
        occurred_at = fallback
    source_url = _string(payload.get("webViewLink"))
    if not source_url.startswith("https://drive.google.com/"):
        source_url = f"https://drive.google.com/open?id={quote(file_id, safe='')}"
    meet_transcript = _is_meet_transcript(payload)
    metadata = {
        "provider": SourceProvider.DRIVE.value,
        "kind": "meet_transcript" if meet_transcript else "drive_file",
        "file_id": file_id,
        "mime_type": _string(payload.get("mimeType")),
    }
    if meet_transcript:
        metadata["artifact_type"] = "transcript"
    if payload.get("_direct_attachment") == "true":
        metadata["direct_attachment"] = "true"
    return EvidenceRecord(
        evidence_id=f"drive_{file_id}",
        source=EvidenceSource.DRIVE,
        title=_string(payload.get("name")) or "Drive file",
        excerpt=excerpt or "Drive file metadata matched the meeting context.",
        occurred_at=occurred_at,
        source_url=source_url,
        revision=_string(payload.get("version")) or modified or None,
        metadata=metadata,
    )


def _is_meet_transcript(payload: dict[str, Any]) -> bool:
    name = _string(payload.get("name")).casefold()
    return _string(payload.get("mimeType")) == GOOGLE_DOC_MIME and "transcript" in name


def _matches_event_signals(
    payload: dict[str, Any],
    excerpt: str,
    request: EvidenceSearchRequest,
) -> bool:
    haystack = f"{_string(payload.get('name'))} {excerpt}".casefold()
    return any(term in haystack for term in request.terms)


def _drive_fields() -> str:
    return "id,name,mimeType,modifiedTime,webViewLink,description,version,size"


def _drive_file_id(reference: str) -> str | None:
    if DRIVE_ID_PATTERN.fullmatch(reference):
        return reference
    parsed = urlparse(reference)
    if parsed.hostname not in {"drive.google.com", "docs.google.com"}:
        return None
    query_id = parse_qs(parsed.query).get("id", [None])[0]
    if isinstance(query_id, str) and DRIVE_ID_PATTERN.fullmatch(query_id):
        return query_id
    parts = [part for part in parsed.path.split("/") if part]
    if "d" in parts:
        index = parts.index("d") + 1
        if index < len(parts) and DRIVE_ID_PATTERN.fullmatch(parts[index]):
            return parts[index]
    return None


def _mapping(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list_of_mappings(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _string(value: object) -> str:
    return value if isinstance(value, str) else ""


def _provider_error_reason(response: httpx.Response) -> str | None:
    """Extract only non-sensitive Google error identifiers for diagnostics."""

    try:
        payload = response.json()
    except ValueError:
        return None
    error = _mapping(_mapping(payload).get("error"))
    values: list[str] = []
    status = _string(error.get("status"))
    if status:
        values.append(status)
    for item in _list_of_mappings(error.get("errors")):
        reason = _string(item.get("reason"))
        if reason:
            values.append(reason)
            break
    combined = ":".join(dict.fromkeys(values))
    return combined if SAFE_PROVIDER_REASON.fullmatch(combined) else None
