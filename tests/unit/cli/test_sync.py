import subprocess
import sys
from datetime import UTC, datetime, timedelta

import duckdb
import pytest

from .fake_toggl import FakeToggl

NOW = datetime(2026, 12, 22, 9, tzinfo=UTC)


@pytest.fixture
def clock(mocker):
    return mocker.patch("time.time", return_value=NOW.timestamp())


@pytest.fixture
def toggl(clock, mocker):
    fake = FakeToggl(clock)
    mocker.patch("requests.get", side_effect=fake.get)
    return fake


@pytest.fixture
def later(clock):
    def _later(**duration):
        clock.return_value += timedelta(**duration).total_seconds()

    return _later


@pytest.fixture
def query(database):
    """Read the documented views like any other tool."""

    def _query(sql):
        with duckdb.connect(str(database), read_only=True) as connection:
            return connection.execute(sql).fetchall()

    return _query


class TestVersions:
    def test_first_sync_creates_the_database(self, run, toggl, query):
        toggl.save(1, description="Write report")

        exit_code, stdout, stderr = run("sync")

        assert (exit_code, stderr) == (0, "")
        assert stdout == "Stored 1 new version.\n"
        assert query("select time_entry_id, description from time_entries") == [(1, "Write report")]

    def test_edit_and_deletion_keep_the_earlier_states(self, run, toggl, later, query):
        toggl.save(1, description="Write report")
        run("sync")
        later(days=1)
        toggl.save(1, description="Write final report")
        run("sync")
        later(days=1)
        toggl.delete(1)
        _, stdout, _ = run("sync")

        assert stdout == "Stored 1 new version.\n"
        assert query("select version, description, deleted, is_current from versions order by version") == [
            (1, "Write report", False, False),
            (2, "Write final report", False, False),
            (3, "Write final report", True, True),
        ]
        assert query("from time_entries") == []

    def test_second_sync_without_changes_adds_nothing(self, run, toggl, query):
        toggl.save(1)
        toggl.save(2)
        run("sync")

        assert run("sync") == (0, "Nothing changed since the last sync.\n", "")
        assert query("select count(*) from versions") == [(2,)]

    def test_version_stores_both_times_and_the_payload(self, run, toggl, query):
        toggl.save(1, at="2026-12-20T10:00:00.123456Z", description="Größe prüfen")
        run("sync")

        assert query("select changed_at, seen_at, raw ->> '$.at', raw ->> '$.description' from versions") == [
            (datetime(2026, 12, 20, 10, 0, 0, 123456, tzinfo=UTC), NOW, "2026-12-20T10:00:00.123456Z", "Größe prüfen")
        ]

    def test_running_time_entry_is_replaced_by_the_finished_one(self, run, toggl, later, query):
        toggl.save(1, stop=None, duration=-1)
        run("sync")
        running = query("select stop, duration_seconds from time_entries")
        later(hours=2)
        toggl.save(1, stop="2026-12-01T09:30:00+00:00", duration=5400)
        run("sync")

        assert running == [(None, None)]
        assert query("select stop, duration_seconds from time_entries") == [
            (datetime(2026, 12, 1, 9, 30, tzinfo=UTC), 5400)
        ]

    def test_all_times_have_a_time_zone(self, run, toggl, query):
        run("sync")

        types = query("select distinct data_type from information_schema.columns where data_type like 'TIME%'")
        assert types == [("TIMESTAMP WITH TIME ZONE",)]


class TestNextSync:
    def test_first_sync_covers_three_months(self, run, toggl, query):
        toggl.save(1, at=(NOW - timedelta(days=87)).isoformat())
        run("sync")

        assert query("select time_entry_id from time_entries") == [(1,)]

    def test_asks_only_for_changes_since_the_last_one(self, run, toggl, later):
        run("sync")
        later(days=10)
        run("sync")

        since = int(toggl.requests[-1].partition("since=")[2].partition("&")[0])
        assert NOW - timedelta(days=2) < datetime.fromtimestamp(since, UTC) <= NOW

    def test_finds_changes_although_the_local_clock_is_fast(self, run, toggl, later, query):
        run("sync")
        toggl.save(1, at=(NOW - timedelta(hours=12)).isoformat())
        later(minutes=1)
        run("sync")

        assert query("select time_entry_id from time_entries") == [(1,)]

    def test_change_during_a_failed_sync_is_stored_by_the_next_one(self, run, toggl, later, query):
        run("sync")
        later(days=1)
        toggl.save(1, tag_ids=[30])
        toggl.tags[30] = "deep"
        toggl.exhausted.add("/me/tags")
        later(days=2)
        exit_code, _, stderr = run("sync")
        later(days=1)
        toggl.exhausted.clear()
        run("sync")

        assert exit_code == 10
        assert "Toggl's hourly request quota is used up." in stderr
        assert query("select time_entry_id, seen_at from time_entries") == [(1, NOW + timedelta(days=4))]

    def test_response_without_content_is_not_taken_for_no_changes(self, run, toggl, later, query):
        run("sync")
        toggl.save(1)
        toggl.blank.add("/me/time_entries")
        later(days=2)
        exit_code, _, stderr = run("sync")
        toggl.blank.clear()
        run("sync")

        assert exit_code == 1
        assert "Toggl's response was empty" in stderr
        assert query("select time_entry_id from time_entries") == [(1,)]

    def test_failed_first_sync_leaves_no_database(self, run, toggl, database):
        toggl.exhausted.add("/me/time_entries")
        run("sync")

        assert not database.exists()

    def test_more_than_three_months_after_the_last_one_fails(self, run, toggl, later):
        run("sync")
        later(days=100)
        exit_code, _, stderr = run("sync")

        assert exit_code == 1
        assert "The last sync was more than three months ago" in stderr


class TestTruncatedResponse:
    def test_fails_and_stores_nothing(self, run, toggl, database):
        for entry_id in range(1000):
            toggl.save(entry_id)
        exit_code, stdout, stderr = run("sync")

        assert (exit_code, stdout) == (1, "")
        assert "Toggl returned 1000 changed time entries" in stderr
        assert not database.exists()

    def test_largest_complete_response_is_stored(self, run, toggl, query):
        for entry_id in range(999):
            toggl.save(entry_id)
        run("sync")

        assert query("select count(*) from time_entries") == [(999,)]


HOLD_OPEN = (
    "import sys, duckdb; connection = duckdb.connect(sys.argv[1]); print('opened', flush=True); sys.stdin.read()"
)


@pytest.fixture
def other_process(database):
    """Hold the database file open in another process."""
    processes = []

    def start():
        process = subprocess.Popen(
            [sys.executable, "-c", HOLD_OPEN, str(database)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
        )
        processes.append(process)
        assert process.stdout is not None and process.stdout.readline() == "opened\n"
        return process

    yield start
    for process in processes:
        process.communicate()


class TestLockedDatabase:
    def test_gives_up_with_a_clear_message(self, run, toggl, database, other_process, mocker):
        run("sync")
        process = other_process()
        sleep = mocker.patch("time.sleep")
        toggl.requests.clear()
        exit_code, stdout, stderr = run("sync")

        assert (exit_code, stdout) == (1, "")
        assert f"The local history {database} is in use by another process" in stderr
        assert f"PID {process.pid}" in stderr
        assert 1 < sum(call.args[0] for call in sleep.call_args_list) < 10
        assert toggl.requests == []

    def test_continues_as_soon_as_the_file_is_free(self, run, toggl, other_process, mocker, query):
        run("sync")
        toggl.save(1)
        process = other_process()
        mocker.patch("time.sleep", side_effect=lambda _: process.communicate())

        assert run("sync")[0] == 0
        assert query("select time_entry_id from time_entries") == [(1,)]

    def test_file_is_free_during_requests(self, run, toggl, later, other_process):
        run("sync")
        later(days=1)
        toggl.tags[30] = "deep"
        toggl.save(1, tag_ids=[30])
        toggl.requests.clear()
        toggl.before_answer = lambda path: other_process().communicate()

        assert run("sync")[0] == 0
        assert "/me/time_entries" in toggl.paths

    def test_unreadable_file_is_reported(self, run, toggl, database):
        database.parent.mkdir()
        database.write_text("no database")
        exit_code, _, stderr = run("sync")

        assert exit_code == 1
        assert f"The local history {database} cannot be opened" in stderr
        assert "not a valid DuckDB database file" in stderr


@pytest.fixture
def tracked(toggl):
    """A time entry with project, client and tags."""
    toggl.clients[50] = "Acme"
    toggl.projects[20] = {"name": "Reports", "client_id": 50}
    toggl.tags |= {30: "office", 31: "deep"}
    toggl.save(1, project_id=20, tag_ids=[30, 31])


NAMES = "select project, client, tags from time_entries order by time_entry_id"


class TestNames:
    def test_views_show_names(self, run, toggl, tracked, query):
        toggl.save(2)
        run("sync")

        assert query(NAMES) == [("Reports", "Acme", ["deep", "office"]), (None, None, [])]
        assert query("select project, client, tags from versions where time_entry_id = 1") == [
            ("Reports", "Acme", ["deep", "office"])
        ]

    def test_sync_without_unknown_names_needs_one_request(self, run, toggl, tracked, later):
        run("sync")
        toggl.requests.clear()
        later(days=1)
        run("sync")
        toggl.save(1, description="Changed")
        toggl.save(2, project_id=20, tag_ids=[31])
        run("sync")

        assert toggl.paths == ["/me/time_entries", "/me/time_entries"]

    @pytest.mark.parametrize(
        "unknown", ({"project_id": 21, "tag_ids": []}, {"project_id": 22, "tag_ids": []}, {"tag_ids": [32]})
    )
    def test_unknown_name_refreshes_all_names(self, run, toggl, tracked, later, query, unknown):
        run("sync")
        toggl.projects[20]["name"] = "Reporting"
        toggl.clients |= {50: "Acme Inc.", 51: "Globex"}
        toggl.projects |= {21: {"name": "Website", "client_id": 51}, 22: {"name": "Internal", "client_id": None}}
        toggl.tags |= {31: "focus", 32: "travel"}
        later(days=1)
        toggl.save(2, **unknown)
        run("sync")

        assert query(NAMES)[0] == ("Reporting", "Acme Inc.", ["focus", "office"])

    def test_renamed_project_and_client_are_updated_with_one_request(self, run, toggl, tracked, later, query):
        run("sync")
        toggl.projects[20]["name"] = "Reporting"
        toggl.clients[50] = "Acme Inc."
        later(days=1)
        toggl.save(1, description="Changed")
        toggl.requests.clear()
        run("sync")

        assert query("select project, client from time_entries") == [("Reporting", "Acme Inc.")]
        assert toggl.paths == ["/me/time_entries"]

    def test_renamed_tag_is_updated(self, run, toggl, tracked, later, query):
        run("sync")
        toggl.tags[31] = "focus"
        later(days=1)
        toggl.save(1, description="Changed")
        run("sync")

        assert query("select tags from time_entries") == [(["focus", "office"],)]

    def test_rename_adds_no_version(self, run, toggl, tracked):
        run("sync")
        toggl.projects[20]["name"] = "Reporting"
        toggl.tags[31] = "focus"

        assert run("sync")[1] == "Nothing changed since the last sync.\n"

    def test_names_of_deleted_projects_and_tags_stay_visible_in_earlier_versions(
        self, run, toggl, tracked, later, query
    ):
        run("sync")
        later(days=1)
        toggl.projects.clear()
        toggl.clients.clear()
        toggl.tags.clear()
        toggl.save(1, project_id=None, tag_ids=[])
        run("sync")

        assert query("select project, client, tags from versions order by version") == [
            ("Reports", "Acme", ["deep", "office"]),
            (None, None, []),
        ]

    def test_archived_project_that_toggl_does_not_list_has_a_name(self, run, toggl, tracked, query):
        """The time entry itself names its project and client."""
        toggl.unlisted = {"/me/projects", "/me/clients"}
        run("sync")

        assert query("select project, client from time_entries") == [("Reports", "Acme")]

    def test_empty_names_without_a_project_are_ignored(self, run, toggl, query):
        toggl.save(1, project_name="", client_name="", client_id=None)

        assert run("sync")[0] == 0
        assert query(NAMES) == [(None, None, [])]


class TestAccount:
    @pytest.fixture
    def other_credentials(self, config, toggl, monkeypatch):
        def use(token, account):
            toggl.accounts[token] = account
            monkeypatch.setattr(config, "api_token", token)

        return use

    def test_other_account_is_refused(self, run, toggl, database, query, other_credentials):
        toggl.save(1)
        run("sync")
        other_credentials("other-token", account=2)
        toggl.save(2)
        toggl.requests.clear()
        exit_code, stdout, stderr = run("sync")

        assert (exit_code, stdout) == (1, "")
        assert f"The local history {database} belongs to another Toggl account" in stderr
        assert "TGL_DB" in stderr
        assert toggl.paths == ["/me"]
        assert query("select time_entry_id from time_entries") == [(1,)]

    def test_new_token_of_the_same_account_is_checked_once(self, run, toggl, other_credentials):
        run("sync")
        other_credentials("new-token", account=1)
        toggl.requests.clear()
        run("sync")
        run("sync")

        assert toggl.paths == ["/me", "/me/time_entries", "/me/time_entries"]

    def test_account_that_claims_the_database_during_the_sync_wins(
        self, run, config, toggl, query, other_credentials, monkeypatch
    ):
        """Two first syncs with different accounts can run at the same time."""

        def first_sync_of_other_account(path):
            if path == "/me/time_entries":
                toggl.before_answer = lambda path: None
                other_credentials("other-token", account=2)
                run("sync")
                monkeypatch.setattr(config, "api_token", "token")
                toggl.save(1)

        toggl.before_answer = first_sync_of_other_account
        exit_code, _, stderr = run("sync")

        assert exit_code == 1
        assert "belongs to another Toggl account" in stderr
        assert query("from versions") == []

    def test_token_is_neither_stored_nor_logged(self, run, toggl, database, tmp_path, config, monkeypatch):
        token = "1971800d4d82861d8f2c1651fea4d212"
        toggl.accounts = {token: 1}
        toggl.save(1)
        log_file = tmp_path / "tgl.log"
        monkeypatch.setattr(config, "api_token", token)
        monkeypatch.setattr(config, "file_logging", True)
        monkeypatch.setattr(config, "file_logging_path", str(log_file))
        exit_code, stdout, stderr = run("--debug", "sync")

        assert exit_code == 0
        assert "api_token" in log_file.read_text()
        assert token not in stdout + stderr + log_file.read_text()
        assert all(token.encode() not in path.read_bytes() for path in database.parent.iterdir())


class TestDatabasePath:
    def test_defaults_to_the_home_directory(self, run, toggl, tmp_path, monkeypatch):
        monkeypatch.delenv("TGL_DB")
        monkeypatch.setenv("HOME", str(tmp_path))
        run("sync")

        assert (tmp_path / ".tgl" / "tgl.db").exists()
        assert (tmp_path / ".tgl").stat().st_mode & 0o777 == 0o700
