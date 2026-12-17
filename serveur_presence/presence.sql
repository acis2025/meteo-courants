-- Serveur de présence des PC clients (Météo Marine Tunisie, A.C.I.S Marine)
-- À coller UNE FOIS dans Supabase : projet « acis-presence » → SQL Editor → Run.
-- Remplacer ADMIN_EMAIL ci-dessous par l'e-mail du compte administrateur (Authentication → Users → Add user).
-- Ensuite : Authentication → Providers/Settings → désactiver « Allow new users to sign up ».

create table if not exists public.meteo_presence (
  pc         text primary key,            -- empreinte du PC (jamais l'identifiant brut seul)
  machine    text,                        -- identifiant affiché dans Paramètres du programme
  nom        text,
  numero     integer,
  empreinte  text,                        -- empreinte du code d'activation (jamais le code)
  version    text,
  ville      text,
  pays       text,
  lat        double precision,
  lon        double precision,
  premier    timestamptz not null default now(),
  vu         timestamptz not null default now()
);

alter table public.meteo_presence enable row level security;
revoke all on public.meteo_presence from anon, authenticated;
grant select on public.meteo_presence to authenticated;

drop policy if exists "admin lit" on public.meteo_presence;
create policy "admin lit" on public.meteo_presence for select to authenticated
  using ((auth.jwt() ->> 'email') = 'ADMIN_EMAIL');

-- Seule porte d'écriture pour les PC : une ligne par PC, champs bornés.
create or replace function public.meteo_signal(
  p_pc text, p_machine text, p_nom text, p_numero integer, p_empreinte text, p_version text,
  p_ville text, p_pays text, p_lat double precision, p_lon double precision)
returns void language plpgsql security definer set search_path = public as $$
begin
  if p_pc is null or p_pc !~ '^[0-9a-f]{24}$' then
    raise exception 'pc invalide';
  end if;
  insert into public.meteo_presence (pc, machine, nom, numero, empreinte, version, ville, pays, lat, lon, vu)
  values (p_pc, left(p_machine, 24), left(p_nom, 80), p_numero, left(p_empreinte, 24), left(p_version, 20),
          left(p_ville, 60), left(p_pays, 40),
          case when p_lat between -90 and 90 then p_lat end, case when p_lon between -180 and 180 then p_lon end,
          now())
  on conflict (pc) do update set machine = excluded.machine, nom = excluded.nom, numero = excluded.numero,
    empreinte = excluded.empreinte, version = excluded.version,
    ville = coalesce(excluded.ville, meteo_presence.ville), pays = coalesce(excluded.pays, meteo_presence.pays),
    lat = coalesce(excluded.lat, meteo_presence.lat), lon = coalesce(excluded.lon, meteo_presence.lon),
    vu = now();
end $$;

revoke all on function public.meteo_signal from public;
grant execute on function public.meteo_signal to anon;
