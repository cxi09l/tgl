# tgl

Command-line client for Toggl Track that keeps a local history of time entries, including how they looked before they were changed or deleted in Toggl.

## Language

**Time entry**:
A tracked interval in Toggl, with start, stop, description, project and tags. Toggl holds only its current state.
_Avoid_: Record, booking

**Version**:
The content of a time entry as seen by a sync. A time entry has one version per observed change; a deletion is a version too. Changes between two syncs collapse into one version.
_Avoid_: Revision, snapshot

**Sync**:
Fetching what changed in Toggl since the last time and storing it as new versions. Never changes anything in Toggl.
_Avoid_: Pull, import

**Mark**:
A named point in time, set by the user, that preserves how the time entries looked then. A time entry is covered by the first mark after its end.
_Avoid_: Snapshot, checkpoint, tag (a tag is a label on a time entry)

**Marked version**:
The version of a time entry that was current at the mark covering it. A time entry added after that mark for an earlier period has none.
_Avoid_: Original, real entry
