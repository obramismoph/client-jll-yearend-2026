-- ONE JLL Year-End Party 2026: which client account a Workplace Management guest
-- is under (Tessa, 2026-12-07). Run once in the Supabase SQL Editor. Safe to re-run.
alter table public.rsvps add column if not exists account text;
alter table public.rsvps drop constraint if exists rsvps_account_len;
alter table public.rsvps add constraint rsvps_account_len check (account is null or length(account) <= 60);
