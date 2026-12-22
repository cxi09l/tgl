"""Decides which versions a sync adds. Pure: neither talks to Toggl nor to the database."""

import typing
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

# An entity as returned by Toggl.
Payload = dict[str, typing.Any]


@dataclass(frozen=True)
class Content:
    """
    What can differ between two versions of a time entry. It is normalised, because Toggl's endpoints write the same
    content differently. Tags are compared by ID, so renaming a tag does not change the time entries using it.
    """

    workspace_id: int
    description: str
    start: datetime
    stop: datetime | None  # None while the time entry is running
    project_id: int | None
    task_id: int | None
    tag_ids: tuple[int, ...]
    billable: bool


@dataclass(frozen=True)
class Version:
    time_entry_id: int
    content: Content
    deleted: bool
    changed_at: datetime  # when Toggl recorded the change
    seen_at: datetime  # when the sync asked Toggl
    raw: Payload  # as returned by Toggl


def new_versions(known: Iterable[Version], entries: Iterable[Payload], seen_at: datetime) -> list[Version]:
    """
    :param known: Stored versions of the time entries, in any order.
    :param entries: Time entries as returned by Toggl.
    :param seen_at: When the sync asked Toggl for these entries.
    """
    latest: dict[int, Version] = {}
    for version in sorted(known, key=lambda version: (version.changed_at, version.seen_at)):
        latest[version.time_entry_id] = version

    fetched = [_read_version(entry, seen_at) for entry in entries]
    return [version for version in fetched if _is_change(latest.get(version.time_entry_id), version)]


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value).astimezone(UTC)


def _is_change(latest: Version | None, fetched: Version) -> bool:
    if latest is None:
        return True

    # A sync running at the same time can already have stored something newer.
    if fetched.changed_at < latest.changed_at:
        return False

    # Toggl still changes deleted time entries, for example when their project is deleted.
    if latest.deleted and fetched.deleted:
        return False

    return (latest.deleted, latest.content) != (fetched.deleted, fetched.content)


def _read_version(entry: Payload, seen_at: datetime) -> Version:
    return Version(
        time_entry_id=entry["id"],
        content=_read_content(entry),
        deleted=entry.get("server_deleted_at") is not None,
        changed_at=_parse_time(entry["at"]),
        seen_at=seen_at,
        raw=entry,
    )


def _read_content(entry: Payload) -> Content:
    start = _parse_time(entry["start"]).replace(microsecond=0)
    return Content(
        workspace_id=entry["workspace_id"],
        description=entry.get("description") or "",
        start=start,
        stop=_read_stop(entry, start),
        project_id=entry.get("project_id"),
        task_id=entry.get("task_id"),
        tag_ids=tuple(sorted(entry.get("tag_ids") or ())),
        billable=bool(entry.get("billable")),
    )


def _read_stop(entry: Payload, start: datetime) -> datetime | None:
    if entry.get("stop") is not None:
        return _parse_time(entry["stop"]).replace(microsecond=0)

    # Finished time entries can come with a duration only. The duration of a running one is negative.
    duration = entry.get("duration")
    return start + timedelta(seconds=duration) if duration is not None and duration >= 0 else None
