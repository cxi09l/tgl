# Local history

Toggl only holds the current state of a time entry. `tgl sync` keeps the earlier ones: it fetches everything that was created, edited or deleted in Toggl since the last sync and stores it as new versions. It never changes anything in Toggl.

```shell
$ tgl sync
Stored 12 new versions.
```

The history is a [DuckDB](https://duckdb.org/) file at `~/.tgl/tgl.db`. Set the environment variable `TGL_DB` to use a different file.

## What a sync covers

* The first sync creates the file and covers everything that changed during the last three months (88 days, to stay within Toggl's limit).
* Changes between two syncs collapse into one version. Sync more often to see more of them.
* If a sync fails, nothing is stored and the next one fetches the same changes again.
* If the last sync was more than three months ago, or 1000 or more time entries changed since then, the sync fails, because Toggl does not report all changes in these cases. Later syncs fail as well. You can then only start a new history in a different file (`TGL_DB`); the old one stays readable.

## Names of projects, clients and tags

Only the current names are kept, so earlier versions show them as well. Renaming something is not a change of the time entries using it and adds no version.

To save requests (Toggl's Free plan allows 30 per hour), a sync normally needs a single one. A new name therefore appears with the next change to a time entry that uses the project, client or tag. All names are refreshed, with three more requests, when a changed time entry has an unknown project, client or tag, or a renamed tag.

## One file, one account

The file belongs to the Toggl account of its first sync. A sync with a different account is refused; use a file of its own for it through `TGL_DB`. To notice the difference, the file contains a salted hash of the credentials, never the credentials themselves.

## Reading the history

Read it with the [DuckDB CLI](https://duckdb.org/docs/current/clients/cli/overview) or any other DuckDB client:

```shell
$ duckdb -readonly ~/.tgl/tgl.db
```

* Only read the views `time_entries` and `versions`. Everything in the schema `internal` can change without notice.
* Never change the file. Change time entries in Toggl, the next sync brings the change here.
* DuckDB locks the file, even for reading. While it is open in another program, `tgl sync` waits up to five seconds and then gives up.

### View `time_entries`

The current state of all time entries, one row each. Deleted ones are not included.

| Column | Type | Description |
| ------ | ---- | ----------- |
| `time_entry_id` | bigint | ID in Toggl |
| `changed_at` | timestamptz | When the time entry was last changed in Toggl |
| `seen_at` | timestamptz | When the sync saw this state |
| `start` | timestamptz | |
| `stop` | timestamptz | Null while the time entry is running |
| `duration_seconds` | bigint | Null while the time entry is running |
| `description` | varchar | Empty if there is none |
| `project_id` | bigint | |
| `project` | varchar | Current name |
| `client_id` | bigint | Client that the project currently belongs to |
| `client` | varchar | Current name |
| `tag_ids` | bigint[] | Empty if there are none |
| `tags` | varchar[] | Current names in alphabetical order. A tag that Toggl does not name is missing here, but not in `tag_ids` |
| `task_id` | bigint | |
| `billable` | boolean | |
| `workspace_id` | bigint | |

### View `versions`

All versions of all time entries, including deletions. It has the columns of `time_entries` and these:

| Column | Type | Description |
| ------ | ---- | ----------- |
| `version` | bigint | Counts the versions of a time entry, starting with 1 for the oldest |
| `is_current` | boolean | Whether this is the latest version |
| `deleted` | boolean | Whether the time entry was deleted. The other columns keep its last content, except that deleting a running time entry also stops it |
| `raw` | json | The time entry as returned by Toggl |

### Examples

All times have a time zone. Name yours to get the right day.

Hours per day and project:

```sql
select
    (start at time zone 'Europe/Berlin')::date as day,
    project,
    round(sum(duration_seconds) / 3600, 2) as hours
from time_entries
where start >= now() - interval 14 days
group by all
order by day, project;
```

Hours per tag:

```sql
select tag, round(sum(duration_seconds) / 3600, 2) as hours
from (select unnest(tags) as tag, duration_seconds from time_entries)
group by tag
order by hours desc;
```

Everything that was edited or deleted, with all versions:

```sql
select time_entry_id, version, changed_at, deleted, start, stop, project, description
from versions
where time_entry_id in (select time_entry_id from versions where version > 1 or deleted)
order by time_entry_id, version;
```

All time entries as they were at a certain moment:

```sql
from versions
where changed_at <= timestamptz '2026-12-01 00:00:00+01:00'
qualify row_number() over (partition by time_entry_id order by version desc) = 1 and not deleted;
```
