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
import math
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
_dernier = {"ok": None, "erreur": "", "heure": None, "commande": None}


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
        r = _requete(SUPABASE_URL.rstrip("/") + "/rest/v1/rpc/meteo_signal", donnees,
                     {"apikey": SUPABASE_ANON, "Authorization": "Bearer " + SUPABASE_ANON},
                     secours_tls=True)
        _dernier.update(ok=True, erreur="", heure=dt.datetime.now(),
                        commande=r if isinstance(r, str) and r else None)
        return True
    except Exception as e:        # noqa: BLE001
        _dernier.update(ok=False, erreur=str(e)[:200], heure=dt.datetime.now())
        return False


def demarrer(version: str = "", log=None, sur_commande=None) -> None:
    """Signal toutes les 30 s, en arrière-plan (silencieux). Appelé une fois au lancement.
    sur_commande(cmd) : appelée (dans ce fil) quand A.C.I.S envoie une commande, ex. « maj »."""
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
            cmd = _dernier.get("commande")
            if ok and cmd and sur_commande is not None:
                _dernier["commande"] = None
                try:
                    sur_commande(cmd)
                except Exception:  # noqa: BLE001
                    pass
            time.sleep(INTERVALLE)
    _fil = threading.Thread(target=boucle, daemon=True)
    _fil.start()


# --------------------------------------------------------------------------- côté administrateur
class ErreurAdmin(Exception):
    pass


def _session_path() -> str:
    return os.path.join(_dossier(), "admin_session.json")


def lire_session() -> dict:
    """Session administrateur mémorisée sur CE PC : e-mail + jeton de renouvellement (jamais le mot de passe)."""
    try:
        return json.load(open(_session_path(), encoding="utf-8"))
    except Exception:             # noqa: BLE001
        return {}


def _ecrire_session(d: dict) -> None:
    try:
        json.dump(d, open(_session_path(), "w", encoding="utf-8"))
    except Exception:             # noqa: BLE001
        pass


def oublier_session() -> None:
    s = lire_session()
    _ecrire_session({"email": s.get("email", "")})


def _jetons(r) -> str:
    if not r or not r.get("access_token"):
        raise ErreurAdmin("Connexion refusée.")
    return r["access_token"]


def connexion_admin(email: str, mot_de_passe: str, memoriser: bool = True) -> str:
    """Jeton de session Supabase de l'administrateur (TLS vérifié obligatoire). Avec memoriser : l'e-mail et le
    jeton de renouvellement sont gardés sur ce PC (le mot de passe ne l'est jamais)."""
    if not actif():
        raise ErreurAdmin("Serveur de présence non configuré dans cette version.")
    try:
        r = _requete(SUPABASE_URL.rstrip("/") + "/auth/v1/token?grant_type=password",
                     {"email": email.strip(), "password": mot_de_passe}, {"apikey": SUPABASE_ANON})
    except urllib.error.HTTPError as e:
        raise ErreurAdmin("E-mail ou mot de passe incorrect." if e.code in (400, 401) else f"Erreur {e.code}")
    except Exception as e:        # noqa: BLE001
        raise ErreurAdmin(f"Serveur injoignable : {e}")
    jeton = _jetons(r)
    _ecrire_session({"email": email.strip(), "refresh": r.get("refresh_token", "") if memoriser else ""})
    return jeton


def reprendre_session() -> str:
    """Nouveau jeton à partir de la session mémorisée (ErreurAdmin s'il faut se reconnecter)."""
    s = lire_session()
    if not s.get("refresh"):
        raise ErreurAdmin("")
    try:
        r = _requete(SUPABASE_URL.rstrip("/") + "/auth/v1/token?grant_type=refresh_token",
                     {"refresh_token": s["refresh"]}, {"apikey": SUPABASE_ANON})
    except urllib.error.HTTPError:
        oublier_session()
        raise ErreurAdmin("Session expirée : reconnectez-vous.")
    except Exception as e:        # noqa: BLE001
        raise ErreurAdmin(f"Serveur injoignable : {e}")
    jeton = _jetons(r)
    s["refresh"] = r.get("refresh_token", s["refresh"])
    _ecrire_session(s)
    return jeton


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


def envoyer_commande(jeton: str, pc, cmd: str = "maj") -> int:
    """Commande à un PC (pc) ou à tous les PC connectés (pc=None). Renvoie le nombre de PC visés."""
    try:
        r = _requete(SUPABASE_URL.rstrip("/") + "/rest/v1/rpc/meteo_commande", {"p_pc": pc, "p_cmd": cmd},
                     {"apikey": SUPABASE_ANON, "Authorization": "Bearer " + jeton})
    except urllib.error.HTTPError as e:
        raise ErreurAdmin("Session expirée : reconnectez-vous." if e.code == 401 else f"Erreur {e.code}")
    except Exception as e:        # noqa: BLE001
        raise ErreurAdmin(f"Serveur injoignable : {e}")
    return int(r or 0)


def trace_poste(jeton: str, pc: str, heures: int = 24) -> list:
    """Positions successives d'un PC sur les dernières heures : [{"t", "lat", "lon", "ville"}, …] (plus ancien d'abord)."""
    depuis = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=heures)).strftime("%Y-%m-%dT%H:%M:%SZ")
    url = (SUPABASE_URL.rstrip("/") + "/rest/v1/meteo_trace?select=t,lat,lon,ville&order=t.asc&limit=5000"
           + "&pc=eq." + urllib.parse.quote(pc) + "&t=gte." + urllib.parse.quote(depuis))
    try:
        r = _requete(url, entetes={"apikey": SUPABASE_ANON, "Authorization": "Bearer " + jeton})
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise ErreurAdmin("Session expirée : reconnectez-vous.")
        if e.code == 404:
            raise ErreurAdmin("Trajectoire pas encore activée sur le serveur (trace.sql).")
        raise ErreurAdmin(f"Erreur {e.code}")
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
    """Connexion (mémorisée) puis carte des clients. postes_essai : données de démonstration (essais)."""
    import tkinter as tk
    from tkinter import ttk
    BLEU, BLEU2, VERT, ROUGE = "#1b265e", "#2c3c86", "#1fa34a", "#d3243a"
    MER, TERRE, CONTOUR, GRIS = "#cfe6f5", "#f4efe2", "#8a8f99", "#5a6280"
    POL = "Segoe UI"

    win = tk.Toplevel(parent) if parent is not None else tk.Tk()
    win.title("A.C.I.S — Administrateur : PC des clients")
    win.configure(bg="white")
    try:
        win.state("zoomed")
    except Exception:             # noqa: BLE001
        win.geometry("1200x760")
    etat = {"jeton": None, "postes": postes_essai or [], "sel": None, "trace": None,
            "lat": 35.0, "lon": 9.8, "ppd": None, "glisse": None, "cycle": None}

    # ---- bandeau
    bandeau = tk.Frame(win, bg=BLEU, height=56)
    bandeau.pack(fill="x")
    tk.Label(bandeau, text="  A.C.I.S Marine", bg=BLEU, fg="white", font=(POL, 16, "bold")).pack(side="left")
    tk.Label(bandeau, text="  ·  PC des clients en temps réel", bg=BLEU, fg="#c9d3ff",
             font=(POL, 12)).pack(side="left")
    zone_cnx = tk.Frame(bandeau, bg=BLEU)
    zone_cnx.pack(side="right", padx=12)
    lbl_cnx = tk.Label(zone_cnx, text="", bg=BLEU, fg="#c9d3ff", font=(POL, 9))
    lbl_cnx.pack(side="left", padx=(0, 8))

    # ---- page de connexion
    page_cnx = tk.Frame(win, bg="#eef2f8")
    carte_cnx = tk.Frame(page_cnx, bg="white", padx=34, pady=28, highlightbackground="#dde3ef",
                         highlightthickness=1)
    carte_cnx.place(relx=0.5, rely=0.42, anchor="center")
    tk.Label(carte_cnx, text="Mode administrateur", bg="white", fg=BLEU, font=(POL, 17, "bold")).pack(anchor="w")
    tk.Label(carte_cnx, text="Compte Acis Gestion. Le mot de passe n'est jamais enregistré.", bg="white",
             fg=GRIS, font=(POL, 9)).pack(anchor="w", pady=(2, 16))
    sess = lire_session()
    v_mail, v_mdp, v_mem = tk.StringVar(value=sess.get("email", "")), tk.StringVar(), tk.BooleanVar(value=True)
    champs = []
    for lib, var, cache in (("E-mail", v_mail, ""), ("Mot de passe", v_mdp, "•")):
        tk.Label(carte_cnx, text=lib, bg="white", fg=BLEU, font=(POL, 10, "bold")).pack(anchor="w")
        e = ttk.Entry(carte_cnx, textvariable=var, show=cache, width=38, font=(POL, 11))
        e.pack(anchor="w", pady=(2, 10), ipady=3)
        champs.append(e)
    tk.Checkbutton(carte_cnx, text="Rester connecté sur ce PC", variable=v_mem, bg="white",
                   activebackground="white", font=(POL, 9)).pack(anchor="w")
    msg = tk.Label(carte_cnx, text="", bg="white", fg=ROUGE, font=(POL, 9, "bold"), wraplength=330,
                   justify="left")
    msg.pack(anchor="w", pady=(6, 0))

    def valider(_e=None):
        if etat["jeton"]:
            return
        msg.config(text="Connexion…", fg=BLEU)
        mail, mdp, mem = v_mail.get(), v_mdp.get(), v_mem.get()

        def travail():
            try:
                j = connexion_admin(mail, mdp, mem)
                p = liste_postes(j)
                win.after(0, lambda: ouvrir_carte(j, p))
            except ErreurAdmin as e:
                win.after(0, lambda: msg.config(text=str(e), fg=ROUGE))
        threading.Thread(target=travail, daemon=True).start()
    tk.Button(carte_cnx, text="Se connecter", command=valider, bg=BLEU, fg="white", relief="flat",
              activebackground=BLEU2, activeforeground="white", font=(POL, 11, "bold"), padx=18, pady=6,
              cursor="hand2").pack(anchor="w", pady=(12, 0))
    win.bind("<Return>", valider)

    # ---- page carte
    page = tk.Frame(win, bg="white")
    cote_carte = tk.Frame(page, bg=MER)
    cote_carte.pack(side="left", fill="both", expand=True)
    cv = tk.Canvas(cote_carte, bg=MER, highlightthickness=0, cursor="fleur")
    cv.pack(fill="both", expand=True)
    droite = tk.Frame(page, bg="white", width=520, padx=14, pady=12)
    droite.pack(side="right", fill="y")
    droite.pack_propagate(False)

    cartes = tk.Frame(droite, bg="white")
    cartes.pack(fill="x")

    def tuile(titre, coul):
        f = tk.Frame(cartes, bg="#f6f8fc", padx=12, pady=8, highlightbackground="#e3e8f2", highlightthickness=1)
        f.pack(side="left", fill="x", expand=True, padx=(0, 8))
        n = tk.Label(f, text="0", bg="#f6f8fc", fg=coul, font=(POL, 22, "bold"))
        n.pack(anchor="w")
        tk.Label(f, text=titre, bg="#f6f8fc", fg=GRIS, font=(POL, 9, "bold")).pack(anchor="w")
        return n
    n_tot, n_ok, n_ko = tuile("PC", BLEU), tuile("CONNECTÉS", VERT), tuile("HORS LIGNE", ROUGE)

    style = ttk.Style(win)
    try:
        style.configure("Admin.Treeview", rowheight=28, font=(POL, 10))
        style.configure("Admin.Treeview.Heading", font=(POL, 10, "bold"), foreground=BLEU)
    except Exception:             # noqa: BLE001
        pass
    colonnes = ("etat", "nom", "ville", "vu", "version")
    cadre_liste = tk.Frame(droite, bg="white")
    cadre_liste.pack(fill="both", expand=True, pady=(12, 8))
    arbre = ttk.Treeview(cadre_liste, columns=colonnes, show="headings", style="Admin.Treeview")
    for c, t, l in (("etat", "", 28), ("nom", "Client", 170), ("ville", "Ville", 95),
                    ("vu", "Dernier signal", 120), ("version", "Version", 70)):
        arbre.heading(c, text=t, anchor="w")
        arbre.column(c, width=l, anchor="w", stretch=(c == "nom"))
    barre = ttk.Scrollbar(cadre_liste, orient="vertical", command=arbre.yview)
    arbre.configure(yscrollcommand=barre.set)
    arbre.pack(side="left", fill="both", expand=True)
    barre.pack(side="right", fill="y")
    arbre.tag_configure("vert", foreground=VERT)
    arbre.tag_configure("rouge", foreground=ROUGE)
    arbre.tag_configure("pair", background="#f7f9fd")

    fiche = tk.Frame(droite, bg="#f6f8fc", padx=12, pady=10, highlightbackground="#e3e8f2", highlightthickness=1)
    fiche.pack(fill="x")
    fiche_titre = tk.Label(fiche, text="Cliquez un point ou une ligne", bg="#f6f8fc", fg=BLEU,
                           font=(POL, 12, "bold"), anchor="w", justify="left")
    fiche_titre.pack(fill="x")
    fiche_txt = tk.Label(fiche, text="Molette : zoom · glisser : déplacer · double-clic sur une ligne : aller au PC",
                         bg="#f6f8fc", fg=GRIS, font=(POL, 10), anchor="w", justify="left", wraplength=470)
    fiche_txt.pack(fill="x", pady=(4, 0))
    ligne_cmd = tk.Frame(fiche, bg="#f6f8fc")
    ligne_cmd.pack(fill="x", pady=(8, 0))
    bas = tk.Frame(droite, bg="white")
    bas.pack(fill="x", pady=(10, 0))
    maj_lbl = tk.Label(droite, text="", bg="white", fg=GRIS, font=(POL, 9), anchor="w", justify="left",
                       wraplength=480)
    maj_lbl.pack(fill="x", pady=(4, 0))

    # ---- carte : projection simple, zoom (molette / boutons) et déplacement (glisser)
    try:
        import visionneuse
        terres, frontieres = visionneuse.lire_cotes()
    except Exception:             # noqa: BLE001
        visionneuse, terres, frontieres = None, [], []
    monde = []                                     # fond Europe + Afrique du Nord (Natural Earth 50 m, allégé)
    try:
        brut = None
        try:
            import maj_en_ligne
            brut = maj_en_ligne.ressource("monde_europe.json")
        except Exception:         # noqa: BLE001
            brut = None
        if brut is None:
            chemin = os.path.join(os.path.dirname(os.path.abspath(__file__)), "monde_europe.json")
            brut = open(chemin, "rb").read()
        monde = json.loads(brut.decode("utf-8"))
    except Exception:             # noqa: BLE001
        monde = []
    boites_monde = [(min(a for a, _ in q), max(a for a, _ in q), min(b for _, b in q), max(b for _, b in q))
                    for q in monde]

    boites = [(min(a for a, _ in q), max(a for a, _ in q), min(b for _, b in q), max(b for _, b in q))
              if q else (0, 0, 0, 0) for q in terres]

    def taille():
        return max(cv.winfo_width(), 200), max(cv.winfo_height(), 200)

    def vue_tunisie():
        w, h = taille()
        etat["ppd"] = min(w / 6.4, h / 8.6)            # toute la Tunisie
        etat["lat"], etat["lon"] = 34.1, 9.9

    def xy(la, lo):
        w, h = taille()
        k = etat["ppd"]
        kx = k * math.cos(math.radians(etat["lat"]))
        return w / 2 + (lo - etat["lon"]) * kx, h / 2 - (la - etat["lat"]) * k

    def latlon(x, y):
        w, h = taille()
        k = etat["ppd"]
        kx = k * math.cos(math.radians(etat["lat"]))
        return etat["lat"] - (y - h / 2) / k, etat["lon"] + (x - w / 2) / kx

    def fmt_pos(la, lo):
        try:
            return visionneuse.position(la, lo)
        except Exception:         # noqa: BLE001
            return f"{la:.4f}, {lo:.4f}"

    def nom_de(p):
        n = p.get("nom") or "(sans nom)"
        return f"{n} · n°{p['numero']}" if p.get("numero") else n

    def bulle(e, p):
        cv.delete("bulle")
        ok = en_ligne(p)
        pos = fmt_pos(p["lat"], p["lon"]) if p.get("lat") is not None else "position inconnue"
        texte = (f"{nom_de(p)}\n{'● Connecté' if ok else '● Hors ligne'} — {il_y_a(p)}\n"
                 f"{p.get('ville') or '?'}, {p.get('pays') or ''}\n{pos}")
        w, h = taille()
        t = cv.create_text(e.x + 22, e.y + 16, text=texte, anchor="nw", font=(POL, 10, "bold"),
                           fill=VERT if ok else ROUGE, tags="bulle")
        x0, y0, x1, y1 = cv.bbox(t)
        if x1 + 8 > w:
            cv.move(t, -(x1 - x0) - 50, 0)
        if y1 + 8 > h:
            cv.move(t, 0, -(y1 - y0) - 40)
        x0, y0, x1, y1 = cv.bbox(t)
        r = cv.create_rectangle(x0 - 8, y0 - 6, x1 + 8, y1 + 6, fill="white", outline="#c3cad8", tags="bulle")
        cv.tag_lower(r, t)

    def dessiner():
        if etat["ppd"] is None:
            vue_tunisie()
        cv.delete("all")
        w, h = taille()
        la0, lo0 = latlon(0, h)
        la1, lo1 = latlon(w, 0)
        for poly, (a0, a1, b0, b1) in zip(monde, boites_monde):
            if a1 < la0 - 0.5 or a0 > la1 + 0.5 or b1 < lo0 - 0.5 or b0 > lo1 + 0.5:
                continue
            pts = [c for la, lo in poly for c in xy(la, lo)]
            if len(pts) >= 6:
                cv.create_polygon(pts, fill=TERRE, outline=CONTOUR, width=1)
        for poly, (a0, a1, b0, b1) in zip(terres, boites):
            if a1 < la0 - 0.5 or a0 > la1 + 0.5 or b1 < lo0 - 0.5 or b0 > lo1 + 0.5:
                continue                                   # hors de la vue
            pts = [c for la, lo in poly for c in xy(la, lo)]
            if len(pts) >= 6:
                cv.create_polygon(pts, fill=TERRE, outline=CONTOUR, width=1)
        for ligne in frontieres:
            pts = [c for la, lo in ligne for c in xy(la, lo)]
            if len(pts) >= 4:
                cv.create_line(pts, fill="#a7adb8", dash=(5, 3))
        tr = etat["trace"]                                  # trajectoire du PC choisi (clic droit)
        if tr and tr.get("points"):
            pts = tr["points"]
            ligne = [c for q in pts for c in xy(q["lat"], q["lon"])]
            if len(ligne) >= 4:
                cv.create_line(ligne, fill=BLEU2, width=3, dash=(7, 4), arrow="last", arrowshape=(12, 14, 5))
            for q in pts:
                x, y = xy(q["lat"], q["lon"])
                cv.create_oval(x - 3, y - 3, x + 3, y + 3, fill="white", outline=BLEU2, width=2)
            x, y = xy(pts[0]["lat"], pts[0]["lon"])
            d0 = date_utc(pts[0].get("t"))
            cv.create_text(x - 8, y + 12, anchor="ne", fill=BLEU2, font=(POL, 9, "bold"),
                           text="départ " + (f"{d0.astimezone(dt.timezone(dt.timedelta(hours=1))):%d/%m %H:%M}"
                                             if d0 else ""))
        postes = etat["postes"]
        groupes = {}
        for p in postes:
            if p.get("lat") is None or p.get("lon") is None:
                continue
            groupes.setdefault((round(p["lat"], 3), round(p["lon"], 3)), []).append(p)
        r0 = 8 if etat["ppd"] < 150 else 10
        poses = []                                         # cadres des étiquettes déjà écrites
        for (la, lo), liste in groupes.items():
            x, y = xy(la, lo)
            for i, p in enumerate(sorted(liste, key=en_ligne)):
                dx = (i % 4) * (2 * r0 + 4) - (min(len(liste), 4) - 1) * (r0 + 2)
                dy = (i // 4) * (2 * r0 + 4)
                ok = en_ligne(p)
                coul = VERT if ok else ROUGE
                r = r0 + 3 if p.get("pc") == etat["sel"] else r0
                if ok:
                    cv.create_oval(x + dx - r - 5, y + dy - r - 5, x + dx + r + 5, y + dy + r + 5,
                                   outline=coul, width=2)
                o = cv.create_oval(x + dx - r, y + dy - r, x + dx + r, y + dy + r, fill=coul,
                                   outline="white", width=2)
                cv.tag_bind(o, "<Button-1>", lambda _e, p=p: montrer(p))
                cv.tag_bind(o, "<Button-3>", lambda e, p=p: menu_poste(e, p))
                cv.tag_bind(o, "<Enter>", lambda e, p=p: (cv.config(cursor="hand2"), bulle(e, p)))
                cv.tag_bind(o, "<Leave>", lambda _e: (cv.config(cursor="fleur"), cv.delete("bulle")))
            villes = sorted({p.get("ville") or "?" for p in liste})
            etiquette = " / ".join(villes) + (f"  ({len(liste)})" if len(liste) > 1 else "")
            ty = y - r0 - 6
            t = cv.create_text(x + r0 + 8, ty, text=etiquette, anchor="w", fill=BLEU, font=(POL, 10, "bold"))
            for _ in range(8):                             # décale vers le bas tant que ça chevauche une autre
                b = cv.bbox(t)
                if not any(b[0] < q[2] and q[0] < b[2] and b[1] < q[3] and q[1] < b[3] for q in poses):
                    break
                cv.move(t, 0, 16)
            poses.append(cv.bbox(t))
        # échelle de zoom
        cv.create_text(12, h - 12, anchor="sw", fill=GRIS, font=(POL, 9),
                       text=f"Zoom ×{etat['ppd'] / (min(w / 6.4, h / 8.6)):.1f}")

    def remplir_liste():
        postes = etat["postes"]
        ok = sum(1 for p in postes if en_ligne(p))
        n_tot.config(text=str(len(postes)))
        n_ok.config(text=str(ok))
        n_ko.config(text=str(len(postes) - ok))
        sel = arbre.selection()
        arbre.delete(*arbre.get_children())
        for i, p in enumerate(sorted(postes, key=lambda p: (not en_ligne(p), p.get("nom") or ""))):
            enl = en_ligne(p)
            tags = ("vert" if enl else "rouge",) + (("pair",) if i % 2 else ())
            arbre.insert("", "end", iid=p.get("pc") or str(id(p)), tags=tags,
                         values=("●", nom_de(p), p.get("ville") or "?", il_y_a(p), p.get("version") or "?"))
        if sel and arbre.exists(sel[0]):
            arbre.selection_set(sel[0])
        maj_lbl.config(text=f"Actualisé à {dt.datetime.now():%H:%M:%S}", fg=GRIS)

    def tout():
        dessiner()
        remplir_liste()

    def montrer(p, centrer=False):
        etat["sel"] = p.get("pc")
        ok = en_ligne(p)
        pos = f"{p.get('ville') or '?'}, {p.get('pays') or ''}".strip(", ")
        fiche_titre.config(text=f"{'● CONNECTÉ' if ok else '● HORS LIGNE'}  {nom_de(p)}",
                           fg=VERT if ok else ROUGE)
        hors = (p.get("pays") or "Tunisia") not in ("Tunisia", "Tunisie")
        if hors:
            pos += "  ⚠ hors de Tunisie : c'est la ville du fournisseur Internet (Starlink, VPN…), pas le bateau"
        fiche_txt.config(text=(f"Dernier signal : {il_y_a(p)}\nVille (par Internet) : {pos}\n"
                               f"Position : {fmt_pos(p['lat'], p['lon']) if p.get('lat') is not None else '?'}\n"
                               f"Version : {p.get('version') or '?'}   ·   PC : {p.get('machine') or '?'}\n"
                               f"Empreinte du code : {p.get('empreinte') or '—'}"), fg="#2a2f45")
        if centrer and p.get("lat") is not None:
            etat["lat"], etat["lon"] = p["lat"], p["lon"]
            w, h = taille()
            etat["ppd"] = max(etat["ppd"] or 0, min(w / 6.4, h / 8.6) * 6)
        dessiner()

    def p_de_ligne():
        s = arbre.selection()
        if s:
            for p in etat["postes"]:
                if (p.get("pc") or str(id(p))) == s[0]:
                    return p
        return None
    arbre.bind("<<TreeviewSelect>>", lambda _e: (lambda p: p and montrer(p))(p_de_ligne()))
    arbre.bind("<Double-1>", lambda _e: (lambda p: p and montrer(p, centrer=True))(p_de_ligne()))

    def zoom(facteur, x=None, y=None):
        w, h = taille()
        x = w / 2 if x is None else x
        y = h / 2 if y is None else y
        la, lo = latlon(x, y)
        base = min(w / 6.4, h / 8.6)
        etat["ppd"] = min(max(etat["ppd"] * facteur, base * 0.08), base * 120)
        la2, lo2 = latlon(x, y)                        # le point sous la souris reste en place
        etat["lat"] += la - la2
        etat["lon"] += lo - lo2
        dessiner()

    def molette(e):
        d = e.delta if getattr(e, "delta", 0) else (120 if getattr(e, "num", 0) == 4 else -120)
        zoom(1.25 if d > 0 else 0.8, e.x, e.y)
    cv.bind("<MouseWheel>", molette)
    cv.bind("<Button-4>", molette)
    cv.bind("<Button-5>", molette)

    def debut(e):
        etat["glisse"] = (e.x, e.y, etat["lat"], etat["lon"])

    def glisser(e):
        g = etat["glisse"]
        if not g:
            return
        k = etat["ppd"]
        kx = k * math.cos(math.radians(g[2]))
        etat["lat"] = g[2] + (e.y - g[1]) / k
        etat["lon"] = g[3] - (e.x - g[0]) / kx
        dessiner()
    cv.bind("<ButtonPress-1>", debut, add="+")
    cv.bind("<B1-Motion>", glisser)
    cv.bind("<ButtonRelease-1>", lambda _e: etat.update(glisse=None))
    cv.bind("<Configure>", lambda _e: dessiner())

    outils = tk.Frame(cote_carte, bg=MER)
    outils.place(x=12, y=12)
    def vue_tous():
        pts = [(p["lat"], p["lon"]) for p in etat["postes"] if p.get("lat") is not None]
        if not pts:
            return
        w, h = taille()
        a0, a1 = min(a for a, _ in pts), max(a for a, _ in pts)
        b0, b1 = min(b for _, b in pts), max(b for _, b in pts)
        etat["lat"], etat["lon"] = (a0 + a1) / 2, (b0 + b1) / 2
        cosl = math.cos(math.radians(etat["lat"]))
        base = min(w / 6.4, h / 8.6)
        etat["ppd"] = max(base * 0.08, min(h * 0.8 / max(a1 - a0, 1.0), w * 0.8 / max((b1 - b0) * cosl, 1.0),
                                           base * 6))
        dessiner()

    for txt, cmd in (("+", lambda: zoom(1.5)), ("−", lambda: zoom(1 / 1.5)),
                     ("Tunisie", lambda: (vue_tunisie(), dessiner())), ("Tous les PC", vue_tous)):
        tk.Button(outils, text=txt, command=cmd, bg="white", fg=BLEU, relief="flat", cursor="hand2",
                  font=(POL, 12 if len(txt) == 1 else 9, "bold"), width=3 if len(txt) == 1 else 10,
                  highlightbackground="#c3cad8", highlightthickness=1).pack(pady=(0, 4), anchor="w")

    # ---- clic droit : trajectoire, centrer, mettre à jour
    def charger_trace(p, heures):
        if etat["jeton"] is None:
            maj_lbl.config(text="Essai : pas de trajectoire.", fg=ROUGE)
            return
        maj_lbl.config(text=f"Trajectoire de {nom_de(p)} ({heures} h)…", fg=GRIS)

        def travail():
            try:
                try:
                    pts = trace_poste(etat["jeton"], p["pc"], heures)
                except ErreurAdmin as e:
                    if "expirée" not in str(e):
                        raise
                    etat["jeton"] = reprendre_session()
                    pts = trace_poste(etat["jeton"], p["pc"], heures)

                def fini():
                    etat["trace"] = {"pc": p["pc"], "points": pts}
                    villes = []
                    for q in pts:
                        if q.get("ville") and (not villes or villes[-1] != q["ville"]):
                            villes.append(q["ville"])
                    maj_lbl.config(text=(f"Trajectoire de {nom_de(p)} sur {heures} h : {len(pts)} position(s)"
                                         + (" — " + " → ".join(villes[-8:]) if villes else "")
                                         if pts else f"Aucune position enregistrée pour {nom_de(p)} sur {heures} h."),
                                   fg=BLEU)
                    if pts:
                        a = [q["lat"] for q in pts] + [p["lat"]] if p.get("lat") is not None else [q["lat"] for q in pts]
                        b = [q["lon"] for q in pts] + [p["lon"]] if p.get("lon") is not None else [q["lon"] for q in pts]
                        w, h = taille()
                        etat["lat"], etat["lon"] = (min(a) + max(a)) / 2, (min(b) + max(b)) / 2
                        cosl = math.cos(math.radians(etat["lat"]))
                        base = min(w / 6.4, h / 8.6)
                        etat["ppd"] = max(base * 0.08, min(h * 0.7 / max(max(a) - min(a), 0.3),
                                                           w * 0.7 / max((max(b) - min(b)) * cosl, 0.3), base * 20))
                    dessiner()
                win.after(0, fini)
            except ErreurAdmin as e:
                win.after(0, lambda: maj_lbl.config(text=str(e) or "Reconnectez-vous", fg=ROUGE))
        threading.Thread(target=travail, daemon=True).start()

    def effacer_trace():
        etat["trace"] = None
        dessiner()

    def menu_poste(e, p):
        montrer(p)
        m = tk.Menu(win, tearoff=0, font=(POL, 10))
        m.add_command(label=f"  {nom_de(p)}", state="disabled")
        m.add_separator()
        for lib, h in (("Trajectoire des dernières 24 h", 24), ("Trajectoire des 7 derniers jours", 168),
                       ("Trajectoire des 30 derniers jours", 720)):
            m.add_command(label=lib, command=lambda h=h: charger_trace(p, h))
        if etat["trace"]:
            m.add_command(label="Effacer la trajectoire", command=effacer_trace)
        m.add_separator()
        m.add_command(label="Centrer la carte sur ce PC", command=lambda: montrer(p, centrer=True))
        m.add_command(label="Mettre à jour ce PC", command=lambda: (montrer(p), commander(False)))
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def menu_ligne(e):
        iid = arbre.identify_row(e.y)
        if iid:
            arbre.selection_set(iid)
            p = p_de_ligne()
            if p:
                menu_poste(e, p)
    arbre.bind("<Button-3>", menu_ligne)

    # ---- clavier : + / − pour zoomer, flèches pour déplacer la carte
    def deplacer(dx, dy):
        w, h = taille()
        k = etat["ppd"]
        kx = k * math.cos(math.radians(etat["lat"]))
        etat["lon"] += dx * w / 6 / kx
        etat["lat"] += dy * h / 6 / k
        dessiner()

    def touche_zoom(f):
        if page.winfo_ismapped():
            zoom(f)
    for t in ("<plus>", "<KP_Add>", "<equal>"):
        win.bind(t, lambda _e: touche_zoom(1.5))
    for t in ("<minus>", "<KP_Subtract>"):
        win.bind(t, lambda _e: touche_zoom(1 / 1.5))
    for t, d in (("<Left>", (-1, 0)), ("<Right>", (1, 0)), ("<Up>", (0, 1)), ("<Down>", (0, -1))):
        cv.bind(t, lambda _e, d=d: deplacer(*d))
    cv.bind("<Enter>", lambda _e: cv.focus_set(), add="+")
    cv.bind("<ButtonPress-1>", lambda _e: cv.focus_set(), add="+")

    # ---- actualisation
    def actualiser():
        if etat["jeton"] is None:
            tout()
            return

        def travail():
            try:
                try:
                    p = liste_postes(etat["jeton"])
                except ErreurAdmin:
                    etat["jeton"] = reprendre_session()     # jeton expiré (1 h) : renouvelé sans mot de passe
                    p = liste_postes(etat["jeton"])
                win.after(0, lambda: (etat.update(postes=p), tout()))
            except ErreurAdmin as e:
                win.after(0, lambda: maj_lbl.config(text=str(e) or "Reconnectez-vous", fg=ROUGE))
        threading.Thread(target=travail, daemon=True).start()

    def cycle():
        actualiser()
        etat["cycle"] = win.after(30000, cycle)                    # toutes les 30 s

    def commander(tous: bool):
        pc = None if tous else etat["sel"]
        if not tous and not pc:
            maj_lbl.config(text="Choisissez d'abord un PC.", fg=ROUGE)
            return
        if etat["jeton"] is None:
            maj_lbl.config(text="Essai : commande non envoyée.", fg=ROUGE)
            return

        def travail():
            try:
                try:
                    n = envoyer_commande(etat["jeton"], pc)
                except ErreurAdmin:
                    etat["jeton"] = reprendre_session()
                    n = envoyer_commande(etat["jeton"], pc)
                win.after(0, lambda: maj_lbl.config(
                    text=f"Mise à jour demandée à {n} PC : redémarrage dans la minute s'il y a du nouveau.", fg=VERT))
            except ErreurAdmin as e:
                win.after(0, lambda: maj_lbl.config(text=str(e) or "Reconnectez-vous", fg=ROUGE))
        threading.Thread(target=travail, daemon=True).start()

    tk.Button(ligne_cmd, text="⟳ Mettre à jour ce PC", command=lambda: commander(False), bg="white", fg=BLEU,
              relief="flat", font=(POL, 9, "bold"), padx=8, cursor="hand2", highlightbackground="#c3cad8",
              highlightthickness=1).pack(side="left")
    tk.Button(bas, text="⟳  Actualiser", command=actualiser, bg=BLEU, fg="white", relief="flat",
              font=(POL, 10, "bold"), padx=12, pady=3, cursor="hand2").pack(side="left")
    tk.Button(bas, text="Mettre à jour tous les connectés", command=lambda: commander(True), bg="white", fg=BLEU,
              relief="flat", font=(POL, 10, "bold"), padx=10, pady=3, cursor="hand2", highlightbackground="#c3cad8",
              highlightthickness=1).pack(side="left", padx=(8, 0))

    def deconnecter():
        oublier_session()
        etat["jeton"] = None
        if etat["cycle"]:
            win.after_cancel(etat["cycle"])
        page.pack_forget()
        btn_deco.pack_forget()
        lbl_cnx.config(text="")
        v_mdp.set("")
        msg.config(text="")
        page_cnx.pack(fill="both", expand=True)
    btn_deco = tk.Button(zone_cnx, text="Se déconnecter", command=deconnecter, bg=BLEU2, fg="white",
                         relief="flat", font=(POL, 9, "bold"), padx=10, cursor="hand2")

    def ouvrir_carte(jeton, postes):
        etat.update(jeton=jeton, postes=postes)
        page_cnx.pack_forget()
        page.pack(fill="both", expand=True)
        if jeton:
            lbl_cnx.config(text=lire_session().get("email", ""))
            btn_deco.pack(side="left")
        win.after(50, tout)
        etat["cycle"] = win.after(30000, cycle)

    if postes_essai is not None:
        ouvrir_carte(None, postes_essai)
    else:
        page_cnx.pack(fill="both", expand=True)
        (champs[1] if v_mail.get() else champs[0]).focus_set()
        if sess.get("refresh"):                     # session mémorisée : pas de mot de passe à retaper
            msg.config(text="Reconnexion automatique…", fg=BLEU)

            def auto():
                try:
                    j = reprendre_session()
                    p = liste_postes(j)
                    win.after(0, lambda: ouvrir_carte(j, p))
                except ErreurAdmin as e:
                    win.after(0, lambda: msg.config(text=str(e) or "Entrez votre mot de passe.", fg=ROUGE))
            threading.Thread(target=auto, daemon=True).start()
    return win
