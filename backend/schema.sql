-- Apply once to a new Supabase project. Public catalog entries are managed server-side.
create table public.papers (
  id text primary key check (id ~ '^[0-9]{4}\.[0-9]{4,5}$'),
  created_at timestamptz not null default now()
);
create table public.votes (
  paper_id text not null references public.papers(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  created_at timestamptz not null default now(),
  primary key (paper_id, user_id)
);
create table public.submissions (
  id bigint generated always as identity primary key,
  paper_id text not null check (paper_id ~ '^[0-9]{4}\.[0-9]{4,5}$'),
  user_id uuid not null references auth.users(id) on delete cascade,
  reason text not null check (char_length(reason) between 1 and 2000),
  status text not null default 'pending' check (status in ('pending','approved','rejected')),
  created_at timestamptz not null default now(),
  unique (paper_id, user_id)
);
alter table public.papers enable row level security;
alter table public.votes enable row level security;
alter table public.submissions enable row level security;
create policy catalog_read on public.papers for select using (true);
create policy own_votes on public.votes for select to authenticated using ((select auth.uid()) = user_id);
create policy cast_vote on public.votes for insert to authenticated with check ((select auth.uid()) = user_id);
create policy undo_vote on public.votes for delete to authenticated using ((select auth.uid()) = user_id);
create policy own_submissions on public.submissions for select to authenticated using ((select auth.uid()) = user_id);
create policy submit_paper on public.submissions for insert to authenticated with check ((select auth.uid()) = user_id and status = 'pending');
revoke all on public.papers, public.votes, public.submissions from anon, authenticated;
grant select on public.papers to anon, authenticated;
grant select, insert, delete on public.votes to authenticated;
grant select, insert on public.submissions to authenticated;
grant usage, select on sequence public.submissions_id_seq to authenticated;
-- Aggregate counts expose no individual voter identifiers.
create function public.paper_vote_counts()
returns table(paper_id text, votes bigint)
language sql stable security definer set search_path = ''
as $$ select paper_id, count(*) from public.votes group by paper_id $$;
revoke all on function public.paper_vote_counts() from public;
grant execute on function public.paper_vote_counts() to anon, authenticated;
