-- Nano Recap initial schema
create table if not exists recap_jobs (
    id uuid primary key default gen_random_uuid(),
    kind text not null check (kind in ('ocr', 'render')),
    status text not null default 'queued' check (status in ('queued', 'processing', 'done', 'failed')),
    source_id text not null,
    chapter_id text not null,
    manga_title text not null default '',
    chapter_label text not null default '',
    direction text not null default 'rtl',
    voice_id text,
    attribution jsonb not null default '{}'::jsonb,
    payload jsonb not null default '{}'::jsonb,
    result jsonb,
    error text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists recap_jobs_created_idx on recap_jobs (created_at desc);

create table if not exists recap_settings (
    key text primary key,
    value text not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
