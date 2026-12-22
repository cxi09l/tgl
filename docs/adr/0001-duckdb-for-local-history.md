# DuckDB for the local history

The local history exists to be analysed, so it lives in a DuckDB file (`~/.tgl/tgl.db`) rather than SQLite, although DuckDB locks the file per process: while any other process has it open, even read-only, a sync cannot write. We accept that because a sync that could not write loses little. The next one fetches everything changed since the last successful sync.

## Considered Options

- **SQLite**: ships with Python and allows readers alongside one writer, but has no native timestamp type and is weaker for analytical queries.

## Consequences

- Connections are opened late and closed early; no network request happens while the file is locked.
- Changes made between a failed sync and the next one collapse into a single version.
