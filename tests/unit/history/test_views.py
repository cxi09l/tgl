"""The views are a public contract, see docs/adr/0002. Renaming or removing a column is a breaking change."""

import re
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pytest

from tgl.history.store import open_history
from tgl.history.versions import new_versions

DOCUMENTATION = (Path(__file__).parents[3] / "docs" / "history.md").read_text()
EXAMPLES = re.findall(r"```sql\n(.+?)```", DOCUMENTATION, re.DOTALL)


@pytest.fixture
def execute(database):
    with open_history(database):
        pass

    def _execute(sql):
        with duckdb.connect(str(database), read_only=True) as connection:
            return connection.execute(sql).fetchall()

    return _execute


def documented_columns(view):
    section = DOCUMENTATION.partition(f"### View `{view}`")[2].partition("\n### ")[0]
    return set(re.findall(r"^\| `(\w+)` \| (\S+) \|", section, re.MULTILINE))


def actual_columns(execute, view):
    types = {"timestamp with time zone": "timestamptz"}
    return {(name, types.get(type_.lower(), type_.lower())) for name, type_, *_ in execute(f"describe {view}")}


def test_time_entries_has_the_documented_columns(execute):
    assert actual_columns(execute, "time_entries") == documented_columns("time_entries")


def test_versions_has_the_documented_columns(execute):
    documented = documented_columns("time_entries") | documented_columns("versions")
    assert actual_columns(execute, "versions") == documented


@pytest.mark.parametrize("example", EXAMPLES)
def test_example_runs(execute, example):
    assert execute(example) == []


def test_example_for_edits_and_deletions_finds_them(execute, database):
    def entry(entry_id, **changes):
        times = {"at": "2026-12-01T10:00:00Z", "start": "2026-12-01T08:00:00Z", "stop": "2026-12-01T09:00:00Z"}
        return {"id": entry_id, "workspace_id": 10} | times | changes

    unchanged, before = entry(1), entry(2)
    after = entry(2, at="2026-12-02T10:00:00Z", description="Edited")
    never_seen_alive = entry(3, server_deleted_at="2026-12-01T10:00:00Z")
    with open_history(database) as history:
        first = new_versions([], [unchanged, before, never_seen_alive], datetime(2026, 12, 1, 12, tzinfo=UTC))
        history.add_versions(first + new_versions(first, [after], datetime(2026, 12, 2, 12, tzinfo=UTC)))

    (example,) = [sql for sql in EXAMPLES if "version > 1" in sql]
    assert [row[:2] for row in execute(example)] == [(2, 1), (2, 2), (3, 1)]


def test_documentation_has_examples():
    assert len(EXAMPLES) >= 4
