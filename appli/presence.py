"""Présence des PC clients (mode administrateur A.C.I.S).

Chaque programme PC envoie toutes les 30 secondes un petit signal « je suis allumé » au serveur A.C.I.S
(Supabase) : empreinte du code (jamais le code lui-même), nom du client, n° client, version du programme,
ville et position approximatives trouvées par l'adresse Internet. Rien d'affiché chez le client, rien de
bloquant : sans réseau ou sans serveur configuré, le module ne fait rien.

L'administrateur (A.C.I.S) se connecte avec son compte Supabase (mot de passe tapé à chaque fois, jamais
enregistré) et voit la carte : point vert = signal reçu il y a moins de 3 min, rouge = hors ligne.

Aucun secret ici : l'URL et la clé « anon » de Supabase sont publiques par conception ; le serveur
n'accepte que la fonction meteo_signal (une ligne par PC) et seul le compte admin peut lire la table
(voir presence.sql).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

# --- serveur A.C.I.S : projet Supabase « acis-gestion », table séparée meteo_presence (clé anon = publique)
SUPABASE_URL = "https://nodzihksfmreomceqdnr.supabase.co"
SUPABASE_ANON = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6Im5vZHppaGtzZm1yZW9tY2VxZG5yIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTY0MjY2NTIsImV4cCI6MjExMjAwMjY1Mn0.PVc1sUOvQLPX9u_q6sOGryfLe_m5QHonZsuqpD_2aXM"

INTERVALLE = 30           # s entre deux signaux (temps réel quand le PC est connecté)
EN_LIGNE_MIN = 3          # min : au-delà, le PC est affiché hors ligne
GEO_VALIDITE = 120        # s : position par adresse Internet recalculée toutes les 2 min (bateau en mer)
USER_AGENT = "MeteoMarineTN-presence/1"

_fil = None
_dernier = {"ok": None, "erreur": "", "heure": None}


def actif() -> bool:
    return bool(SUPABASE_URL and SUPABASE_ANON)


# --------------------------------------------------------------------------- réseau
def _ctx(verifier: bool = True):
    ctx = ssl.create_default_context()
    if verifier:
        try:                      # vieux Windows 7 : autorités racines de certifi si présentes
            import certifi
            ctx.load_verify_locations(certifi.where())
        except Exception:         # noqa: BLE001
            pass
    else:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _requete(url: str, donnees=None, entetes: dict = None, timeout: float = 15,
             secours_tls: bool = False, methode: str = None):
    h = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    h.update(entetes or {})
    corps = None
    if donnees is not None:
        corps = json.dumps(donnees).encode("utf-8")
        h["Content-Type"] = "application/json"
    essais = (True, False) if secours_tls and url.startswith("https") else (True,)
    derniere = None
    for verif in essais:
        try:
            req = urllib.request.Request(url, data=corps, headers=h, method=methode)
            with urllib.request.urlopen(req, timeout=timeout, context=_ctx(verif)) as r:
                brut = r.read()
                return json.loads(brut.decode("utf-8")) if brut.strip() else None
        except ssl.SSLError as e:
            derniere = e
            continue
        except urllib.error.URLError as e:          # noqa: PERF203
            if isinstance(getattr(e, "reason", None), ssl.SSLError):
                derniere = e
                continue
            raise
    raise derniere


# --------------------------------------------------------------------------- position par Internet
def _dossier() -> str:
    try:
        import licence
        return licence.dossier_app()
    except Exception:             # noqa: BLE001
        d = os.path.join(os.path.expanduser("~"), ".MeteoMarineTN")
        os.makedirs(d, exist_ok=True)
        return d


def geolocalisation() -> dict:
    """{"ville", "pays", "lat", "lon"} d'après l'adresse Internet (à l'échelle de la ville), en cache 2 min."""
    chemin = os.path.join(_dossier(), "position_internet.json")
    try:
        c = json.load(open(chemin, encoding="utf-8"))
        if time.time() - c.get("t", 0) < GEO_VALIDITE and c.get("lat") is not None:
            return c
    except Exception:             # noqa: BLE001
        pass
    pos = None
    try:                          # 1) ip-api.com (45 demandes/min par adresse : assez pour un PC toutes les 2 min)
        r = _requete("http://ip-api.com/json/?fields=status,city,regionName,country,lat,lon", timeout=10)
        if r and r.get("status") == "success":
            pos = {"ville": r.get("city") or r.get("regionName") or "", "pays": r.get("country") or "",
                   "lat": r.get("lat"), "lon": r.get("lon")}
    except Exception:             # noqa: BLE001
        pass
    if pos is None:
        try:                      # 2) ipwho.is (secours, https)
            r = _requete("https://ipwho.is/?fields=success,city,region,country,latitude,longitude",
                         secours_tls=True, timeout=10)
            if r and r.get("success"):
                pos = {"ville": r.get("city") or r.get("region") or "", "pays": r.get("country") or "",
                       "lat": r.get("latitude"), "lon": r.get("longitude")}
        except Exception:         # noqa: BLE001
            pass
    if pos is None:
        return {"ville": "", "pays": "", "lat": None, "lon": None}
    pos["t"] = time.time()
    try:
        json.dump(pos, open(chemin, "w", encoding="utf-8"))
    except Exception:             # noqa: BLE001
        pass
    return pos


# --------------------------------------------------------------------------- signal du PC client
def _identite() -> dict:
    import licence
    machine = licence.identifiant_machine()
    ident = {"pc": hashlib.sha256(("ACIS-presence|" + machine).encode()).hexdigest()[:24],
             "machine": machine, "nom": "", "numero": None, "empreinte": ""}
    try:
        cle = licence.cle_enregistree()
        if cle:
            info = licence.decoder(cle)
            ident["nom"] = (info.get("nom") or "")[:80]
            ident["numero"] = info.get("numero")
            ident["empreinte"] = licence.empreinte(info.get("code") or "")
    except Exception:             # noqa: BLE001
        pass
    return ident


def envoyer_signal(version: str = "") -> bool:
    if not actif():
        return False
    ident = _identite()
    pos = geolocalisation()
    donnees = {"p_pc": ident["pc"], "p_machine": ident["machine"], "p_nom": ident["nom"],
               "p_numero": ident["numero"], "p_empreinte": ident["empreinte"], "p_version": str(version)[:20],
               "p_ville": (pos.get("ville") or "")[:60], "p_pays": (pos.get("pays") or "")[:40],
               "p_lat": pos.get("lat"), "p_lon": pos.get("lon")}
    try:
        _requete(SUPABASE_URL.rstrip("/") + "/rest/v1/rpc/meteo_signal", donnees,
                 {"apikey": SUPABASE_ANON, "Authorization": "Bearer " + SUPABASE_ANON},
                 secours_tls=True)
        _dernier.update(ok=True, erreur="", heure=dt.datetime.now())
        return True
    except Exception as e:        # noqa: BLE001
        _dernier.update(ok=False, erreur=str(e)[:200], heure=dt.datetime.now())
        return False


def demarrer(version: str = "", log=None) -> None:
    """Signal toutes les 30 s, en arrière-plan (silencieux). Appelé une fois au lancement."""
    global _fil
    if _fil is not None or not actif():
        return

    def boucle():
        premier = True
        while True:
            ok = envoyer_signal(version)
            if premier and log is not None:
                try:
                    log("Présence A.C.I.S : " + ("signal envoyé" if ok else "serveur injoignable"))
                except Exception:  # noqa: BLE001
                    pass
            premier = False
            time.sleep(INTERVALLE)
    _fil = threading.Thread(target=boucle, daemon=True)
    _fil.start()


# --------------------------------------------------------------------------- côté administrateur
class ErreurAdmin(Exception):
    pass


def connexion_admin(email: str, mot_de_passe: str) -> str:
    """Jeton de session Supabase de l'administrateur (TLS vérifié obligatoire, rien n'est enregistré)."""
    if not actif():
        raise ErreurAdmin("Serveur de présence non configuré dans cette version.")
    try:
        r = _requete(SUPABASE_URL.rstrip("/") + "/auth/v1/token?grant_type=password",
                     {"email": email.strip(), "password": mot_de_passe}, {"apikey": SUPABASE_ANON})
    except urllib.error.HTTPError as e:
        raise ErreurAdmin("E-mail ou mot de passe incorrect." if e.code in (400, 401) else f"Erreur {e.code}")
    except Exception as e:        # noqa: BLE001
        raise ErreurAdmin(f"Serveur injoignable : {e}")
    if not r or not r.get("access_token"):
        raise ErreurAdmin("Connexion refusée.")
    return r["access_token"]


def liste_postes(jeton: str) -> list:
    """Tous les PC connus, triés par dernier signal (le plus récent d'abord)."""
    url = SUPABASE_URL.rstrip("/") + "/rest/v1/meteo_presence?select=*&order=vu.desc"
    try:
        r = _requete(url, entetes={"apikey": SUPABASE_ANON, "Authorization": "Bearer " + jeton})
    except urllib.error.HTTPError as e:
        raise ErreurAdmin("Session expirée : reconnectez-vous." if e.code == 401 else f"Erreur {e.code}")
    except Exception as e:        # noqa: BLE001
        raise ErreurAdmin(f"Serveur injoignable : {e}")
    return r or []


def date_utc(texte: str):
    if not texte:
        return None
    t = texte.replace("Z", "+00:00")
    if "." in t:                  # Python 3.8 : fractions de seconde à 6 chiffres maximum
        avant, apres = t.split(".", 1)
        frac = "".join(ch for ch in apres if ch.isdigit())
        reste = apres[len(frac):]
        t = f"{avant}.{(frac + '000000')[:6]}{reste}"
    try:
        d = dt.datetime.fromisoformat(t)
        return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)
    except ValueError:
        return None


def en_ligne(poste: dict, maintenant=None) -> bool:
    vu = date_utc(poste.get("vu"))
    maintenant = maintenant or dt.datetime.now(dt.timezone.utc)
    return vu is not None and (maintenant - vu).total_seconds() < EN_LIGNE_MIN * 60


def il_y_a(poste: dict, maintenant=None) -> str:
    vu = date_utc(poste.get("vu"))
    if vu is None:
        return "jamais"
    s = int(((maintenant or dt.datetime.now(dt.timezone.utc)) - vu).total_seconds())
    if s < 90:
        return "à l'instant"
    if s < 3600:
        return f"il y a {s // 60} min"
    if s < 86400:
        return f"il y a {s // 3600} h"
    return f"il y a {s // 86400} j ({vu.astimezone(dt.timezone(dt.timedelta(hours=1))):%d/%m %H:%M})"


# --------------------------------------------------------------------------- fenêtre administrateur
def fenetre_admin(parent=None, version: str = "", postes_essai: list = None):
    """Connexion puis carte des clients. postes_essai : données de démonstration (essais sans serveur)."""
    import tkinter as tk
    from tkinter import ttk, messagebox
    BLEU, VERT, ROUGE, FOND = "#1b265e", "#1fa34a", "#d3243a", "#eaf4fb"

    win = tk.Toplevel(parent) if parent is not None else tk.Tk()
    win.title("A.C.I.S — Administrateur : PC des clients")
    win.configure(bg="white")
    etat = {"jeton": None, "postes": postes_essai or [], "sel": None}

    # ---- connexion
    cadre_cnx = tk.Frame(win, bg="white", padx=24, pady=20)
    if postes_essai is None:
        cadre_cnx.pack(fill="both", expand=True)
        tk.Label(cadre_cnx, text="Mode administrateur A.C.I.S", bg="white", fg=BLEU,
                 font=("Segoe UI", 15, "bold")).pack(anchor="w")
        tk.Label(cadre_cnx, text="Compte du serveur de présence (le mot de passe n'est jamais enregistré).",
                 bg="white", fg="#5a6280", font=("Segoe UI", 9)).pack(anchor="w", pady=(2, 12))
        v_mail, v_mdp = tk.StringVar(), tk.StringVar()
        for lib, var, cache in (("E-mail", v_mail, ""), ("Mot de passe", v_mdp, "•")):
            tk.Label(cadre_cnx, text=lib, bg="white", font=("Segoe UI", 10, "bold")).pack(anchor="w")
            ttk.Entry(cadre_cnx, textvariable=var, show=cache, width=36).pack(anchor="w", pady=(0, 8))
        msg = tk.Label(cadre_cnx, text="", bg="white", fg=ROUGE, font=("Segoe UI", 9, "bold"))
        msg.pack(anchor="w")

        def valider(_e=None):
            msg.config(text="Connexion…", fg=BLEU)

            def travail():
                try:
                    j = connexion_admin(v_mail.get(), v_mdp.get())
                    p = liste_postes(j)
                    win.after(0, lambda: ouvrir_carte(j, p))
                except ErreurAdmin as e:
                    win.after(0, lambda: msg.config(text=str(e), fg=ROUGE))
            threading.Thread(target=travail, daemon=True).start()
        tk.Button(cadre_cnx, text="Se connecter", command=valider, bg=BLEU, fg="white", relief="flat",
                  font=("Segoe UI", 11, "bold"), padx=14, pady=4).pack(anchor="w", pady=(6, 0))
        win.bind("<Return>", valider)

    # ---- carte + liste
    cadre = tk.Frame(win, bg="white")
    cv = tk.Canvas(cadre, width=620, height=640, bg=FOND, highlightthickness=0)
    droite = tk.Frame(cadre, bg="white", padx=10, pady=8)
    ligne_res = tk.Frame(droite, bg="white")
    ligne_res.pack(fill="x")
    resume = tk.Label(ligne_res, text="", bg="white", fg=BLEU, font=("Segoe UI", 12, "bold"))
    resume.pack(side="left")
    res_vert = tk.Label(ligne_res, text="", bg="white", fg=VERT, font=("Segoe UI", 12, "bold"))
    res_vert.pack(side="left", padx=(10, 0))
    res_rouge = tk.Label(ligne_res, text="", bg="white", fg=ROUGE, font=("Segoe UI", 12, "bold"))
    res_rouge.pack(side="left", padx=(10, 0))
    colonnes = ("etat", "nom", "ville", "vu", "version")
    arbre = ttk.Treeview(droite, columns=colonnes, show="headings", height=18)
    for c, t, l in (("etat", "", 30), ("nom", "Client", 150), ("ville", "Ville", 100),
                    ("vu", "Dernier signal", 130), ("version", "Version", 95)):
        arbre.heading(c, text=t)
        arbre.column(c, width=l, anchor="w")
    arbre.tag_configure("vert", foreground=VERT)
    arbre.tag_configure("rouge", foreground=ROUGE)
    arbre.pack(fill="both", expand=True, pady=(6, 6))
    fiche = tk.Label(droite, text="Cliquez un point ou une ligne.", bg="white", justify="left", anchor="w",
                     font=("Segoe UI", 10), wraplength=480)
    fiche.pack(fill="x")
    bas = tk.Frame(droite, bg="white")
    bas.pack(fill="x", pady=(8, 0))
    maj_lbl = tk.Label(bas, text="", bg="white", fg="#5a6280", font=("Segoe UI", 9))
    maj_lbl.pack(side="right")

    # projection simple (Tunisie et alentours), côtes de la carte du programme
    LAT0, LAT1, LON0, LON1 = 30.0, 38.2, 6.8, 12.6
    W, H = 620, 640

    def xy(la, lo):
        return (lo - LON0) / (LON1 - LON0) * W, (LAT1 - la) / (LAT1 - LAT0) * H

    try:
        import visionneuse
        terres, frontieres = visionneuse.lire_cotes()
    except Exception:             # noqa: BLE001
        terres, frontieres = [], []

    def fond():
        cv.delete("all")
        for poly in terres:
            pts = [c for la, lo in poly for c in xy(la, lo)]
            if len(pts) >= 6:
                cv.create_polygon(pts, fill="#f4efe2", outline="#8a8f99", width=1)
        for ligne in frontieres:
            pts = [c for la, lo in ligne for c in xy(la, lo)]
            if len(pts) >= 4:
                cv.create_line(pts, fill="#9aa0ab", dash=(4, 3))

    def visionneuse_pos(la, lo):
        try:
            import visionneuse
            return visionneuse.position(la, lo)          # 34°44,5'N 10°45,9'E
        except Exception:         # noqa: BLE001
            return f"{la:.4f}, {lo:.4f}"

    def nom_de(p):
        n = p.get("nom") or "(sans nom)"
        return f"{n} · n°{p['numero']}" if p.get("numero") else n

    def montrer(p):
        etat["sel"] = p.get("pc")
        ok = en_ligne(p)
        pos = f"{p.get('ville') or '?'}, {p.get('pays') or ''}".strip(", ")
        fiche.config(text=(f"{'● CONNECTÉ' if ok else '● HORS LIGNE'} — {nom_de(p)}\n"
                           f"Dernier signal : {il_y_a(p)}\nVille (par Internet) : {pos}\n"
                           f"Position : {visionneuse_pos(p['lat'], p['lon']) if p.get('lat') is not None else '?'}\n"
                           f"Version : {p.get('version') or '?'}   ·   PC : {p.get('machine') or '?'}\n"
                           f"Empreinte du code : {p.get('empreinte') or '—'}"),
                     fg=VERT if ok else ROUGE)
        dessiner()

    def bulle(e, p):
        """Survol d'un point : nom, état, position et dernier signal."""
        cv.delete("bulle")
        ok = en_ligne(p)
        la, lo = p.get("lat"), p.get("lon")
        pos = f"{visionneuse_pos(la, lo)}" if la is not None and lo is not None else "position inconnue"
        texte = (f"{nom_de(p)}\n{'● Connecté' if ok else '● Hors ligne'} — {il_y_a(p)}\n"
                 f"{p.get('ville') or '?'}, {p.get('pays') or ''}\n{pos}")
        x, y = cv.canvasx(e.x) + 14, cv.canvasy(e.y) + 10
        t = cv.create_text(x + 8, y + 6, text=texte, anchor="nw", font=("Segoe UI", 9, "bold"),
                           fill=VERT if ok else ROUGE, tags="bulle")
        x0, y0, x1, y1 = cv.bbox(t)
        if x1 + 6 > W:                               # près du bord droit : bulle à gauche du curseur
            cv.move(t, -(x1 - x0) - 40, 0)
            x0, y0, x1, y1 = cv.bbox(t)
        if y1 + 6 > H:
            cv.move(t, 0, -(y1 - y0) - 30)
            x0, y0, x1, y1 = cv.bbox(t)
        r = cv.create_rectangle(x0 - 6, y0 - 4, x1 + 6, y1 + 4, fill="white", outline="#9aa0ab", tags="bulle")
        cv.tag_lower(r, t)

    def dessiner():
        fond()
        postes = etat["postes"]
        groupes = {}
        for p in postes:          # plusieurs PC dans la même ville : léger décalage pour tous les voir
            if p.get("lat") is None or p.get("lon") is None:
                continue
            cle = (round(p["lat"], 2), round(p["lon"], 2))
            groupes.setdefault(cle, []).append(p)
        for (la, lo), liste in groupes.items():
            x, y = xy(la, lo)
            for i, p in enumerate(sorted(liste, key=en_ligne)):
                dx = (i % 4) * 13 - (min(len(liste), 4) - 1) * 6.5
                dy = (i // 4) * 13
                coul = VERT if en_ligne(p) else ROUGE
                r = 9 if p.get("pc") == etat["sel"] else 7
                o = cv.create_oval(x + dx - r, y + dy - r, x + dx + r, y + dy + r, fill=coul,
                                   outline="#ffffff", width=2)
                cv.tag_bind(o, "<Button-1>", lambda _e, p=p: montrer(p))
                cv.tag_bind(o, "<Enter>", lambda e, p=p: bulle(e, p))
                cv.tag_bind(o, "<Leave>", lambda _e: cv.delete("bulle"))
            cv.create_text(x + 12, y - 12, text=liste[0].get("ville") or "", anchor="w",
                           fill=BLEU, font=("Segoe UI", 9, "bold"))
        n_ok = sum(1 for p in postes if en_ligne(p))
        resume.config(text=f"{len(postes)} PC  ·")
        res_vert.config(text=f"● {n_ok} connecté(s)")
        res_rouge.config(text=f"● {len(postes) - n_ok} hors ligne")
        arbre.delete(*arbre.get_children())
        for p in postes:
            ok = en_ligne(p)
            arbre.insert("", "end", iid=p.get("pc") or str(id(p)), tags=("vert" if ok else "rouge",),
                         values=("●", nom_de(p), p.get("ville") or "?", il_y_a(p), p.get("version") or "?"))
        maj_lbl.config(text=f"Actualisé à {dt.datetime.now():%H:%M:%S}")

    def choix(_e=None):
        s = arbre.selection()
        if s:
            for p in etat["postes"]:
                if (p.get("pc") or str(id(p))) == s[0]:
                    montrer(p)
                    break
    arbre.bind("<<TreeviewSelect>>", choix)

    def actualiser():
        if etat["jeton"] is None:
            dessiner()
            return

        def travail():
            try:
                p = liste_postes(etat["jeton"])
                win.after(0, lambda: (etat.update(postes=p), dessiner()))
            except ErreurAdmin as e:
                win.after(0, lambda: maj_lbl.config(text=str(e), fg=ROUGE))
        threading.Thread(target=travail, daemon=True).start()

    def cycle():
        actualiser()
        win.after(30000, cycle)                      # toutes les 30 s

    ttk.Button(bas, text="⟳ Actualiser", command=actualiser).pack(side="left")

    def ouvrir_carte(jeton, postes):
        etat.update(jeton=jeton, postes=postes)
        cadre_cnx.pack_forget()
        cadre.pack(fill="both", expand=True)
        cv.pack(side="left")
        droite.pack(side="left", fill="both", expand=True)
        dessiner()
        win.after(30000, cycle)

    if postes_essai is not None:
        ouvrir_carte(None, postes_essai)
    return win
