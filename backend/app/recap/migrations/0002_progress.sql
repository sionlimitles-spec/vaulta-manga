-- Add render progress tracking to recap jobs
alter table recap_jobs add column if not exists progress real not null default 0;
