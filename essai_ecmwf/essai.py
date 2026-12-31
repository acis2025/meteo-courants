"""
ESSAI ECMWF 0,1° (branche essai-ecmwf seulement) — A.C.I.S Marine / Météo Marine Tunisie.
Rien ici ne va chez les clients. Trois parties :
 A. vent ECMWF 0,1° contre GFS (et contre le fichier réellement envoyé aux clients) face aux METAR
 B. même chose avec Open-Meteo « previous runs » (prévision de la veille), pour avoir ICON-EU sur les îles
 C. fichier d'essai : ICON-EU jusqu'à +120 h, ECMWF ensuite, GFS à la fin
Données ECMWF : CC BY 4.0, source à citer.
"""
import concurrent.futures as cf, csv, datetime as dt, email.utils, io, json, math, os, random, sys, time
import urllib.error, urllib.parse, urllib.request
import numpy as np

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))
STATIONS = {"DTKA": ("Tabarka", 36.950, 8.750), "DTTA": ("Tunis-Carthage", 36.844, 10.228),
            "DTNH": ("Enfidha", 36.069, 10.432), "DTMB": ("Monastir", 35.758, 10.755),
            "DTTX": ("Sfax", 34.718, 10.691), "DTTG": ("Gabes", 33.877, 10.103),
            "DTTJ": ("Djerba", 33.875, 10.776), "LICD": ("Lampedusa", 35.498, 12.618),
            "LICG": ("Pantelleria", 36.817, 11.969)}
ILES = ("LICD", "LICG")
KT = 1.943844
BASES = ["https://storage.googleapis.com/ecmwf-open-data", "https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com"]
GFS = "https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.{j}/{hh}/atmos/gfs.t{hh}z.pgrb2.0p25.f{h:03d}"


def lire(url, plage=None, essais=4):
    der = None
    for k in range(essais):
        try:
            r = urllib.request.Request(url, headers={"User-Agent": "essai-meteo-acis"})
            if plage:
                r.add_header("Range", f"bytes={plage[0]}-{plage[1]}")
            with urllib.request.urlopen(r, timeout=120) as f:
                return f.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                raise
            der = e
        except Exception as e:
            der = e
        time.sleep(2 * (k + 1))
    raise RuntimeError(f"{url}: {der}")


def url_ec(base, run, h):
    return f"{base}/{run:%Y%m%d}/{run:%H}z/ifs/0p1/oper/{run:%Y%m%d%H}0000-{h}h-oper-fc-sfc"


def champs_ec(run, h, noms=("10u", "10v")):
    for i, b in enumerate(BASES):
        try:
            u = url_ec(b, run, h)
            idx = [json.loads(l) for l in lire(u + ".index").decode().splitlines() if l.strip()]
            pos = {x["param"]: x for x in idx}
            return {n: lire(u + ".grib2", (pos[n]["_offset"], pos[n]["_offset"] + pos[n]["_length"] - 1))
                    for n in noms if n in pos}, sorted(pos)
        except Exception:
            if i == len(BASES) - 1:
                raise


def champs_gfs(run, h):
    u = GFS.format(j=f"{run:%Y%m%d}", hh=f"{run:%H}", h=h)
    L = lire(u + ".idx").decode().splitlines()
    out = {}
    for k, l in enumerate(L):
        p = l.split(":")
        if p[3] in ("UGRD", "VGRD") and p[4] == "10 m above ground":
            fin = int(L[k + 1].split(":")[1]) - 1 if k + 1 < len(L) else ""
            out["10u" if p[3] == "UGRD" else "10v"] = lire(u, (int(p[1]), fin))
    return out


def bilin(octets, lats, lons):
    """Valeurs interpolées (bilinéaire) aux points donnés ; grille régulière lat/lon mondiale."""
    import eccodes as ec
    g = ec.codes_new_from_message(octets)
    try:
        ni, nj = ec.codes_get(g, "Ni"), ec.codes_get(g, "Nj")
        la1 = ec.codes_get(g, "latitudeOfFirstGridPointInDegrees")
        lo1 = ec.codes_get(g, "longitudeOfFirstGridPointInDegrees")
        d = ec.codes_get(g, "iDirectionIncrementInDegrees")
        s = 1 if ec.codes_get(g, "jScansPositively") else -1
        v = ec.codes_get_values(g).reshape(nj, ni)
    finally:
        ec.codes_release(g)
    x = ((np.asarray(lons, float) - lo1) % 360) / d
    y = (np.asarray(lats, float) - la1) * s / d
    i, j = np.floor(x + 1e-9).astype(int), np.floor(y + 1e-9).astype(int)
    a, b = x - i, y - j
    i1, j1 = (i + 1) % ni, np.minimum(j + 1, nj - 1)
    i = i % ni
    return v[j, i]*(1-a)*(1-b) + v[j, i1]*a*(1-b) + v[j1, i]*(1-a)*b + v[j1, i1]*a*b


def tache(t):
    modele, run, h = t
    la = [s[1] for s in STATIONS.values()]; lo = [s[2] for s in STATIONS.values()]
    try:
        c = champs_ec(run, h)[0] if modele == "ecmwf" else champs_gfs(run, h)
        u, v = bilin(c["10u"], la, lo), bilin(c["10v"], la, lo)
        return t, [(float(math.hypot(a, b) * KT), float(math.degrees(math.atan2(-a, -b)) % 360)) for a, b in zip(u, v)]
    except Exception as e:
        return t, f"{type(e).__name__}: {e}"


def observations(d, f):
    q = "&".join("station=" + s for s in STATIONS)
    f = f + dt.timedelta(days=1)
    t = lire(f"https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?{q}&data=drct&data=sknt&year1={d.year}"
             f"&month1={d.month}&day1={d.day}&year2={f.year}&month2={f.month}&day2={f.day}"
             "&tz=Etc/UTC&format=onlycomma&missing=M&report_type=3&report_type=4").decode()
    obs = {}
    for l in csv.DictReader(io.StringIO(t)):
        if l["sknt"] in ("M", "") or l["station"] not in STATIONS:
            continue
        x = dt.datetime.strptime(l["valid"], "%Y-%m-%d %H:%M")
        r = (x + dt.timedelta(minutes=30)).replace(minute=0)
        ecart = abs((x - r).total_seconds()) / 60
        if ecart > 10:
            continue
        c = (l["station"], r)
        if c not in obs or ecart < obs[c][2]:
            obs[c] = (float(l["sknt"]), None if l["drct"] in ("M", "") else float(l["drct"]), ecart)
    return obs


def stats(L):
    """L = [(obs_kt, obs_dir, prev_kt, prev_dir)]"""
    if not L:
        return None
    e = [p - o for o, _, p, _ in L]
    di = [min(abs(q - d) % 360, 360 - abs(q - d) % 360) for o, d, _, q in L if o >= 7 and d is not None]
    f = [p - o for o, _, p, _ in L if o >= 15]
    m = lambda z: round(sum(z) / len(z), 2) if z else None
    return {"n": len(L), "ecart": m([abs(x) for x in e]), "biais": m(e),
            "pct5": round(100 * sum(abs(x) <= 5 for x in e) / len(L)), "dir": m(di),
            "n_fort": len(f), "ecart_fort": m([abs(x) for x in f]), "biais_fort": m(f)}


def confiance(paires):
    """paires = {jour_du_run: [|e_ecmwf| - |e_autre|]} ; intervalle 95 % par tirage des runs entiers."""
    R = random.Random(1); k = list(paires)
    if len(k) < 5:
        return None
    t = []
    for _ in range(2000):
        z = [x for _ in k for x in paires[R.choice(k)]]
        t.append(sum(z) / len(z))
    t.sort()
    return [round(t[50], 2), round(t[1949], 2)]


def partie_a(R):
    auj = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None, hour=0, minute=0, second=0, microsecond=0)
    runs = [auj - dt.timedelta(days=k) for k in range(1, 36)]
    H = range(6, 241, 6)
    T = [(m, r, h) for r in runs for h in H for m in ("ecmwf", "gfs") if r + dt.timedelta(hours=h) <= dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)]
    prev, err = {}, {}
    with cf.ProcessPoolExecutor(8) as ex:
        for t, v in ex.map(tache, T, chunksize=4):
            if isinstance(v, str):
                err.setdefault(t[0] + " " + v[:160], []).append(f"{t[1]:%m%d}+{t[2]}")
            else:
                prev[t] = v
    R["A_demandes"], R["A_lues"] = len(T), len(prev)
    R["A_erreurs"] = {k: [len(v), v[:4]] for k, v in list(err.items())[:15]}
    obs = observations(min(runs), auj)
    json.dump({"stations": list(STATIONS),
               "prev": [[m, f"{r:%Y%m%d%H}", h, [[round(x, 2), round(y)] for x, y in v]] for (m, r, h), v in prev.items()],
               "obs": [[s, f"{t:%Y%m%d%H}", o[0], o[1]] for (s, t), o in obs.items()]},
              open(os.path.join(ICI, "brut.json"), "w"), separators=(",", ":"))
    R["obs"] = {s: sum(1 for c in obs if c[0] == s) for s in STATIONS}
    arch = json.load(open("previsions_archive.json"))["runs"] if os.path.exists("previsions_archive.json") else {}
    R["runs_clients"] = sorted(arch)
    S = list(STATIONS)
    for nom, stn in (("cotes", [s for s in S if s not in ILES]), ("iles", list(ILES))):
        res = {}
        for j in range(10):
            le, lg, d = [], [], {}
            for (m, r, h), v in prev.items():
                if m != "ecmwf" or h // 24 != j or ("gfs", r, h) not in prev:
                    continue
                for s in stn:
                    o = obs.get((s, r + dt.timedelta(hours=h)))
                    if o:
                        a, b = v[S.index(s)], prev[("gfs", r, h)][S.index(s)]
                        le.append((o[0], o[1], *a)); lg.append((o[0], o[1], *b))
                        d.setdefault(r, []).append(abs(a[0] - o[0]) - abs(b[0] - o[0]))
            res[f"J+{j}"] = {"ecmwf": stats(le), "gfs": stats(lg), "ic95_ecmwf_moins_gfs": confiance(d)}
        R["A_" + nom] = res
    res = {}
    for j in range(7):                      # fichier client (ICON-EU depuis le run 2026121112), mêmes heures
        le, lc, d = [], [], {}
        for (m, r, h), v in prev.items():
            cle = f"{r:%Y%m%d%H}"
            if m != "ecmwf" or h // 24 != j or cle < "2026121112" or cle not in arch:
                continue
            x = r + dt.timedelta(hours=h)
            for s in S:
                c, o = arch[cle].get(s, {}).get(f"{x:%Y-%m-%dT%H}"), obs.get((s, x))
                if c and o:
                    a = v[S.index(s)]
                    le.append((o[0], o[1], *a)); lc.append((o[0], o[1], *c))
                    d.setdefault(r, []).append(abs(a[0] - o[0]) - abs(c[0] - o[0]))
        res[f"J+{j}"] = {"ecmwf": stats(le), "client": stats(lc), "ic95_ecmwf_moins_client": confiance(d)}
    R["A_contre_fichier_client"] = res
    return obs


def partie_b(R, obs):
    fin = dt.date.today() - dt.timedelta(days=1); deb = fin - dt.timedelta(days=33)
    M = {"icon_eu": "icon_eu", "ecmwf_9km": "ecmwf_ifs", "ecmwf_025": "ecmwf_ifs025", "gfs": "gfs_global", "arpege": "meteofrance_arpege_europe"}
    val = {}
    for nom, m in M.items():
        try:
            q = urllib.parse.urlencode({"latitude": ",".join(str(s[1]) for s in STATIONS.values()),
                "longitude": ",".join(str(s[2]) for s in STATIONS.values()),
                "hourly": "wind_speed_10m_previous_day1,wind_direction_10m_previous_day1", "models": m,
                "wind_speed_unit": "kn", "start_date": deb, "end_date": fin, "timezone": "UTC", "cell_selection": "nearest"})
            for s, x in zip(STATIONS, json.loads(lire("https://previous-runs-api.open-meteo.com/v1/forecast?" + q))):
                h = x["hourly"]
                for t, a, b in zip(h["time"], h["wind_speed_10m_previous_day1"], h["wind_direction_10m_previous_day1"]):
                    if a is not None and b is not None:
                        val[(nom, s, dt.datetime.strptime(t, "%Y-%m-%dT%H:%M"))] = (a, b)
        except Exception as e:
            R.setdefault("B_erreurs", {})[nom] = str(e)[:200]
    noms = [n for n in M if any(k[0] == n for k in val)]
    for nom, stn in (("cotes", [s for s in STATIONS if s not in ILES]), ("iles", ILES)):
        L = {n: [] for n in noms}
        for (s, t), o in obs.items():
            if s in stn and all((n, s, t) in val for n in noms):
                for n in noms:
                    L[n].append((o[0], o[1], *val[(n, s, t)]))
        R["B_veille_" + nom] = {n: stats(L[n]) for n in noms}


def disponibilite(R):
    out = {}
    auj = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None, hour=0, minute=0, second=0, microsecond=0)
    for k in range(0, 8):
        r = auj + dt.timedelta(hours=12) - dt.timedelta(hours=12 * k)
        for h in (144, 360):
            try:
                q = urllib.request.Request(url_ec(BASES[0], r, h) + ".index", method="HEAD")
                with urllib.request.urlopen(q, timeout=60) as f:
                    m = email.utils.parsedate_to_datetime(f.headers["Last-Modified"]).replace(tzinfo=None)
                out[f"{r:%Y%m%d%H}+{h}"] = round((m - r).total_seconds() / 3600, 1)
            except Exception as e:
                out[f"{r:%Y%m%d%H}+{h}"] = str(e)[:60]
    R["heures_apres_le_run"] = out


def partie_c(R):
    import grib2, preparer_icon as pi
    from grib2_ecrire import message
    brut = open("Tunisie_1h.grb2", "rb").read()
    rc = dt.datetime.strptime(open("run.txt").read().strip()[:10], "%Y%m%d%H")
    g = pi.grille_du_vent(brut)
    la = np.repeat([g["lat1"] + j * g["dlat"] for j in range(g["nj"])], g["ni"])
    lo = np.tile([g["lon1"] + i * g["dlon"] for i in range(g["ni"])], g["nj"])
    re_ = rc.replace(hour=12 if rc.hour >= 12 else 0)
    for _ in range(4):
        try:
            champs_ec(re_, 360); break
        except Exception:
            re_ -= dt.timedelta(hours=12)
    else:
        raise RuntimeError("aucun run ECMWF complet")
    dec = int((rc - re_).total_seconds() // 3600)
    pas = [h for h in list(range(0, 145, 3)) + list(range(150, 361, 6)) if h >= 120 + dec - 6]
    ch, poids = {}, 0
    NR = ("10fg", "10fg3", "max_10fg3", "i10fg")
    for h in pas:
        c, tous = champs_ec(re_, h, ("10u", "10v", "10fg", "10fg3", "max_10fg3", "i10fg"))
        poids += sum(map(len, c.values()))
        ch[h] = {n: bilin(o, la, lo) for n, o in c.items()}
        nr = next((n for n in NR if n in ch[h]), None)          # le nom de la rafale change selon l'échéance
        R.setdefault("C_rafale_par_pas", {})[h] = nr
        if nr:
            ch[h]["raf"] = ch[h][nr]
            R.setdefault("C_rapport_rafale_vent", {})[h] = round(float(np.mean(ch[h]["raf"]) / np.mean(np.hypot(ch[h]["10u"], ch[h]["10v"]))), 2)
        R.setdefault("C_noms_rafale_index", {})[h] = [x for x in tous if "fg" in x]
    R["C_parametres_ecmwf"] = tous
    def a(h, n):
        if h in ch: return ch[h][n]
        i, s = max(x for x in pas if x < h), min(x for x in pas if x > h)
        p = (h - i) / (s - i)
        return ch[i][n] * (1 - p) + ch[s][n] * p
    champs = grib2.lire_octets(brut)
    gf = {(c.code, c.echeance_h): c for c in champs if c.code in ("UGRD", "VGRD", "GUST")}
    ref = rc.replace(tzinfo=dt.timezone.utc)
    nouv, ecarts = {}, {}
    for (code, h) in sorted(gf, key=lambda x: x[1]):
        if code != "UGRD" or h <= 120 or h + dec > 360: continue
        u, v = a(h + dec, "10u"), a(h + dec, "10v"); f = np.hypot(u, v)
        base = [x or 0.0 for x in gf[("GUST", h)].valeurs] if ("GUST", h) in gf else f
        s = min(x for x in pas if x >= h + dec)
        base = ch[s].get("raf", base)
        if os.environ.get("REGLE"):       # vent >= 15 nd chez l'un des deux : force la plus grande, direction ECMWF
            fg = np.hypot(np.array(gf[("UGRD", h)].valeurs, float), np.array(gf[("VGRD", h)].valeurs, float))
            k = np.where((np.maximum(f, fg) * KT >= 15) & (fg > f), fg / np.maximum(f, 0.1), 1.0)
            # vent ECMWF presque nul : sa direction ne veut rien dire, on prend le vecteur GFS
            nul = (f * KT < 3) & (k > 1)
            u = np.where(nul, np.array(gf[("UGRD", h)].valeurs, float), u * k)
            v = np.where(nul, np.array(gf[("VGRD", h)].valeurs, float), v * k)
            R.setdefault("C_part_renforcee", {})[int(h)] = round(float(np.mean(k > 1)), 2)
            f = np.hypot(u, v)
            if ("GUST", h) in gf:
                base = np.maximum(base, np.array([x or 0.0 for x in gf[("GUST", h)].valeurs]))
        ru = np.maximum(base, f)
        for num, val, niv, ht in ((2, u, 103, 10), (3, v, 103, 10), (22, ru, 1, 0)):
            if num == 22 and ("GUST", h) not in gf: continue
            nouv[(float(h), num)] = message(0, 2, num, ref, int(h * 60), g["lat1"], g["lon1"], g["dlat"], g["dlon"], g["ni"], g["nj"],
                                            [float(x) for x in val], decimales=2, centre=98, niveau=niv, hauteur=ht)
        gu, gv = np.array(gf[("UGRD", h)].valeurs, float), np.array(gf[("VGRD", h)].valeurs, float)
        ecarts[int(h)] = round(float(np.mean(np.abs(f - np.hypot(gu, gv))) * KT), 1)
    fic = pi.remplacer_vent(brut, nouv)
    open(os.path.join(ICI, "ESSAI_Tunisie_ICON_ECMWF_GFS.grb2"), "wb").write(fic)
    ctrl = grib2.lire_octets(fic)
    m = lambda cc, h: np.hypot(*[np.array(next(c for c in cc if c.code == k and c.echeance_h == h).valeurs, float) for k in ("UGRD", "VGRD")]) * KT
    hs = sorted(h for k, h in gf if k == "UGRD")
    h1 = min(h for h in hs if h > 120)
    icu, icv = (np.array(gf[(k, 120)].valeurs, float) for k in ("UGRD", "VGRD"))
    ec0 = np.hypot(a(120 + dec, "10u"), a(120 + dec, "10v")) * KT if 120 + dec in ch or 120 + dec > pas[0] else None
    R["C"] = {"run_clients": f"{rc:%Y%m%d%H}", "run_ecmwf": f"{re_:%Y%m%d%H}", "decalage_h": dec, "champs_remplaces": len(nouv),
              "taille_avant": len(brut), "taille_apres": len(fic), "messages_avant": len(champs), "messages_apres": len(ctrl),
              "telecharge_ecmwf_Mo": round(poids / 1e6), "derniere_heure_ecmwf": max(h for h, _ in nouv),
              "ecart_ICON_ECMWF_a_120h_kt": None if ec0 is None else round(float(np.mean(np.abs(ec0 - np.hypot(icu, icv) * KT))), 1),
              "ecart_moyen_ECMWF_GFS_kt": {h: ecarts[h] for h in ecarts if h % 24 == 0},
              "relecture_exacte": bool(np.max(np.abs(m(ctrl, h1) - np.hypot(a(h1 + dec, "10u"), a(h1 + dec, "10v")) * KT)) < 0.05),
              "vent_max_kt": round(float(max(np.max(m(ctrl, h)) for h in hs)), 1), "grille": g}


if __name__ == "__main__":
    R = {"fait": f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M} UTC"}
    t0 = time.time(); obs = None
    for nom, f in (("disponibilite", lambda: disponibilite(R)), ("C", lambda: partie_c(R)), ("A", lambda: partie_a(R))):
        if nom not in os.environ.get("PARTIES", "disponibilite C A").split():
            continue
        try:
            x = f()
            if nom == "A": obs = x
        except Exception as e:
            import traceback; R["ERREUR_" + nom] = traceback.format_exc()[-1500:]
        print(nom, round(time.time() - t0), "s", flush=True)
    if obs:
        try: partie_b(R, obs)
        except Exception as e: R["ERREUR_B"] = repr(e)
    R["duree_s"] = round(time.time() - t0)
    json.dump(R, open(os.path.join(ICI, os.environ.get("SORTIE", "resultats.json")), "w"), ensure_ascii=False, indent=1)
