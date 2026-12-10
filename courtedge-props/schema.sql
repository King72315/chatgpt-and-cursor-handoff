create table if not exists public.courtedge_prop_slates (
 id uuid primary key default gen_random_uuid(), topic text not null unique,
 slate_date date not null unique, payload jsonb not null, source_health jsonb not null,
 published_at timestamptz not null default now()
);
create table if not exists public.courtedge_prop_slate_backups (
 id uuid primary key default gen_random_uuid(), slate_id uuid not null references public.courtedge_prop_slates(id),
 topic text not null unique, payload jsonb not null, backed_up_at timestamptz not null default now()
);
create table if not exists public.courtedge_prop_outcomes (
 id bigint generated always as identity primary key, slate_date date not null, pick_id text not null,
 game_id bigint not null, athlete_id bigint not null, status text not null check(status in ('PENDING','IN_PROGRESS','AWAITING_RESULT','WON','LOST','VOID','LINEUP_CHANGED')),
 actual numeric null, reason text null, source text not null, recorded_at timestamptz not null default now()
);
create index if not exists courtedge_prop_outcomes_pick_time on public.courtedge_prop_outcomes(pick_id,recorded_at desc);
create table if not exists public.courtedge_prop_book_lines (
 id bigint generated always as identity primary key, slate_date date not null, pick_id text not null,
 line numeric not null, book text null, recorded_at timestamptz not null default now()
);
create table if not exists public.courtedge_prop_adjustments (
 id bigint generated always as identity primary key, effective_date date not null, lane text not null,
 setting text not null, old_value numeric not null, new_value numeric not null, reason text not null,
 report jsonb not null, recorded_at timestamptz not null default now()
);
create or replace function public.reject_courtedge_prop_mutation() returns trigger language plpgsql as $$ begin raise exception 'CourtEdge prop records are append-only'; end $$;
drop trigger if exists courtedge_prop_slates_immutable on public.courtedge_prop_slates;
create trigger courtedge_prop_slates_immutable before update or delete on public.courtedge_prop_slates for each row execute function public.reject_courtedge_prop_mutation();
create or replace function public.backup_courtedge_prop_slate() returns trigger language plpgsql as $$
begin
 insert into public.courtedge_prop_slate_backups(slate_id,topic,payload) values(new.id,new.topic,new.payload) on conflict(topic) do nothing;
 return new;
end $$;
drop trigger if exists courtedge_prop_slates_backup_after_insert on public.courtedge_prop_slates;
create trigger courtedge_prop_slates_backup_after_insert after insert on public.courtedge_prop_slates for each row execute function public.backup_courtedge_prop_slate();
drop trigger if exists courtedge_prop_backups_immutable on public.courtedge_prop_slate_backups;
create trigger courtedge_prop_backups_immutable before update or delete on public.courtedge_prop_slate_backups for each row execute function public.reject_courtedge_prop_mutation();
drop trigger if exists courtedge_prop_outcomes_immutable on public.courtedge_prop_outcomes;
create trigger courtedge_prop_outcomes_immutable before update or delete on public.courtedge_prop_outcomes for each row execute function public.reject_courtedge_prop_mutation();
alter table public.courtedge_prop_slates enable row level security;
alter table public.courtedge_prop_slate_backups enable row level security;
alter table public.courtedge_prop_outcomes enable row level security;
alter table public.courtedge_prop_book_lines enable row level security;
alter table public.courtedge_prop_adjustments enable row level security;
revoke all on public.courtedge_prop_slates,public.courtedge_prop_slate_backups,public.courtedge_prop_outcomes,public.courtedge_prop_book_lines,public.courtedge_prop_adjustments from anon,authenticated;
grant select,insert on public.courtedge_prop_slates,public.courtedge_prop_slate_backups,public.courtedge_prop_outcomes,public.courtedge_prop_book_lines,public.courtedge_prop_adjustments to service_role;
grant usage,select on all sequences in schema public to service_role;
