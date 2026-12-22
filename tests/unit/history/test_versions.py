from datetime import UTC, datetime

import pytest

from tgl.history.versions import new_versions

FIRST_SYNC = datetime(2026, 12, 1, 6, tzinfo=UTC)
SECOND_SYNC = datetime(2026, 12, 2, 6, tzinfo=UTC)


def payload(**changes):
    """A time entry as GET /me/time_entries returns it."""
    return {
        "id": 1,
        "workspace_id": 10,
        "project_id": 20,
        "task_id": None,
        "billable": False,
        "start": "2026-11-30T08:00:00+00:00",
        "stop": "2026-11-30T09:00:00+00:00",
        "duration": 3600,
        "description": "Write report",
        "tags": ["deep", "office"],
        "tag_ids": [30, 31],
        "at": "2026-11-30T09:00:01.123456Z",
        "server_deleted_at": None,
    } | changes


def edited(**changes):
    return payload(**{"at": "2026-12-01T12:00:00.000001Z"} | changes)


@pytest.fixture
def known():
    return new_versions([], [payload()], FIRST_SYNC)


class TestNewVersions:
    def test_unknown_time_entry_is_a_new_version(self):
        (version,) = new_versions([], [payload()], FIRST_SYNC)

        assert version.time_entry_id == 1
        assert version.content.description == "Write report"
        assert version.content.start == datetime(2026, 11, 30, 8, tzinfo=UTC)
        assert version.content.stop == datetime(2026, 11, 30, 9, tzinfo=UTC)
        assert not version.deleted
        assert version.changed_at == datetime(2026, 11, 30, 9, 0, 1, 123456, tzinfo=UTC)
        assert version.seen_at == FIRST_SYNC
        assert version.raw == payload()

    def test_unchanged_time_entry_adds_nothing(self, known):
        assert new_versions(known, [payload()], SECOND_SYNC) == []

    @pytest.mark.parametrize(
        "change",
        (
            {"description": "Write final report"},
            {"start": "2026-11-30T07:00:00+00:00"},
            {"stop": "2026-11-30T10:00:00+00:00"},
            {"project_id": None},
            {"project_id": 21},
            {"task_id": 40},
            {"tag_ids": [30]},
            {"billable": True},
            {"workspace_id": 11},
        ),
    )
    def test_edited_time_entry_is_a_new_version(self, known, change):
        (version,) = new_versions(known, [edited(**change)], SECOND_SYNC)

        assert version.changed_at == datetime(2026, 12, 1, 12, 0, 0, 1, tzinfo=UTC)
        assert version.seen_at == SECOND_SYNC

    def test_deleted_time_entry_is_a_new_version(self, known):
        (version,) = new_versions(known, [edited(server_deleted_at="2026-12-01T12:00:00+00:00")], SECOND_SYNC)

        assert version.deleted

    def test_time_entry_created_and_deleted_between_two_syncs_is_a_new_version(self):
        (version,) = new_versions([], [payload(server_deleted_at="2026-12-01T12:00:00+00:00")], FIRST_SYNC)

        assert version.deleted

    def test_change_to_a_deleted_time_entry_adds_nothing(self):
        deletion = {"server_deleted_at": "2026-12-01T12:00:00+00:00"}
        known = new_versions([], [edited(**deletion)], FIRST_SYNC)

        assert new_versions(known, [edited(**deletion, project_id=None, tag_ids=[])], SECOND_SYNC) == []

    def test_restored_time_entry_is_a_new_version(self):
        known = new_versions([], [payload(server_deleted_at="2026-11-30T12:00:00+00:00")], FIRST_SYNC)

        (version,) = new_versions(known, [edited()], SECOND_SYNC)

        assert not version.deleted

    def test_time_entry_is_compared_with_its_latest_version(self, known):
        changed = new_versions(known, [edited(description="Changed")], SECOND_SYNC)

        (version,) = new_versions(changed + known, [payload(at="2026-12-02T12:00:00Z")], SECOND_SYNC)

        assert version.content == known[0].content

    def test_state_older_than_the_latest_version_adds_nothing(self):
        """Two syncs can overlap: the one that asked Toggl first may be the last one to store."""
        known = new_versions([], [edited(description="Newer")], SECOND_SYNC)

        assert new_versions(known, [payload(description="Older")], FIRST_SYNC) == []


class TestSameContentFromAnotherEndpoint:
    @pytest.mark.parametrize(
        "same",
        (
            {"start": "2026-11-30T08:00:00Z", "stop": "2026-11-30T09:00:00Z"},
            {"start": "2026-11-30T17:00:00+09:00", "stop": "2026-11-30T18:00:00+09:00"},
            {"start": "2026-11-30T08:00:00.654321Z", "stop": "2026-11-30T09:00:00.654321Z"},
            {"tag_ids": [31, 30]},
            {"tags": ["deep", "renamed"]},
            {"project_name": "Reports", "client_name": "Acme"},
        ),
    )
    def test_is_no_change(self, known, same):
        assert new_versions(known, [edited(**same)], SECOND_SYNC) == []

    @pytest.mark.parametrize(
        ("field", "one", "other"), (("description", None, ""), ("tag_ids", None, []), ("billable", None, False))
    )
    def test_missing_and_empty_are_the_same(self, field, one, other):
        known = new_versions([], [payload(**{field: one})], FIRST_SYNC)

        assert new_versions(known, [edited(**{field: other})], SECOND_SYNC) == []


class TestRunningTimeEntry:
    def test_has_no_stop(self):
        (version,) = new_versions([], [payload(stop=None, duration=-1)], FIRST_SYNC)

        assert version.content.stop is None

    def test_is_replaced_by_the_finished_one(self):
        known = new_versions([], [payload(stop=None, duration=-1)], FIRST_SYNC)

        (version,) = new_versions(known, [edited()], SECOND_SYNC)

        assert version.content.stop == datetime(2026, 11, 30, 9, tzinfo=UTC)

    def test_time_entry_with_only_a_duration_is_not_running(self):
        (version,) = new_versions([], [payload(stop=None, duration=1800)], FIRST_SYNC)

        assert version.content.stop == datetime(2026, 11, 30, 8, 30, tzinfo=UTC)
