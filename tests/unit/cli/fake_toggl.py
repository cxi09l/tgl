import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import requests

THREE_MONTHS = timedelta(days=92)


class FakeToggl:
    """Answers the GET requests of a sync like Toggl does, from the state that a test sets up."""

    def __init__(self, clock):
        self.clock = clock
        self.accounts = {"token": 1}
        self.entries = {}
        self.projects = {}
        self.clients = {}
        self.tags = {}
        self.requests = []
        self.before_answer = lambda path: None
        self.exhausted = set()
        self.unlisted = set()
        self.blank = set()

    @property
    def paths(self):
        return [urlsplit(url).path.removeprefix("/api/v9") for url in self.requests]

    def save(self, entry_id, **changes):
        """Create or edit a time entry, as the web client would."""
        entry = self.entries.get(entry_id) or {
            "id": entry_id,
            "workspace_id": 10,
            "project_id": None,
            "task_id": None,
            "billable": False,
            "start": "2026-12-01T08:00:00+00:00",
            "stop": "2026-12-01T09:00:00+00:00",
            "duration": 3600,
            "description": "Write report",
            "tag_ids": [],
            "server_deleted_at": None,
        }
        self.entries[entry_id] = entry | {"at": self._now().isoformat()} | changes

    def delete(self, entry_id):
        self.save(entry_id, server_deleted_at=self._now().isoformat(timespec="seconds"))

    def get(self, url, auth, **_):
        self.requests.append(url)
        parts = urlsplit(url)
        path = parts.path.removeprefix("/api/v9")
        self.before_answer(path)

        if path in self.exhausted:
            return _response(402, "", {"X-Toggl-Quota-Remaining": "0", "X-Toggl-Quota-Resets-In": "600"})
        if auth.username not in self.accounts:
            return _response(403, "")
        if path in self.blank:
            return _response(200, None)
        return self._answer(path, parse_qs(parts.query), auth)

    def _answer(self, path, query, auth):
        if path == "/me":
            return _response(200, {"id": self.accounts[auth.username], "api_token": auth.username})
        if path == "/me/time_entries":
            return self._time_entries(datetime.fromtimestamp(int(query["since"][0]), UTC), "meta" in query)
        if path in self.unlisted:
            return _response(200, [])
        if path == "/me/projects":
            return _response(200, [{"id": key, **project} for key, project in self.projects.items()])
        if path == "/me/clients":
            return _response(200, [{"id": key, "name": name} for key, name in self.clients.items()])
        if path == "/me/tags":
            return _response(200, [{"id": key, "name": name} for key, name in self.tags.items()])
        raise AssertionError(f"Unexpected request: {path}")

    def _time_entries(self, since, meta):
        if since < self._now() - THREE_MONTHS:
            return _response(400, "Since cannot be older than 3 months")

        changed = [entry for entry in self.entries.values() if datetime.fromisoformat(entry["at"]) >= since]
        return _response(200, [entry | self._names(entry, meta) for entry in changed])

    def _names(self, entry, meta):
        names = {"tags": sorted(self.tags[tag] for tag in entry["tag_ids"])}
        project = self.projects.get(entry["project_id"])
        if meta and project:
            names["project_name"] = project["name"]
            if project["client_id"]:
                names |= {"client_id": project["client_id"], "client_name": self.clients[project["client_id"]]}
        return names

    def _now(self):
        return datetime.fromtimestamp(self.clock.return_value, UTC)


def _response(status_code, body, headers=None):
    response = requests.Response()
    response.status_code = status_code
    response.headers.update(headers or {})
    response._content = json.dumps(body).encode()
    return response
