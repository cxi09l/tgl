"""Fetches what changed in Toggl and stores it as new versions."""

import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from tgl import exceptions, utils
from tgl.history.account import Account, CredentialsHash
from tgl.history.names import Names, names_in, read_names
from tgl.history.store import SyncState, open_history
from tgl.history.versions import Payload, new_versions

# Toggl refuses to go back more than three months. Counted in calendar months, that can be as little as 89 days.
MAX_REACH = timedelta(days=88)

# Every sync asks again for the end of the previous period. Otherwise changes would be lost when the local clock was
# fast. A day also covers a wrong time zone.
OVERLAP = timedelta(days=1)

# Toggl returns no more changed time entries than this and does not say when it leaves some out.
MAX_TIME_ENTRIES = 1000


def database_path() -> Path:
    return Path(os.environ.get("TGL_DB") or "~/.tgl/tgl.db").expanduser()


def sync(config: utils.Config) -> int:
    """
    Store what changed in Toggl since the last successful sync. Changes nothing in Toggl.

    :return: Number of new versions.
    """
    path = database_path()
    state, known_names = _read_history(path)
    account = _identify_account(config, state, path)

    asked_at = datetime.fromtimestamp(time.time(), UTC)
    entries = _fetch_time_entries(config, state, asked_at)
    names = names_in(entries)
    if not known_names.cover(entries):
        names = names.updated_by(_fetch_names(config))

    with open_history(path) as history:
        # The database was closed since it was read, so another sync may have stored something.
        _refuse_other_account(history.state(), account.id, path)
        versions = new_versions(history.versions_of(entry["id"] for entry in entries), entries, asked_at)
        history.add_versions(versions)
        history.save_names(names)
        history.save_state(SyncState(account, synced_until=asked_at))

    return len(versions)


def _read_history(path: Path) -> tuple[SyncState | None, Names]:
    if not path.exists():
        return None, Names()

    with open_history(path) as history:
        return history.state(), history.names()


def _identify_account(config: utils.Config, state: SyncState | None, path: Path) -> Account:
    """Asks Toggl only if the credentials are not the ones of the last sync."""
    auth = config.get_auth()
    if state is not None and state.account.credentials.matches(auth):
        return state.account

    account_id = utils.toggl("/me", "get", config=config)["id"]
    _refuse_other_account(state, account_id, path)
    return Account(account_id, CredentialsHash.of(auth))


def _refuse_other_account(state: SyncState | None, account_id: int, path: Path) -> None:
    if state is not None and state.account.id != account_id:
        raise exceptions.HistoryException(
            f"The local history {path} belongs to another Toggl account. "
            "Set the environment variable TGL_DB to use a different file for this account."
        )


def _fetch_time_entries(config: utils.Config, state: SyncState | None, asked_at: datetime) -> list[Payload]:
    since = asked_at - MAX_REACH if state is None else state.synced_until - OVERLAP
    try:
        url = f"/me/time_entries?since={int(since.timestamp())}&meta=true"
        entries = utils.toggl(url, "get", config=config)
    except exceptions.TogglApiException as e:
        if e.status_code == 400 and asked_at - since > MAX_REACH:
            raise exceptions.HistoryException(
                "The last sync was more than three months ago, and Toggl does not report changes older than that."
            ) from e
        raise

    if entries is None:  # without changes, Toggl sends an empty list
        raise exceptions.HistoryException("Toggl's response was empty. Nothing was stored.")

    if len(entries) >= MAX_TIME_ENTRIES:
        raise exceptions.HistoryException(
            f"Toggl returned {len(entries)} changed time entries. It never returns more than {MAX_TIME_ENTRIES} at "
            "once, so some may be missing. Nothing was stored."
        )

    return entries


def _fetch_names(config: utils.Config) -> Names:
    return read_names(
        projects=utils.toggl("/me/projects?include_archived=true", "get", config=config) or [],
        clients=utils.toggl("/me/clients", "get", config=config) or [],
        tags=utils.toggl("/me/tags", "get", config=config) or [],
    )
