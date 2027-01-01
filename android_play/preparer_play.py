"""Prépare la VERSION GOOGLE PLAY de l'appli téléphone, à côté de l'APK habituel (qui ne change pas).

    python preparer_play.py <dossier du projet MeteoMarineTN>

À lancer APRÈS android/preparer_android.py (qui copie le moteur dans android/src/meteomarinetn/moteur).
Crée <projet>/android_play_build/ : copie de android/ avec
  1. le code et les pages LES PLUS RÉCENTS (dossier appli/ du dépôt meteo-courants) : l'appli du Play Store
     ne reçoit pas les mises à jour en ligne, elle doit partir avec la dernière version ;
  2. maj_en_ligne.py remplacé par maj_en_ligne_play.py (aucun code téléchargé : règle de Google Play) ;
  3. aucun texte qui pousse à payer en dehors de l'appli (règle de paiement de Google Play) ;
  3 bis. un MODE DÉMONSTRATION sans code (vent des 3 prochains jours) pour les contrôleurs de Google
     et les testeurs (demo_play.py) ;
  3 ter. un bouton « Assistance A.C.I.S Marine » dans Paramètres, qui ouvre le site (assistance_play.py) ;
  4. pyproject.toml : identifiant tn.acismarine.play.meteomarinetn (différent de l'APK : les deux appli
     peuvent être installées en même temps, sans conflit de signature) et cible Android 16 (API 36).
Décisions de l'utilisateur du 11/12/2026 : clé de signature Play autorisée (Play seulement), garder l'APK
actuel ET la version Play.
"""
import os
import re
import shutil
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
APPLI = os.path.join(os.path.dirname(ICI), "appli")          # dépôt meteo-courants/appli
PROJET = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.getcwd())
SRC = os.path.join(PROJET, "android")
DEST = os.path.join(PROJET, "android_play_build")
PAQUET = os.path.join(DEST, "src", "meteomarinetn")
MOTEUR = os.path.join(PAQUET, "moteur")
INTERDITS = {"maj_en_ligne", "cle_maj_publique", "cle_publique", "ed25519"}   # jamais pris dans appli/
BUNDLE_PLAY = "tn.acismarine.play"
CIBLE_API = "36"

# textes à changer (fichier relatif au paquet, ancien, nouveau)
TEXTES = [
    ("parametres.html", "Activer / renouveler avec un code", "Entrer un code d'activation"),
    ("moteur/licence.py", 'BLOQUE = "Abonnement suspendu : contactez A.C.I.S Marine"', 'BLOQUE = "Abonnement suspendu"'),
]
MOTS_A_SURVEILLER = re.compile(r"renouvel|contactez|achet|\bprix\b|tarif|payer|paiement", re.I)


def erreur(msg: str) -> None:
    sys.exit("ERREUR : " + msg)


def main() -> None:
    if not os.path.isdir(APPLI):
        erreur(f"dossier appli/ du dépôt introuvable : {APPLI}")
    if not os.path.isdir(os.path.join(SRC, "src", "meteomarinetn", "moteur")):
        erreur("moteur absent : lancez d'abord  python android\\preparer_android.py sfax")

    # 0) copie propre de android/ (sans build ni dist)
    shutil.rmtree(DEST, ignore_errors=True)
    shutil.copytree(SRC, DEST, ignore=shutil.ignore_patterns("build", "dist", "__pycache__", "*.pyc", ".briefcase"))

    # 1) code et pages les plus récents (comme le ferait une mise à jour en ligne)
    remplaces = []
    for racine, _, fichiers in os.walk(MOTEUR):
        for f in fichiers:
            nom, ext = os.path.splitext(f)
            neuf = os.path.join(APPLI, f)
            if ext in (".py", ".html") and nom not in INTERDITS and os.path.exists(neuf):
                shutil.copy2(neuf, os.path.join(racine, f))
                remplaces.append(os.path.relpath(os.path.join(racine, f), PAQUET))
    if os.path.exists(os.path.join(APPLI, "parametres.html")):
        shutil.copy2(os.path.join(APPLI, "parametres.html"), os.path.join(PAQUET, "parametres.html"))
        remplaces.append("parametres.html")
    if "moteur/version_appli.py" not in [r.replace("\\", "/") for r in remplaces]:
        erreur("version_appli.py non mis à jour depuis appli/")
    print("Code le plus récent (appli/) :", len(remplaces), "fichiers —", ", ".join(sorted(remplaces)))

    # 2) aucune mise à jour en ligne du programme
    shutil.copy2(os.path.join(ICI, "maj_en_ligne_play.py"), os.path.join(MOTEUR, "maj_en_ligne.py"))
    print("maj_en_ligne.py : version Play (aucun code téléchargé)")

    # 2 bis) mode démonstration sans code (3 jours de vent) : app.py l'installe avant de démarrer le serveur
    shutil.copy2(os.path.join(ICI, "demo_play.py"), os.path.join(PAQUET, "demo_play.py"))
    app = os.path.join(PAQUET, "app.py")
    t = open(app, encoding="utf-8").read()
    t, n = re.subn(r"(?m)^(\s*)from meteomarinetn import serveur\s*$",
                   lambda m: m.group(0) + "\n" + m.group(1) + "from meteomarinetn import demo_play   # version Play"
                   + "\n" + m.group(1) + "demo_play.installer(serveur)", t, count=1)
    if n != 1:
        erreur("app.py : ligne « from meteomarinetn import serveur » introuvable (mode démonstration)")
    open(app, "w", encoding="utf-8").write(t)
    print("Mode démonstration installé (sans code : vent des 3 prochains jours)")

    # 2 bis b) bouton « Assistance A.C.I.S Marine » : ouvre le site dans le navigateur du téléphone
    shutil.copy2(os.path.join(ICI, "assistance_play.py"), os.path.join(PAQUET, "assistance_play.py"))
    t = open(app, encoding="utf-8").read()
    for fonction in ("def _activite(app)", "def _sur_ui(activite, f"):
        if fonction not in t:
            erreur(f"app.py : « {fonction} » introuvable (bouton Assistance)")
    t, n = re.subn(r"(?m)^(\s*)demo_play\.installer\(serveur\)$",
                   lambda m: m.group(0) + "\n" + m.group(1) + "from meteomarinetn import assistance_play"
                   + "\n" + m.group(1) + "assistance_play.installer("
                   + "serveur, lambda url: assistance_play.ouvrir_android(_activite(self), _sur_ui, url))",
                   t, count=1)
    if n != 1:
        erreur("app.py : bouton Assistance non installé")
    open(app, "w", encoding="utf-8").write(t)
    sys.path.insert(0, ICI)
    import assistance_play
    page = os.path.join(PAQUET, "parametres.html")
    try:
        html = assistance_play.modifier_page(open(page, encoding="utf-8").read())
    except ValueError as e:
        erreur(f"parametres.html : {e} (bouton Assistance)")
    open(page, "w", encoding="utf-8").write(html)
    print("Bouton Assistance installé :", assistance_play.URL_ASSISTANCE)

    # 2 bis c) rubrique « Nos applications » dans le menu de la carte (autres programmes A.C.I.S, sans prix)
    import applications_play
    page = os.path.join(MOTEUR, "carte", "carte.html")
    try:
        html = applications_play.modifier_carte(open(page, encoding="utf-8").read())
    except (ValueError, OSError) as e:
        erreur(f"carte.html : {e} (rubrique Nos applications)")
    open(page, "w", encoding="utf-8").write(html)
    print("Rubrique « Nos applications » installée :", len(applications_play.APPLICATIONS), "programmes")

    # 2 ter) aucun numéro d'agence dans l'appli Play (décision du 21/11 : les contacts restent sur la page
    #        de téléchargement et la pub) — à refaire ici car carte.html et parametres.html viennent d'appli/
    for rel in ("moteur/carte/carte.html", "parametres.html"):
        chemin = os.path.join(PAQUET, rel)
        if os.path.exists(chemin):
            lignes = open(chemin, encoding="utf-8").read().splitlines(True)
            gardees = [l for l in lignes if "22 633 254" not in l and "94 596 447" not in l]
            open(chemin, "w", encoding="utf-8").write("".join(gardees))
            print(f"Numéros d'agence retirés de {rel} : {len(lignes) - len(gardees)} ligne(s)")

    # 3) textes
    for rel, ancien, nouveau in TEXTES:
        chemin = os.path.join(PAQUET, rel)
        t = open(chemin, encoding="utf-8").read()
        if ancien in t:
            open(chemin, "w", encoding="utf-8").write(t.replace(ancien, nouveau))
            print(f"Texte changé dans {rel} : « {nouveau} »")
        elif nouveau not in t:
            print(f"ATTENTION : texte introuvable dans {rel} : « {ancien} »")
    for rel in ("parametres.html", "moteur/carte/carte.html", "serveur.py", "moteur/licence.py"):
        chemin = os.path.join(PAQUET, rel)
        if os.path.exists(chemin):
            for n, ligne in enumerate(open(chemin, encoding="utf-8"), 1):
                if MOTS_A_SURVEILLER.search(ligne) and not ligne.lstrip().startswith(("#", "//")):
                    print(f"  à relire ({rel}:{n}) : {ligne.strip()[:110]}")

    # 4) identifiant Play et cible Android 16
    pp = os.path.join(DEST, "pyproject.toml")
    t = open(pp, encoding="utf-8").read()
    t, n = re.subn(r'(?m)^bundle = "[^"]*"', f'bundle = "{BUNDLE_PLAY}"', t)
    if n != 1:
        erreur("ligne bundle introuvable dans pyproject.toml")
    t = re.sub(r'(?m)^target_os_version = .*\n', "", t)
    # versions figées = fabrication réussie du 21/11 sur le Dell (Briefcase 0.4.7, toga-android 0.5.7)
    t = re.sub(r'(?m)^requires = \["toga-android[^"]*"\]', 'requires = ["toga-android==0.5.7"]', t)
    t, n = re.subn(r"(?m)^(version_code = \d+)$", r"\1" + f'\ntarget_os_version = "{CIBLE_API}"', t)
    if n != 1:
        erreur("ligne version_code introuvable dans pyproject.toml")
    # Chaquopy (Gradle) doit trouver le Python de fabrication 3.x : sur le Dell il n'y a ni lanceur « py » ni
    # Python dans le PATH (« Couldn't find Python 3.12 ») -> on lui donne le chemin de CE Python (celui de Briefcase)
    t = re.sub(r'(?ms)^build_gradle_extra_content = """.*?"""\n', "", t)
    if sys.platform == "win32":
        chemin_py = sys.executable.replace("\\", "/")
        t = t.replace(f'target_os_version = "{CIBLE_API}"',
                      f'target_os_version = "{CIBLE_API}"\nbuild_gradle_extra_content = """\n'
                      f'android {{ defaultConfig {{ python {{ buildPython "{chemin_py}" }} }} }}\n"""', 1)
        print("Python de fabrication pour Gradle :", chemin_py)
    open(pp, "w", encoding="utf-8").write(t)
    code = re.search(r"(?m)^version_code = (\d+)", t).group(1)
    version = re.search(r'(?m)^version = "([^"]*)"', t).group(1)

    # contrôle final : aucune trace du téléchargement de code
    stub = open(os.path.join(MOTEUR, "maj_en_ligne.py"), encoding="utf-8").read()
    if "PLAY = True" not in stub or "maj.zip\"" in stub:
        erreur("maj_en_ligne.py n'est pas la version Play")
    open(os.path.join(DEST, "PLAY.txt"), "w", encoding="utf-8").write(
        f"Version Google Play — identifiant {BUNDLE_PLAY}.meteomarinetn — version {version} (code {code})\n")
    print(f"Prêt : {DEST}  |  identifiant {BUNDLE_PLAY}.meteomarinetn  |  version {version} (code {code})"
          f"  |  cible API {CIBLE_API}")


if __name__ == "__main__":
    main()
