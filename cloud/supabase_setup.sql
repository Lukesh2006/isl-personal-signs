-- Personal ISL Signs: one-time Supabase setup.
-- Paste all of this into Supabase → SQL Editor → New query, then press Run.
-- Safe to run again: it only creates what is missing.

-- 1. The table holding every teammate's sign examples.
create table if not exists public.sign_examples (
  id          uuid primary key default gen_random_uuid(),
  owner       uuid not null references auth.users (id) on delete cascade,
  owner_email text not null default '',
  label       text not null check (char_length(label) between 1 and 40),
  kind        text not null default 'isl_variant' check (kind in ('isl_variant', 'custom_gesture')),
  frames      jsonb not null,          -- 278 numbers per frame, from the browser's MediaPipe
  gate        jsonb,                   -- the reliability check's result when it was saved
  clip_path   text,                    -- the video in the private "sign-clips" bucket
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create index if not exists sign_examples_owner_idx on public.sign_examples (owner, created_at);
create index if not exists sign_examples_updated_idx on public.sign_examples (updated_at);

-- Keep updated_at current if a row is ever edited in the dashboard
-- (the server uses it to pick up changes without reloading everything).
create or replace function public.sign_examples_touch() returns trigger
language plpgsql set search_path = '' as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

drop trigger if exists sign_examples_touch on public.sign_examples;
create trigger sign_examples_touch before update on public.sign_examples
  for each row execute function public.sign_examples_touch();

-- 2. Row-level security: a signed-in person can read only their own examples.
--    Saving and deleting go through the site's server (it checks each clip first),
--    so there are no insert/update/delete rules for visitors.
alter table public.sign_examples enable row level security;

drop policy if exists "read own examples" on public.sign_examples;
create policy "read own examples" on public.sign_examples
  for select to authenticated using ((select auth.uid()) = owner);

-- Table access for the Data API (needed when "Grant API access to new tables
-- automatically" was left off). Visitors can only read, and RLS limits that to their own rows;
-- the server's secret key (service_role) saves and deletes.
grant usage on schema public to authenticated, service_role;
revoke all on public.sign_examples from anon, authenticated;
grant select on public.sign_examples to authenticated;
grant select, insert, update, delete on public.sign_examples to service_role;

-- 3. A private bucket for the video clips (only the server can read or write it).
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('sign-clips', 'sign-clips', false, 10485760, array['video/webm', 'video/mp4'])
on conflict (id) do nothing;

-- Check: should list the table and the bucket.
select 'table ready' as status, count(*) as examples from public.sign_examples
union all
select 'bucket ready', count(*) from storage.buckets where id = 'sign-clips';
