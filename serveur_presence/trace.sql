-- Trajectoire des PC (A.C.I.S) : un point à chaque changement de position (ou toutes les 10 min), gardé 60 jours.
-- À coller UNE FOIS dans Supabase acis-gestion → SQL Editor → Run (après presence.sql et commandes.sql).
create table if not exists public.meteo_trace (
  id   bigserial primary key,
  pc   text not null,
  t    timestamptz not null default now(),
  lat  double precision not null,
  lon  double precision not null,
  ville text
);
create index if not exists meteo_trace_pc_t on public.meteo_trace (pc, t);
alter table public.meteo_trace enable row level security;
revoke all on public.meteo_trace from anon, authenticated;
grant select on public.meteo_trace to authenticated;
drop policy if exists "admin lit trace" on public.meteo_trace;
create policy "admin lit trace" on public.meteo_trace for select to authenticated
  using ((auth.jwt() ->> 'email') = 'acis_sfax@yahoo.fr');

create or replace function public.meteo_trace_ajout() returns trigger
language plpgsql security definer set search_path = public as $$
declare d record;
begin
  if new.lat is null or new.lon is null then
    return new;
  end if;
  select lat, lon, t into d from public.meteo_trace where pc = new.pc order by t desc limit 1;
  if d is null or abs(d.lat - new.lat) + abs(d.lon - new.lon) > 0.005 or d.t < now() - interval '10 minutes' then
    insert into public.meteo_trace (pc, lat, lon, ville) values (new.pc, new.lat, new.lon, new.ville);
  end if;
  if random() < 0.002 then
    delete from public.meteo_trace where t < now() - interval '60 days';
  end if;
  return new;
end $$;
drop trigger if exists meteo_trace_ajout on public.meteo_presence;
create trigger meteo_trace_ajout after insert or update of vu on public.meteo_presence
  for each row execute function public.meteo_trace_ajout();
