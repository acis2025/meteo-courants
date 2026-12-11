# Météo Marine Tunisie — version Google Play

Décisions de l'utilisateur (11/12/2026) :
- compte Google Play Console **personnel** « A.C.I.S Marine » (créé le 11/12) → test fermé obligatoire :
  **12 testeurs inscrits pendant 14 jours de suite** avant de pouvoir publier ;
- **nouvelle clé de signature autorisée, pour le Play Store SEULEMENT** (`admin\cle_play.jks`) ;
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
2. **Une seule fois** : `android_play\creer_cle_play.bat` → `admin\cle_play.jks`. L'UTILISATEUR choisit et tape
   le mot de passe (jamais Claude). Copier aussitôt la clé sur clé USB. Jamais sur GitHub ni chez un client.
3. `android_play\build_play.bat` → `MeteoMarineTN\PLAY\MeteoMarineTN_Play.aab` (mot de passe demandé à la signature).
4. Play Console → **Tests → Test fermé** → créer une version → envoyer le `.aab`.
   Au 1er envoi, accepter la **signature d'application par Google Play** : la clé `cle_play.jks` devient la
   « clé d'importation » (si elle est perdue, Google peut la remplacer ; elle reste précieuse).
5. Vérifier dans Play Console (Explorateur d'app bundle) : cible API 36, **pages mémoire de 16 Ko** OK.
   Si 16 Ko n'est pas pris en charge, mettre Briefcase à jour et refabriquer.

## Fiche Play Store (à copier dans Play Console)
- **Nom** : Météo Marine Tunisie
- **Description courte** (80 caractères max.) :
  Vent, vagues, courants et marée sur toutes les côtes tunisiennes et au large.
- **Description complète** :
  Météo Marine Tunisie affiche sur une carte les prévisions marines pour toutes les côtes tunisiennes et la
  haute mer, jusqu'à l'Italie et Malte.

  • Vent et rafales (ICON-EU les premiers jours, puis GFS), en nœuds, avec barbules et couleurs par force
  • Vagues : hauteur, période et direction
  • Courants de surface et marée (Copernicus Marine Service)
  • Pluie et nuages
  • Prévisions jusqu'à 16 jours, au pas d'1 h ou de 3 h
  • Fiche détaillée en touchant la carte : vent, vagues, courant, marée, soleil, lune
  • Prévisions gardées sur le téléphone : consultables en mer, sans réseau
  • Positions AIS des navires

  L'application fonctionne avec un code d'activation fourni par A.C.I.S Marine.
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

## À décider (utilisateur)
1. **Accès des testeurs de Google** : un code est lié à UN téléphone ; celui du testeur de Google est inconnu
   d'avance. Proposition : un **mode démonstration** dans la version Play (sans code : 24 premières heures,
   vent seulement), qui sert aussi aux 12 testeurs. Sinon, risque de refus « impossible d'accéder à l'appli ».
2. **Mise en ligne de la politique de confidentialité** : par exemple GitHub Pages
   (`https://acis2025.github.io/meteo-courants/confidentialite.html`) ou le site d'A.C.I.S s'il existe.
3. **Les 12 testeurs** : 12 adresses Gmail (clients, proches) qui s'inscrivent au test fermé et gardent l'appli
   installée 14 jours de suite.
