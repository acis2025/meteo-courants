# Météo Marine Tunisie — version Google Play

Décisions de l'utilisateur (11/12/2026) :
- compte Google Play Console **personnel** « A.C.I.S Marine » (créé le 11/12) → test fermé obligatoire :
  **12 testeurs inscrits pendant 14 jours de suite** avant de pouvoir publier ;
- **clé de signature Play : `admin\cle_google_play.jks`** (alias `upload`), créée le 12/12 par
  `creer_cle_play.bat`. L'ancienne `admin\cle_publication_play.jks` du 21/11 n'est **plus utilisée** (mot de passe
  oublié, jamais envoyée à Google) : gardée, sans l'effacer ;
- **on garde les deux** : l'APK actuel (avec ses mises à jour en ligne) pour les clients déjà installés,
  la version Play pour les nouveaux.

## Ce qui change dans la version Play (et pourquoi)
| Point | Version Play | Raison |
|---|---|---|
| Mises à jour du programme | **aucune en ligne** : `maj_en_ligne.py` remplacé par `maj_en_ligne_play.py` | règle Google « Device and Network Abuse » : pas de code téléchargé hors Play Store |
| Code et pages | copiés depuis `appli/` (dernière version en ligne) au moment de la fabrication | la version Play ne reçoit pas les mises à jour en ligne |
| Données (prévisions, courants, marée, AIS, codes bloqués) | inchangées, téléchargées comme avant | ce sont des données, pas du code |
| Textes | « Entrer un code d'activation », « Abonnement suspendu » | règle de paiement : rien ne doit pousser à payer hors de l'appli |
| Identifiant | `tn.acismarine.play.meteomarinetn` (l'APK : `tn.acismarine.meteomarinetn`) | les deux peuvent être installées ensemble, sans conflit de signature |
| Cible | Android 16 (API 36), fichier `.aab` | exigé pour toute nouvelle appli depuis le 31/08/2026 |

Chaque correction de l'appli Play = nouveau `.aab` envoyé dans Play Console (validation Google : quelques heures à quelques jours).
Les codes d'activation sont liés au téléphone ET à l'installation : un client qui passe de l'APK à la version Play
reçoit un nouveau code (identifiant d'installation différent).

## Fabrication (PC ACIS ou HP, là où `build_android.bat` fonctionne)
1. `git pull` dans `Documents\GitHub\meteo-courants`.
2. **Une seule fois** : `android_play\creer_cle_play.bat` → `admin\cle_google_play.jks`. L'UTILISATEUR choisit et tape
   le mot de passe (jamais Claude). Copier aussitôt la clé sur clé USB. Jamais sur GitHub ni chez un client.
3. `android_play\build_play.bat` → `MeteoMarineTN\PLAY\MeteoMarineTN_Play.aab` (mot de passe demandé à la signature).
   Si la signature a échoué : `android_play\signer_play.bat` signe le fichier déjà fabriqué, sans refaire la fabrication.
4. Play Console → **Tests → Test fermé** → créer une version → envoyer le `.aab`.
   Au 1er envoi, accepter la **signature d'application par Google Play** : la clé `cle_play.jks` devient la
   « clé d'importation » (si elle est perdue, Google peut la remplacer ; elle reste précieuse).
5. Vérifier dans Play Console (Explorateur d'app bundle) : cible API 36, **pages mémoire de 16 Ko** OK.
   Si 16 Ko n'est pas pris en charge, mettre Briefcase à jour et refabriquer.

**Ne plus utiliser `build_android_aab.bat` pour Google Play** : sa version garde les mises à jour en ligne du
programme (interdit sur Google Play) et n'a pas le mode démonstration. `build_play.bat` le remplace.

## Fiche Play Store (à copier dans Play Console)
Textes complets FR / AR / EN, icône 512, bannières 1024 × 500, cadres des captures : dépôt `partage-apk-play-pub`
(`fiche-google-play/`, `visuels/`), préparés le 21/11. Résumé :
- **Nom** : Météo Marine Tunisie
- **Description courte** (80 caractères max.) :
  Vent, vagues, courants et marée sur toutes les côtes tunisiennes et au large.
- **Description complète** :
  Météo Marine Tunisie affiche sur une carte les prévisions marines pour toutes les côtes tunisiennes et la
  haute mer, jusqu'à l'Italie et Malte.

  • Vent et rafales (combinaison des modèles ICON-EU, ECMWF et GFS), en nœuds, avec barbules et couleurs par force
  • Vagues : hauteur, période et direction
  • Courants de surface et marée (Copernicus Marine Service)
  • Pluie et nuages
  • Prévisions jusqu'à 16 jours, au pas d'1 h ou de 3 h
  • Fiche détaillée en touchant la carte : vent, vagues, courant, marée, soleil, lune
  • Prévisions gardées sur le téléphone : consultables en mer, sans réseau
  • Positions AIS des navires

  L'application fonctionne avec un code d'activation fourni par A.C.I.S Marine.
  Sources : DWD (ICON-EU), ECMWF (données ouvertes, licence CC BY 4.0, modifiées), NOAA (GFS), E.U. Copernicus Marine Service.
  Les prévisions sont données à titre indicatif et ne remplacent pas les bulletins officiels.
- **Catégorie** : Météo · **Coordonnées** : e-mail du compte, téléphone +216 22 633 254
- **Icône** 512 × 512 px, **image de présentation** 1024 × 500 px, **au moins 2 captures** du téléphone.

## Réponses Play Console (« Contenu de l'application »)
- **Règles de confidentialité** : URL publique de `confidentialite.html` (à mettre en ligne, voir plus bas).
- **Accès à l'application** : toutes les fonctionnalités demandent un code d'activation → donner aux testeurs de
  Google un moyen d'accès (voir « À décider »).
- **Annonces** : non. **Sécurité des données** : aucune donnée collectée, aucune donnée partagée
  (nom et code restent sur le téléphone ; seuls des fichiers publics sont téléchargés).
- **Classification du contenu** : questionnaire « Utilitaire / productivité », aucune réponse « oui » → Tout public.
- **Public cible** : 18 ans et plus. **Appli d'actualités** : non. **Appli gouvernementale** : non.
- **Fonctionnalités financières, santé** : non.

## Décidé le 11/12 (« Oui » de l'utilisateur, 21:54)
1. **Mode démonstration** (`demo_play.py`, version Play seulement) : sans code valable, la carte montre le vent
   des 3 prochains jours (téléchargement réduit à 4 jours ; 24 h jusqu'au 27/12), avec un bandeau « Démonstration … toutes les
   prévisions avec un code d'activation (⚙ Paramètres) ». Le vrai contrôle du code ne change pas ; un code
   suspendu ou expiré retombe en démonstration. Après activation : téléchargement complet tout de suite.
   Testé ici : sans code → 29 échéances (84 h depuis le calcul, au pas de 3 h), vent seulement, aucune erreur dans la page.
   Dans Play Console, « Accès à l'application » : « L'appli s'ouvre en démonstration sans identifiant ;
   l'abonnement complet se fait avec un code d'activation lié au téléphone. »
2. **Politique de confidentialité** publiée par GitHub Pages depuis `docs/` :
   `https://acis2025.github.io/meteo-courants/confidentialite.html`
   (à activer une fois par l'utilisateur : GitHub → dépôt meteo-courants → Settings → Pages →
   « Deploy from a branch », branche `main`, dossier `/docs` → Save).
3. **Les 12 testeurs** : 12 adresses Gmail (clients, proches) qui s'inscrivent au test fermé et gardent l'appli
   installée 14 jours de suite (en démonstration, ou avec un code d'essai).

## Vente et activation (comme aujourd'hui)
- Le client installe l'appli **gratuite** depuis le Play Store ; elle s'ouvre en démonstration.
- Il donne à A.C.I.S l'**identifiant de l'appareil** (⚙ Paramètres) ; A.C.I.S fait le code avec le générateur.
- Paiement **en dehors de l'appli** (magasin, virement, espèces…) : rien pour Google. Dans l'appli et sur la fiche
  Play Store : ni prix, ni bouton « acheter », ni lien de paiement. En dehors (WhatsApp, Facebook, affiches),
  les prix et offres sont libres.
