# Other tools read the history through views and write through Toggl

Toggl stays the system of record. Other tools may read `tgl.db` only through its documented views, and they change time entries only in Toggl, never in the file. That way every change, whether made in the web client or by a script, arrives through the same sync and becomes a version, and the tables behind the views stay free to change.

## Consequences

- The views are a public contract: renaming or removing a column is a breaking change.
- A script that rewrites time entries can set a mark first, which keeps the state before and after apart.
- Dropping Toggl entirely would mean revisiting this decision.
