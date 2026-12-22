# Toggl API

What earlier sessions found out about Toggl's API v9. **Observed** was seen on a Free test account in December 2026, **documented** is Toggl's word, **unconfirmed** needs a check before you build on it.

## Request quota

- 30 requests per hour on the Free plan, counted separately for `/me` endpoints and for workspace endpoints (observed).
- `GET /me/quota` lists what is left of both and when they reset. It still answers when they are used up (observed).
- Successful responses and those for a used-up quota carry `X-Toggl-Quota-Remaining` and `X-Toggl-Quota-Resets-In` (seconds), a 400 does not (observed). A used-up quota answers 402, the same status as a missing Premium plan; `_is_quota_exhausted` in `tgl/utils/others.py` tells them apart.
- On top of the quota, stay at one request per second (documented).
- The integration tests empty the account first. That alone costs 18 requests, plus one for each leftover (counted; #21 is about reducing it).

Spend the quota last: get a new live test or script to pass against a simulated Toggl first (`tests/unit/cli/fake_toggl.py`), then check `/me/quota`, then run it live once. Probe scripts draw on the same quota as the tests.

To drive the real CLI against a local server, set `tgl.app.TOGGL_URL` before calling `tgl.app.main()`.

## `GET /me/time_entries?since=<unix time>`

- Reaches back three months at most. Older values answer 400, "Since cannot be older than 3 months" (observed).
- Returns at most 1000 time entries (documented). `tgl sync` takes 1000 as a sign that some are missing.
- Includes deleted time entries, with `server_deleted_at` set. Deleting removes the tags and stops a running time entry (observed).
- Nothing changed answers `[]` (observed).
- `meta=true` adds `project_name`, `client_id` and `client_name` (observed).
- Renaming a project, client or tag leaves `at` of its time entries as it was. Deleting a project updates it (observed), deleting a tag is unconfirmed.

`/me/projects`, `/me/clients` and `/me/tags` take `since` as well (documented).

## Older time entries

- The Reports API v3 has them: `POST /reports/api/v3/workspace/{id}/search/time_entries`, 50 rows per page, next page through the `X-Next-Row-Number` response header (documented). Whether the Free plan may use it is unconfirmed.
- Toggl keeps no history of your own edits on any plan: the audit log is Premium and only covers changes made by others (documented). A time entry has no creation time either.

## Reading the documentation

WebFetch gets empty pages from `engineering.toggl.com`. Use `curl -sL`:

- One page per resource: `https://engineering.toggl.com/docs/track/api/time_entries/`, `.../api/me/` and so on. They are about 500 KB, so save them and strip the tags. Paths without `/track/` are empty redirect pages.
- OpenAPI files, better for looking up fields: `https://engineering.toggl.com/docs/track/openapi/` links to `/assets/files/api-<hash>.json`, `reports-<hash>.json` and `webhooks-<hash>.json`.
