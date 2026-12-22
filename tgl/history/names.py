"""Current names of projects, clients and tags. Pure: neither talks to Toggl nor to the database."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from tgl.history.versions import Payload


@dataclass(frozen=True)
class Project:
    name: str
    client_id: int | None


@dataclass(frozen=True)
class Names:
    """Names by ID."""

    projects: Mapping[int, Project] = field(default_factory=dict)
    clients: Mapping[int, str] = field(default_factory=dict)
    tags: Mapping[int, str] = field(default_factory=dict)

    def updated_by(self, newer: "Names") -> "Names":
        return Names(
            projects={**self.projects, **newer.projects},
            clients={**self.clients, **newer.clients},
            tags={**self.tags, **newer.tags},
        )

    def cover(self, entries: Iterable[Payload]) -> bool:
        """Whether all projects, clients and tags of these time entries are known, tags also by their current name."""
        return all(
            entry.get("project_id") in {None, *self.projects}
            and entry.get("client_id") in {None, *self.clients}
            and self._cover_tags(entry)
            for entry in entries
        )

    def _cover_tags(self, entry: Payload) -> bool:
        # A time entry lists the IDs and the names of its tags, but not which belong together.
        known = {self.tags.get(tag_id) for tag_id in entry.get("tag_ids") or ()}
        return known == set(entry.get("tags") or ())


def names_in(entries: Iterable[Payload]) -> Names:
    """The names that time entries contain when they are requested with 'meta=true'. Tags are not included."""
    named = [entry for entry in entries if entry.get("project_id") and entry.get("project_name")]
    return Names(
        projects={entry["project_id"]: Project(entry["project_name"], entry.get("client_id")) for entry in named},
        clients={
            entry["client_id"]: entry["client_name"]
            for entry in named
            if entry.get("client_id") and entry.get("client_name")
        },
    )


def read_names(projects: Iterable[Payload], clients: Iterable[Payload], tags: Iterable[Payload]) -> Names:
    return Names(
        projects={project["id"]: Project(project["name"], project.get("client_id")) for project in projects},
        clients={client["id"]: client["name"] for client in clients},
        tags={tag["id"]: tag["name"] for tag in tags},
    )
