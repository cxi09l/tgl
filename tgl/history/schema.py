"""
The database behind the local history. Other tools read the views, which are a public contract (docs/history.md,
docs/adr/0002). The tables in the schema 'internal' can change at any time.
"""

SCHEMA = """
create schema if not exists internal;

create table if not exists internal.versions (
    time_entry_id bigint not null,
    changed_at timestamptz not null,
    seen_at timestamptz not null,
    deleted boolean not null,
    workspace_id bigint not null,
    description text not null,
    start timestamptz not null,
    stop timestamptz,
    project_id bigint,
    task_id bigint,
    tag_ids bigint[] not null,
    billable boolean not null,
    raw json not null,
    primary key (time_entry_id, seen_at)
);

create table if not exists internal.projects (id bigint primary key, name text not null, client_id bigint);
create table if not exists internal.clients (id bigint primary key, name text not null);
create table if not exists internal.tags (id bigint primary key, name text not null);

-- One row, written by every successful sync.
create table if not exists internal.sync_state (
    account_id bigint not null,
    credentials_salt blob not null,
    credentials_digest blob not null,
    synced_until timestamptz not null
);

create view if not exists versions as
select
    v.time_entry_id,
    row_number() over history as version,
    lead(v.seen_at) over history is null as is_current,
    v.deleted,
    v.changed_at,
    v.seen_at,
    v.start,
    v.stop,
    date_diff('second', v.start, v.stop) as duration_seconds,
    v.description,
    v.project_id,
    p.name as project,
    p.client_id,
    c.name as client,
    v.tag_ids,
    coalesce(
        (select list(t.name order by t.name) from internal.tags t where list_contains(v.tag_ids, t.id)), []
    ) as tags,
    v.task_id,
    v.billable,
    v.workspace_id,
    v.raw
from internal.versions v
left join internal.projects p on p.id = v.project_id
left join internal.clients c on c.id = p.client_id
window history as (partition by v.time_entry_id order by v.changed_at, v.seen_at);

create view if not exists time_entries as
select * exclude (version, is_current, deleted, raw)
from versions
where is_current and not deleted;
"""
