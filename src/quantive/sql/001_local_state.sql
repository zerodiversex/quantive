create table if not exists local_state (
    kind text not null,
    item_key text not null,
    local_path text not null,
    body jsonb not null,
    updated_at timestamptz not null default now(),
    primary key (kind, item_key)
);
