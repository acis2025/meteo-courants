-- Commandes à distance (A.C.I.S) : « maj » = télécharger la mise à jour et redémarrer le programme.
-- À coller UNE FOIS dans Supabase acis-gestion → SQL Editor → Run (après presence.sql).
alter table public.meteo_presence add column if not exists commande text;

drop function if exists public.meteo_signal(text, text, text, integer, text, text, text, text, double precision, double precision);
create function public.meteo_signal(
  p_pc text, p_machine text, p_nom text, p_numero integer, p_empreinte text, p_version text,
  p_ville text, p_pays text, p_lat double precision, p_lon double precision)
returns text language plpgsql security definer set search_path = public as $$
declare c text;
begin
  if p_pc is null or p_pc !~ '^[0-9a-f]{24}$' then
    raise exception 'pc invalide';
  end if;
  select commande into c from public.meteo_presence where pc = p_pc for update;
  insert into public.meteo_presence (pc, machine, nom, numero, empreinte, version, ville, pays, lat, lon, vu)
  values (p_pc, left(p_machine, 24), left(p_nom, 80), p_numero, left(p_empreinte, 24), left(p_version, 20),
          left(p_ville, 60), left(p_pays, 40),
          case when p_lat between -90 and 90 then p_lat end, case when p_lon between -180 and 180 then p_lon end,
          now())
  on conflict (pc) do update set machine = excluded.machine, nom = excluded.nom, numero = excluded.numero,
    empreinte = excluded.empreinte, version = excluded.version,
    ville = coalesce(excluded.ville, meteo_presence.ville), pays = coalesce(excluded.pays, meteo_presence.pays),
    lat = coalesce(excluded.lat, meteo_presence.lat), lon = coalesce(excluded.lon, meteo_presence.lon),
    vu = now(), commande = null;
  return c;
end $$;
revoke all on function public.meteo_signal from public;
grant execute on function public.meteo_signal to anon;

-- Envoi d'une commande par l'administrateur (p_pc null = tous les PC connectés depuis moins de 3 min).
create or replace function public.meteo_commande(p_pc text, p_cmd text)
returns integer language plpgsql security definer set search_path = public as $$
declare n integer;
begin
  if coalesce(auth.jwt() ->> 'email', '') <> 'acis_sfax@yahoo.fr' then
    raise exception 'reserve a l''administrateur';
  end if;
  if p_cmd not in ('maj') then
    raise exception 'commande inconnue';
  end if;
  update public.meteo_presence set commande = p_cmd
   where (p_pc is not null and pc = p_pc) or (p_pc is null and vu > now() - interval '3 minutes');
  get diagnostics n = row_count;
  return n;
end $$;
revoke all on function public.meteo_commande from public;
grant execute on function public.meteo_commande to authenticated;
