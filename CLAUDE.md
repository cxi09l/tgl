# tgl

## Agent skills

### Issue tracker

GitHub Issues on `sekR4/tgl`, via the `gh` CLI. Every new issue goes on the `tgl` project board: create it with `--project tgl`. See `docs/agents/issue-tracker.md`.

### Triage labels

Default five-role vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` + `docs/adr/` at repo root. See `docs/agents/domain.md`.

## Toggl API

Request quotas, limits of `since`, how deleted time entries look, and how to read Toggl's documentation: `docs/agents/toggl-api.md`. Read it before you call the live API, run or write an integration test, or look up an endpoint.

## Toggl accounts

The integration tests take `TOGGL_API_TOKEN` and `TOGGL_DEFAULT_WORKSPACE_ID` of a disposable **test account** from the environment (see `CONTRIBUTING.md`, "Tests") and wipe that account on start. They only run when selected with `-m`; plain `uv run pytest` runs the unit tests, which ignore these variables. Both variables override the config file (`.tglrc`), so wherever they are exported — typically repo-wide via direnv — every `tgl` call hits the test account. The same place should export `TGL_DB` (see `CONTRIBUTING.md`), because `tgl sync` ties its database to one account.

To read from the **personal account** in the config file, drop these variables for that one command:

```
env -u TOGGL_API_TOKEN -u TOGGL_DEFAULT_WORKSPACE_ID -u TGL_DB tgl <command>
```
