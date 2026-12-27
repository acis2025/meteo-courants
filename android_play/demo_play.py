"""MODE DÉMONSTRATION de la version Google Play (décision de l'utilisateur, 11/12/2026).

Sans code d'activation valable, l'appli du Play Store montre quand même la carte, réduite :
les 3 prochains jours, vent seulement (24 h jusqu'au 27/12/2026, allongé à la demande des testeurs). Les contrôleurs de Google et les 12 testeurs peuvent ainsi l'ouvrir
(un code est lié à UN téléphone : impossible d'en préparer un pour un téléphone inconnu).
Avec un code valable, tout redevient comme dans l'APK. Aucun texte ne pousse à payer (règle Google Play).

Installé par app.py de la version Play :  demo_play.installer(serveur)  (avant serveur.demarrer).
L'APK habituel n'a pas ce fichier : sans code, il reste fermé comme avant.
"""
import datetime as dt
import threading

HEURES_DEMO = 84                # depuis le calcul : 72 h à venir + 12 h, l'âge maximal d'une prévision fraîche
JOURS_DEMO = 4                  # téléchargement réduit en démonstration (il couvre HEURES_DEMO)
CODES_DEMO = {"UGRD", "VGRD"}   # vent seulement
NOM_DEMO = "Démonstration"
ABONNEMENT_DEMO = "Démonstration : vent des 3 prochains jours"
BANDEAU = "Démonstration : vent des 3 prochains jours — toutes les prévisions avec un code d'activation (⚙ Paramètres)"

_fil = threading.local()        # vrai seulement dans le fil d'un téléchargement de démonstration


def _filtrer(champs):
    """Messages GRIB du mode démo : vent, de la 1re échéance à +HEURES_DEMO."""
    vent = [c for c in champs if getattr(c, "code", None) in CODES_DEMO]
    if not vent:
        return vent
    debut = min(c.date_prevue for c in vent)
    fin = debut + dt.timedelta(hours=HEURES_DEMO)
    return [c for c in vent if c.date_prevue <= fin]


def installer(serveur) -> None:
    Appli = serveur.Appli
    if getattr(Appli, "_demo_play", False):
        return
    Appli._demo_play = True
    info_vraie, page_vraie = Appli.info_licence, Appli.page_carte
    tel_vrai, tel_fil_vrai, init_vrai = Appli.telecharger, Appli._telecharger, Appli.__init__
    activer_vrai = Appli.activer

    def info_licence(self) -> dict:
        i = info_vraie(self)                       # le vrai contrôle (code, date, codes suspendus)
        if i.get("ok"):
            return i
        return {"ok": True, "demo": True, "nom": NOM_DEMO, "fin": "", "jours": None, "erreur": i.get("erreur", "")}

    def telecharger(self, jours: int, pas: int) -> dict:
        if info_licence(self).get("demo"):
            jours, pas = min(int(jours), JOURS_DEMO), 3
        return tel_vrai(self, jours, pas)

    def _telecharger(self, jours: int, pas: int):
        _fil.demo = bool(info_licence(self).get("demo"))
        try:
            return tel_fil_vrai(self, jours, pas)
        finally:
            _fil.demo = False

    def activer(self, nom: str, code: str) -> dict:
        etait_demo = bool(info_licence(self).get("demo"))
        r = activer_vrai(self, nom, code)
        if r.get("ok") and etait_demo:            # fin de la démonstration : toutes les prévisions tout de suite
            reg = self.reglages()
            tel_vrai(self, reg["jours"], reg["pas"])
        return r

    def page_carte(self) -> str:
        demo = bool(info_licence(self).get("demo"))
        if getattr(self, "_demo_mode", None) != demo:           # passage démo <-> abonnement : carte refaite
            self._cache = (None, None)
            self._demo_mode = demo
        if not demo:
            return page_vraie(self)
        import donnees_carte
        construire, page_html = donnees_carte.construire, donnees_carte.page_html

        def page_demo(d, nom, options=None, *a, **k):
            options = dict(options or {})
            options["abonnement"] = ABONNEMENT_DEMO
            options["bandeau"] = BANDEAU
            return page_html(d, "", options, *a, **k)
        donnees_carte.construire = lambda champs, *a, **k: construire(_filtrer(champs), *a, **k)
        donnees_carte.page_html = page_demo
        try:
            return page_vraie(self)
        finally:
            donnees_carte.construire, donnees_carte.page_html = construire, page_html

    def __init__(self, dossier: str):
        init_vrai(self, dossier)
        mm, licence = self.mm, self.licence
        if getattr(mm, "_demo_play", False):
            return
        controle = mm.controle_licence

        def controle_licence(*a, **k):             # refus normal partout, sauf téléchargement de démonstration
            try:
                return controle(*a, **k)
            except licence.LicenceInvalide:
                if getattr(_fil, "demo", False):
                    return {"nom": NOM_DEMO, "fin": "", "demo": True}
                raise
        mm.controle_licence = controle_licence
        mm._demo_play = True

    Appli.info_licence = info_licence
    Appli.telecharger = telecharger
    Appli._telecharger = _telecharger
    Appli.page_carte = page_carte
    Appli.activer = activer
    Appli.__init__ = __init__
