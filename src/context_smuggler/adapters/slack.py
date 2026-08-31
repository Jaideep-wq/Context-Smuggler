"""Read-only, bounded Slack message search for one event."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Awaitable, Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote, urlparse

import httpx

from context_smuggler.domain.connectors import (
    EvidenceSearchRequest,
    SourceProvider,
    SourceUnavailable,
)
from context_smuggler.domain.models import EvidenceRecord, EvidenceSource

SLACK_API_ROOT = "https://slack.com/api"
MAX_QUERY_COUNT = 4
MAX_PAGES_PER_QUERY = 2
MAX_PROVIDER_RESULTS = 20
SAFE_TERM = re.compile(r"^[a-z0-9][a-z0-9._-]*$", re.IGNORECASE)


def build_slack_queries(request: EvidenceSearchRequest) -> tuple[str, ...]:
    """Build a few escaped Slack queries without permitting raw search operators."""

    terms = tuple(term for term in request.terms if SAFE_TERM.fullmatch(term))[:4]
    if not terms:
        # A date-only Slack search would scan a broad slice of the workspace.
        return ()
    dates = f"after:{request.starts_after:%Y-%m-%d} before:{request.starts_before:%Y-%m-%d}"
    queries = [" ".join((*terms, dates))]
    for attendee in request.attendees:
        local_part = attendee.partition("@")[0]
        if not SAFE_TERM.fullmatch(local_part):
            continue
        queries.append(" ".join((*terms[:2], local_part, dates)))
        if len(queries) == MAX_QUERY_COUNT:
            break
    return tuple(dict.fromkeys(queries))[:MAX_QUERY_COUNT]


class SlackSearchConnector:
    """Search only content visible to the Slack user who authorized the app."""

    source = EvidenceSource.COLLABORATION
    provider = SourceProvider.SLACK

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
        queries = build_slack_queries(request)
        if capped_limit == 0 or not queries:
            return ()
        token = await self._access_token()
        records: list[EvidenceRecord] = []
        seen: set[tuple[str, str]] = set()
        async with httpx.AsyncClient(transport=self._transport, timeout=10) as client:
            for query_value in queries:
                for page in range(1, MAX_PAGES_PER_QUERY + 1):
                    payload = await _slack_get(
                        client,
                        "/search.messages",
                        token=token,
                        params={
                            "query": query_value,
                            "count": str(min(capped_limit, 100)),
                            "page": str(page),
                            "sort": "timestamp",
                            "sort_dir": "desc",
                            "highlight": "false",
                        },
                    )
                    messages = _mapping(payload.get("messages"))
                    matches = _list_of_mappings(messages.get("matches"))
                    for match in matches:
                        channel = _mapping(match.get("channel"))
                        channel_id = _string(channel.get("id"))
                        timestamp = _string(match.get("ts"))
                        key = (channel_id, timestamp)
                        if not channel_id or not timestamp or key in seen:
                            continue
                        permalink = _safe_slack_url(_string(match.get("permalink")))
                        if permalink is None:
                            permalink = await _message_permalink(
                                client,
                                token=token,
                                channel_id=channel_id,
                                timestamp=timestamp,
                            )
                        if permalink is None:
                            continue
                        seen.add(key)
                        records.append(_slack_record(match, permalink=permalink))
                        if len(records) == capped_limit:
                            return tuple(records)
                    paging = _mapping(messages.get("paging"))
                    total_pages = _integer(paging.get("pages"))
                    if not matches or total_pages <= page:
                        break
                if len(records) == capped_limit:
                    break
        return tuple(records)


async def _message_permalink(
    client: httpx.AsyncClient,
    *,
    token: str,
    channel_id: str,
    timestamp: str,
) -> str | None:
    payload = await _slack_get(
        client,
        "/chat.getPermalink",
        token=token,
        params={"channel": channel_id, "message_ts": timestamp},
    )
    return _safe_slack_url(_string(payload.get("permalink")))


async def _slack_get(
    client: httpx.AsyncClient,
    path: str,
    *,
    token: str,
    params: Mapping[str, str],
) -> dict[str, Any]:
    try:
        response = await client.get(
            f"{SLACK_API_ROOT}{path}",
            headers={"Authorization": f"Bearer {token}"},
            params=params,
        )
    except httpx.HTTPError as error:
        raise SourceUnavailable(EvidenceSource.COLLABORATION, SourceProvider.SLACK) from error
    try:
        payload = response.json()
    except ValueError as error:
        raise SourceUnavailable(EvidenceSource.COLLABORATION, SourceProvider.SLACK) from error
    if response.is_error or not isinstance(payload, dict) or payload.get("ok") is not True:
        raise SourceUnavailable(EvidenceSource.COLLABORATION, SourceProvider.SLACK)
    return payload


def _slack_record(match: Mapping[str, Any], *, permalink: str) -> EvidenceRecord:
    channel = _mapping(match.get("channel"))
    channel_id = _string(channel.get("id"))
    channel_name = _string(channel.get("name")) or channel_id
    timestamp = _string(match.get("ts"))
    user_name = _string(match.get("username")) or _string(match.get("user_name"))
    identity = hashlib.sha256(f"{channel_id}|{timestamp}".encode()).hexdigest()[:24]
    return EvidenceRecord(
        evidence_id=f"slack_{identity}",
        source=EvidenceSource.COLLABORATION,
        title=f"Slack · #{channel_name}" + (f" · {user_name}" if user_name else ""),
        excerpt=_string(match.get("text")),
        occurred_at=_slack_time(timestamp),
        source_url=permalink,
        revision=timestamp,
        metadata={
            "provider": SourceProvider.SLACK.value,
            "kind": "slack_message",
            "channel_id": channel_id,
            "message_ts": timestamp,
            "user_id": _string(match.get("user")),
        },
    )


def _slack_time(timestamp: str) -> datetime:
    try:
        return datetime.fromtimestamp(float(timestamp), tz=UTC)
    except (ValueError, OverflowError):
        return datetime.fromtimestamp(0, tz=UTC)


def _safe_slack_url(value: str) -> str | None:
    parsed = urlparse(value)
    hostname = (parsed.hostname or "").casefold()
    if parsed.scheme != "https" or not hostname.endswith(".slack.com"):
        return None
    # Normalize characters that could alter the rendered href without changing the target.
    return quote(value, safe=":/?#[]@!$&'()*+,;=%")


def _mapping(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list_of_mappings(value: object) -> tuple[dict[str, Any], ...]:
    if not isinstance(value, list):
        return ()
    return tuple(item for item in value if isinstance(item, dict))


def _string(value: object) -> str:
    return value if isinstance(value, str) else ""


def _integer(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0
