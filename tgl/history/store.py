"""Reads and writes the database of the local history."""

import json
import re
import time
from collections.abc import Generator, Iterable
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from tgl.exceptions import HistoryException
from tgl.history.account import Account, CredentialsHash
from tgl.history.names import Names, Project
from tgl.history.schema import SCHEMA
from tgl.history.versions import Content, Version

LOCK_ATTEMPTS = 10
SECONDS_BETWEEN_ATTEMPTS = 0.5


@dataclass(frozen=True)
class SyncState:
    """What the last successful sync leaves for the next one."""

    account: Account
    synced_until: datetime


class History:
    """An open database, see 'open_history'."""

    def __init__(self, connection: duckdb.DuckDBPyConnection) -> None:
        self._connection = connection

    def state(self) -> SyncState | None:
        row = self._connection.execute(
            "select account_id, credentials_salt, credentials_digest, synced_until from internal.sync_state"
        ).fetchone()
        if row is None:
            return None

        account_id, salt, digest, synced_until = row
        return SyncState(Account(account_id, CredentialsHash(salt, digest)), synced_until.astimezone(UTC))

    def save_state(self, state: SyncState) -> None:
        credentials = state.account.credentials
        self._connection.execute("delete from internal.sync_state")
        self._connection.execute(
            "insert into internal.sync_state values (?, ?, ?, ?)",
            [state.account.id, credentials.salt, credentials.digest, state.synced_until],
        )

    def names(self) -> Names:
        projects = self._connection.execute("select id, name, client_id from internal.projects").fetchall()
        clients = self._connection.execute("select id, name from internal.clients").fetchall()
        tags = self._connection.execute("select id, name from internal.tags").fetchall()
        return Names(
            projects={project_id: Project(name, client_id) for project_id, name, client_id in projects},
            clients=dict(clients),
            tags=dict(tags),
        )

    def save_names(self, names: Names) -> None:
        """Names missing here are kept, because earlier versions can still refer to them."""
        for project_id, project in names.projects.items():
            self._connection.execute(
                "insert or replace into internal.projects values (?, ?, ?)",
                [project_id, project.name, project.client_id],
            )
        for client_id, name in names.clients.items():
            self._connection.execute("insert or replace into internal.clients values (?, ?)", [client_id, name])
        for tag_id, name in names.tags.items():
            self._connection.execute("insert or replace into internal.tags values (?, ?)", [tag_id, name])

    def versions_of(self, time_entry_ids: Iterable[int]) -> list[Version]:
        rows = self._connection.execute(
            """
            select time_entry_id, changed_at, seen_at, deleted, raw,
                   workspace_id, description, start, stop, project_id, task_id, tag_ids, billable
            from internal.versions
            where time_entry_id in (select unnest(?::bigint[]))
            """,
            [list(time_entry_ids)],
        ).fetchall()
        return [_version_from_row(*row) for row in rows]

    def add_versions(self, versions: Iterable[Version]) -> None:
        for version in versions:
            content = version.content
            self._connection.execute(
                """
                insert into internal.versions (
                    time_entry_id, changed_at, seen_at, deleted, raw,
                    workspace_id, description, start, stop, project_id, task_id, tag_ids, billable
                )
                values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    version.time_entry_id,
                    version.changed_at,
                    version.seen_at,
                    version.deleted,
                    json.dumps(version.raw, ensure_ascii=False),
                    content.workspace_id,
                    content.description,
                    content.start,
                    content.stop,
                    content.project_id,
                    content.task_id,
                    list(content.tag_ids),
                    content.billable,
                ],
            )


@contextmanager
def open_history(path: Path) -> Generator[History]:
    """
    Open the database, and create it if necessary. What happens inside is stored completely or not at all. DuckDB locks
    the file for all other processes, so close it before any network request.
    """
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with _connect(path) as connection:
        connection.begin()
        connection.execute(SCHEMA)
        yield History(connection)
        connection.commit()


def _connect(path: Path) -> duckdb.DuckDBPyConnection:
    for attempt in range(LOCK_ATTEMPTS):
        if attempt:
            time.sleep(SECONDS_BETWEEN_ATTEMPTS)

        try:
            return duckdb.connect(str(path))
        except duckdb.Error as e:
            error = str(e)
            if "Could not set lock on file" not in error:
                raise HistoryException(f"The local history {path} cannot be opened. {error}") from e

    holder = re.search(r"held in (.+?) \((PID \d+)\)", error)
    raise HistoryException(
        f"The local history {path} is in use by another process"
        + (f" ({Path(holder[1]).name}, {holder[2]})" if holder else "")
        + ". Close it there and try again."
    )


def _version_from_row(time_entry_id, changed_at, seen_at, deleted, raw, *content) -> Version:
    workspace_id, description, start, stop, project_id, task_id, tag_ids, billable = content
    return Version(
        time_entry_id=time_entry_id,
        content=Content(
            workspace_id=workspace_id,
            description=description,
            start=start.astimezone(UTC),
            stop=stop and stop.astimezone(UTC),
            project_id=project_id,
            task_id=task_id,
            tag_ids=tuple(tag_ids),
            billable=billable,
        ),
        deleted=deleted,
        changed_at=changed_at.astimezone(UTC),
        seen_at=seen_at.astimezone(UTC),
        raw=json.loads(raw),
    )
