import duckdb


class TestSync:
    def test_stores_every_state_of_a_time_entry(self, cmd, factories, database):
        project = factories.ProjectFactory()
        entry = factories.TimeEntryFactory(description="Before", project=project, tags={"tgl-sync"})
        entry_id = entry.id  # deleting the entry clears it
        assert cmd("sync").obj.exit_code == 0

        entry.description = "After"
        entry.save()
        assert cmd("sync").obj.exit_code == 0
        assert cmd("sync").obj.output == "Nothing changed since the last sync.\n"

        entry.delete()
        assert cmd("sync").obj.exit_code == 0

        with duckdb.connect(str(database), read_only=True) as connection:
            versions = connection.execute(
                "select version, description, project, tags, deleted from versions where time_entry_id = ? order by 1",
                [entry_id],
            ).fetchall()

        assert versions[:2] == [
            (1, "Before", project.name, ["tgl-sync"], False),
            (2, "After", project.name, ["tgl-sync"], False),
        ]
        assert [(version, deleted) for version, *_, deleted in versions[2:]] == [(3, True)]
