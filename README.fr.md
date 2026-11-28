# ⚽ Visual ESMS – Portail Web Professionnel pour Ligues ESMS

[![Español](docs/badges/lang-es.svg)](README.md) [![English](docs/badges/lang-en.svg)](README.en.md) [![Français](docs/badges/lang-fr-active.svg)](README.fr.md)

[![CI](https://github.com/ddomene/visual-esms/actions/workflows/ci.yml/badge.svg)](https://github.com/ddomene/visual-esms/actions/workflows/ci.yml)
[![Licence : MIT](https://img.shields.io/badge/Licence-MIT-blue?style=flat-square)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white&style=flat-square)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.x-000000?logo=flask&logoColor=white&style=flat-square)](https://flask.palletsprojects.com/)
[![Format](https://img.shields.io/badge/ESMS%20%2F%20ESMS%2B-.txt%20Natif-0ea5e9?style=flat-square)](#-formats-esms-compatibles)
[![Ressources](https://img.shields.io/badge/Ressources-32%20%C3%89cussons%20%2B%2032%20Maillots-10b981?style=flat-square)](#3-gestion-visuelle-des-clubs-écussons-et-maillots)
[![Démarrage](https://img.shields.io/badge/D%C3%A9marrage-%C3%80%20Blanc%20%2B%20D%C3%A9mo%201--Clic-f59e0b?style=flat-square)](#2-démarrage-à-blanc-et-démo-fictive-en-1-clic)

**Visual ESMS** est un **portail web professionnel et centre d'analytique** conçu pour les communautés et ligues jouant avec **ESMS / ESMS+** (*Electronic Soccer Management Simulator*).

> **Important — Ce que Visual ESMS EST et ce qu'il N'EST PAS :**  
> **Visual ESMS ne simule pas les matchs officiels et ne remplace pas les binaires ESMS (`esms`, `updtr`, `rerater`).** Votre ligue continue d'exécuter ses journées avec le moteur ESMS habituel ; Visual ESMS lit les fichiers `.txt` générés par votre ligue (effectifs, feuilles de match, résumés de journée, budgets et transferts) et les transforme automatiquement en un site web moderne offrant classements, tableaux de coupe, visionneuse de match interactive, multiplex de journée sans spoilers, presse sportive, scouting, contrôle financier, archives multisaisons et panneau d'administration.

Le dépôt est livré **100 % à blanc** (aucune donnée ni image de ligue réelle), avec **nom de ligue personnalisable en direct depuis `/admin`** et une **démo fictive optionnelle en 1 clic** (8 clubs fictifs, 1 Championnat + 1 Coupe) pour découvrir toute l'interface instantanément.

<p align="center">
  <img src="docs/screenshots/01-portal-inicio.png" alt="Portail principal de Visual ESMS en mode démo fictive" width="100%">
  <br>
  <sub><em>Vue principale de Visual ESMS exécutant la Démo Fictive intégrée (8 clubs dotés d'écussons fictifs et 2 compétitions actives).</em></sub>
</p>

---

## 🗺️ Feuille de Route (Prochaines Versions)

| Version | Axe Principal | Statut |
| :--- | :--- | :--- |
| **v1.0** | Portail web complet pour ligues ESMS, identité personnalisable dans `/admin`, démarrage à blanc + démo fictive, gestionnaire de clubs/écussons/maillots, liens externes configurables et CI | ![Publié](https://img.shields.io/badge/Publi%C3%A9-10b981?style=flat-square) |
| **v1.1** | Modularisation progressive de `app.py` en Flask Blueprints et protection CSRF native sur les formulaires d'administration | ![Prochaine](https://img.shields.io/badge/Prochaine%20Version-0ea5e9?style=flat-square) |
| **v1.2** | Conteneur Docker prêt pour la production (`Dockerfile` + `docker-compose.yml`) et exportation graphique PNG des classements et résumés pour forums | ![Planifié](https://img.shields.io/badge/Planifi%C3%A9-f59e0b?style=flat-square) |
| **v1.3** | Webhooks optionnels pour Discord / Telegram lors de la publication de nouvelles journées, chroniques de presse ou feuilles de match | ![Planifié](https://img.shields.io/badge/Planifi%C3%A9-f59e0b?style=flat-square) |
| **v2.0** | Interface multilingue (`ES`/`EN`/`FR`), thèmes visuels personnalisables et profils d'accès pour managers | ![Futur](https://img.shields.io/badge/Futur-64748b?style=flat-square) |

---

## 🎯 Point de Départ

Toute communauté jouant depuis des années à une ligue **ESMS** connaît aussi bien ses qualités que ses limites lorsqu'il s'agit de présenter la compétition aux managers :

- **Des blocs de texte brut difficiles à parcourir** : lire de longues feuilles de match ESMS+, inspecter des effectifs de 27 colonnes, repérer les joueurs proches d'une montée de note (`ABs → 1000`) ou croiser les buteurs entre Championnat et Coupes oblige à parcourir des dizaines de sujets sur le forum ou à tenir des tableurs parallèles. **Visual ESMS** lit directement vos fichiers `.txt` et génère à la volée vues interactives, fiches club et joueur, classements globaux et unes de presse.
- **Des journées sans suspense visuel ni format multimédia** : publier tous les scores d'un coup dans un message brise la tension de la journée. Grâce au **Multiplex En Direct** (*Carrusel Multigol*), les managers peuvent revivre minute par minute une journée déjà jouée sur ESMS en voyant les buts tomber simultanément dans tous les stades et le classement évoluer en temps réel, sans spoilers.
- **Des données éparpillées entre effectifs, comptes-rendus et budgets** : suivre les salaires, primes d'objectifs, cycles de cartons, transferts, historiques de managers et palmarès d'une saison à l'autre demande souvent plusieurs outils. Ici, tout cohabite dans un portail web multisaisons unique qui respecte à 100 % les fichiers `.txt` standard d'ESMS.
- **Des portails rigides liés à une seule ligue** : au lieu d'être figé sur les clubs, liens ou la marque d'une communauté précise, **Visual ESMS** démarre vierge et permet de configurer depuis le panneau d'administration le **nom de votre ligue**, vos **clubs et effectifs `.txt`**, **écussons**, **maillots** et **liens externes** (Foroactivo, Dropbox, Gesliga) sans toucher au code.

| Domaine | Ligue ESMS Classique (Forum + `.txt`) | Avec Visual ESMS |
| :--- | :--- | :--- |
| **Classements et Coupes** | Tableaux et tirages collés à la main | **Hub de Compétitions dynamique** avec classements, zones, séries, tableaux KO et stats cumulées |
| **Feuilles de Match ESMS** | Texte brut à chasse fixe | **Visionneuse Broadcast** : compositions avec maillots, chronologie interactive, `xG` estimé et *box score* |
| **Suivi de Journée** | Résultats statiques dans un sujet | **Multiplex En Direct** minute par minute avec ambiance audio et classement virtuel en temps réel |
| **Effectifs et Scouting** | Fichiers `.txt` isolés par club | **Recherche Globale**, **Comparateur face-à-face**, **Scouting / Radars**, **Formation (`ABs`)** et **Planification** |
| **Économie et Marché** | Sujets de budgets et feuilles Excel | **Fair-Play Financier**, bilans par club, masse salariale, barèmes de primes et registre des transferts |
| **Médias et Histoire** | Résumés manuels et archives dispersées | **Presse automatique**, **Temple de la Renommée**, **Records**, **Trophées**, **Managers** et **Archives Multisaisons** |
| **Administration et Marque** | Modifications de code et chemins fixes | **Panneau `/admin`** : nom de ligue modifiable, gestion clubs/maillots, liens manuels et synchro ZIP |

---

## 🧩 Modules Inclus

| Module | Capacités Clés |
| :--- | :--- |
| 🏆 **Hub de Compétitions** (`/competiciones`) | ![Compétitions](https://img.shields.io/badge/Ligues%2C%20Coupes%2C%20Tableaux%20KO%2C%20Stats%20et%20Tournois%20Custom-10b981?style=flat-square) |
| 📺 **Visionneuse d'Actes ESMS** (`/reporte/...`) | ![Actes](https://img.shields.io/badge/Score%2C%20compos%20avec%20maillots%2C%20timeline%2C%20xG%20d%C3%A9riv%C3%A9%20et%20box%20score-0ea5e9?style=flat-square) |
| 📻 **Multiplex En Direct** (`/carrusel-en-vivo`) | ![Multiplex](https://img.shields.io/badge/Lecture%20simultan%C3%A9e%20des%20actes%20ESMS%20avec%20chrono%2C%20audio%20et%20tableau%20live-e11d48?style=flat-square) |
| 📰 **Presse Sportive** (`/prensa`) | ![Presse](https://img.shields.io/badge/Unes%2C%20titres%2C%20chroniques%20et%20r%C3%A9sum%C3%A9s%20g%C3%A9n%C3%A9r%C3%A9s%20depuis%20les%20actes-0284c7?style=flat-square) |
| 📊 **Calculateurs Prédictifs** (`/calculadora-liga`, `/simulador`) | ![Prédictif](https://img.shields.io/badge/Projecteur%20Run--In%20What--If%20et%20calculateur%20de%20probabilit%C3%A9s%20d'avant--match-7c3aed?style=flat-square) |
| 👥 **Clubs, Effectifs et Recherche** (`/equipo/<cod>`, `/buscador`, `/comparador`) | ![Clubs](https://img.shields.io/badge/Fiches%20club%20et%20joueur%2C%20filtres%20crois%C3%A9s%20et%20comparateur%20face--%C3%A0--face-64748b?style=flat-square) |
| 🔭 **Scouting, TransferLab et Marché** (`/scouting`, `/transferlab`, `/mercado`) | ![Scouting](https://img.shields.io/badge/Radars%2C%20profils%20similaires%2C%20valorisation%20d'%C3%A9changes%20et%20historique%20mercato-0ea5e9?style=flat-square) |
| ⚖️ **Fair-Play et Budgets** (`/fair-play`, `/presupuesto/<cod>`) | ![Finances](https://img.shields.io/badge/Audit%20salarial%2C%20soldes%20bancaires%2C%20primes%20par%20rang%20et%20note%20FFP-10b981?style=flat-square) |
| 🌱 **Formation, Retraites et Managers** (`/desarrollo`, `/retiradas`, `/managers`) | ![Formation](https://img.shields.io/badge/Progression%20des%20ABs%2C%20p%C3%A9pites%20U--23%2C%20alertes%20retraite%20et%20classement%20managers-f59e0b?style=flat-square) |
| 🏛️ **Temple de la Renommée et Prix** (`/records`, `/premios`, `/palmares`, `/ascensos`) | ![Histoire](https://img.shields.io/badge/Records%20historiques%2C%20vitrine%20de%20troph%C3%A9es%2C%20gala%20et%20palmar%C3%A8s-d97706?style=flat-square) |
| 📋 **Compositions et Sélections** (`/alineaciones`, `/convocatoria`) | ![Tactique](https://img.shields.io/badge/Assistant%20de%20compositions%20et%20export%20.txt%20de%20s%C3%A9lections%20nationales-0284c7?style=flat-square) |
| 🎨 **Admin · Identité et Démo** (`/admin`) | ![Admin Marque](https://img.shields.io/badge/Nom%20de%20ligue%20dynamique%2C%20D%C3%A9mo%20Fictive%201--clic%20et%20multisaisons-7c3aed?style=flat-square) |
| 🛡️ **Admin · Clubs, Écussons et Maillots** (`/admin/equipos`, `/admin/camisetas`) | ![Admin Assets](https://img.shields.io/badge/Import%20.txt%2C%2032%20%C3%A9cussons%20fictifs%2C%2032%20maillots%20g%C3%A9n%C3%A9riques%20et%20envoi%201%20%C3%A0%201%20%2F%20ZIP-ec4899?style=flat-square) |
| 🔗 **Admin · Liens et Synchronisation** (`/admin/enlaces`, `/admin/competiciones`) | ![Admin Sync](https://img.shields.io/badge/Foroactivo%2FDropbox%2FGesliga%20manuel%2C%20gestion%20tournois%20et%20archives%20ZIP-f59e0b?style=flat-square) |

### Détail de chaque bloc

- 🏆 **Hub de Compétitions (`/competiciones`)** : entièrement dynamique. Démarre vide (`0` compétition) et n'affiche que les ligues et coupes configurées dans `/admin/competiciones` ou chargées via des actes ESMS (ou le Championnat + la Coupe de test en mode démo). Chaque compétition pointe vers son classement, ses journées, ses tableaux KO et ses classements statistiques.
- 📺 **Visionneuse d'Actes ESMS (`/reporte/<comp>/<ronda>/<partido>`)** : interprète automatiquement les feuilles de match `.txt` générées par votre moteur ESMS/ESMS+ et les présente avec tableau d'affichage, écussons, maillots domicile/extérieur, titulaires et remplaçants, chronologie filtrable des événements, `xG` estimé à partir des actions du match et statistiques individuelles complètes.
- 📻 **Multiplex En Direct (`/carrusel-en-vivo`)** : rejoue en parallèle tous les matchs d'une journée déjà disputée sur ESMS de la minute `0'` à `90'+` (vitesse `1x`, `2x`, `5x` ou `10x`), en mettant à jour instantanément le classement virtuel à chaque but avec des effets sonores de stade libres de droits (`static/audio/events/`).
- 📰 **Presse Sportive (`/prensa`)** : analyse résultats, séries, larges victoires, MVP et surprises des matchs joués pour composer des unes de journal, des articles par rencontre et des synthèses périodiques.
- 📊 **Calculateurs Prédictifs (`/calculadora-liga`, `/simulador`)** : outils statistiques d'analyse d'avant-journée (ils ne modifient ni ne simulent aucun match officiel). Ils permettent de tester des scénarios *What-If* sur le classement final ou d'estimer les probabilités d'une affiche à partir des effectifs `.txt`.
- 👥 **Annuaire des Clubs, Effectifs, Recherche et Comparateur** : pages dédiées par club (`/equipo/<cod>`) et par joueur (`/jugador/...`), recherche globale avec palette Spotlight (`Ctrl+K`) et comparateur face-à-face entre deux clubs ou jusqu'à trois joueurs.
- 🔭 **Scouting, TransferLab et Marché** : graphiques radar d'attributs, recherche de profils similaires, calculateur d'évaluation d'échanges et suivi historique du mercato (`traspasos.txt`).
- ⚖️ **Fair-Play Financier (`/fair-play`) et Budgets (`/presupuesto/<cod>`)** : calcule la masse salariale de chaque club d'après `salarios.txt`, les mouvements bancaires de `presupuestos/<cod>.txt` et les primes d'objectifs (`*_patro.txt`) pour auditer la santé financière de la ligue.
- 🌱 **Formation & Développement (`/desarrollo`), Retraites (`/retiradas`) et Managers (`/managers`)** : suit les `ABs` (`KAb`, `TAb`, `PAb`, `SAb`) pour détecter les progressions imminentes vers `1000`, repère les pépites U-23, signale les joueurs en âge de retraite et compile les bilans et styles tactiques des entraîneurs.
- 🏛️ **Temple de la Renommée (`/records`), Trophées (`/premios`) et Palmarès (`/palmares`)** : extrait des archives historiques les plus grands scores, séries, quadruplés, clean sheets et titres cumulés saison après saison.
- 📋 **Assistant de Compositions (`/alineaciones`) et Sélections Nationales (`/convocatoria`)** : outils pratiques pour managers permettant d'étudier un onze avec les maillots du club ou de préparer des listes internationales jusqu'à 25 joueurs (3 gardiens max.) et de télécharger le fichier `.txt` remis à zéro prêt pour ESMS.

---

## 🖼️ Visite Visuelle du Portail

Toutes les captures ci-dessous présentent **Visual ESMS** exécutant la **Démo Fictive intégrée** (clubs fictifs, écussons fictifs et maillots génériques, sans aucune donnée ni image de ligue réelle).

### 📺 Visionneuse d'Actes ESMS et Multiplex En Direct

Chaque feuille de match `.txt` produite par votre ligue ESMS devient un centre de match interactif avec écussons, maillots domicile/extérieur, chronique automatique et MVP ; et chaque journée peut être revécue minute par minute dans le **Multiplex En Direct** avec classement virtuel et alertes de but :

![Visionneuse de feuille de match ESMS dans Visual ESMS](docs/screenshots/05-visor-acta-partido.png)
<sub><em>Centre de match (`/reporte/...`) : score, écussons fictifs, maillots génériques domicile/extérieur, chronique officielle générée depuis l'acte et MVP.</em></sub>

![Multiplex En Direct avec 4 stades simultanés et classement en temps réel](docs/screenshots/06-carrusel-multigol.png)
<sub><em>Multiplex En Direct (`/carrusel-en-vivo`) : connexion simultanée sur tous les stades de la journée, fil d'événements, alertes de but et classement mis à jour en temps réel.</em></sub>

### 🏆 Hub Dynamique de Compétitions, Classement et Presse

![Tableau de classement officiel et leaders statistiques](docs/screenshots/04-clasificacion-liga.png)
<sub><em>Classement officiel du Championnat (`/primera`) : tableau complet avec écussons, zones sportives, série des 5 derniers matchs et classement des buteurs/passeurs/MVP.</em></sub>

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/03-hub-competiciones.png" alt="Hub dynamique de compétitions en mode démo">
      <br>
      <sub><strong>Hub de Compétitions (<code>/competiciones</code>)</strong> — Dynamique par saison : démarre vide (0 tournoi) et affiche uniquement <em>Primera División (Demo)</em> et <em>Copa Demo</em> en mode démo.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/07-prensa-deportiva.png" alt="Une du Journal Sportif Visual ESMS">
      <br>
      <sub><strong>Journal Sportif (<code>/prensa</code>)</strong> — Unes, titres, joueur MVP mis en avant et fiche technique générés automatiquement à partir des actes ESMS de la journée.</sub>
    </td>
  </tr>
</table>

### 👥 Effectifs ESMS et Audit de Fair-Play Financier

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/08-ficha-club-plantilla.png" alt="Fiche club et radiographie d'effectif ESMS">
      <br>
      <sub><strong>Fiche Club (<code>/equipo/&lt;cod&gt;</code>)</strong> — Potentiel total, Top 16 officiel, masse salariale, joueur vedette, répartition par ligne et effectif complet lu depuis le <code>.txt</code>.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/09-fair-play-financiero.png" alt="Audit de Fair-Play Financier">
      <br>
      <sub><strong>Fair-Play Financier (<code>/fair-play</code>)</strong> — Trésorerie disponible, masse salariale engagée, solde prévisionnel, ratio FFP et note de solvabilité par club.</sub>
    </td>
  </tr>
</table>

---

## ✨ Piliers de la Version Publique

### 1. Identité 100 % Personnalisable depuis `/admin`

Depuis le panneau **Nom et Identité de votre Ligue** dans `/admin`, vous pouvez remplacer à tout moment le nom par défaut (**Visual ESMS**) par le nom officiel de votre ligue, ainsi que son sous-titre et son pied de page. La configuration est enregistrée dans `data/site_config.json` et s'applique immédiatement sur tout le site (barre de navigation, titres, connexion, presse, feuilles de match et exports).

![Panneau de personnalisation de marque et contrôle de la Démo Fictive dans /admin](docs/screenshots/10-admin-marca-y-demo.png)

### 2. Démarrage à Blanc et Démo Fictive en 1 Clic

Le dépôt est livré **sans aucune donnée réelle** (`0` club, `0` compétition, aucune photo de joueur ni lien privé). Si vous souhaitez explorer l'ensemble du portail avant d'importer les fichiers de votre ligue, vous pouvez activer ou réinitialiser la **Démo Fictive** depuis `/admin`, la bannière d'accueil ou en ligne de commande :

![Écran d'accueil vierge en mode à blanc de Visual ESMS](docs/screenshots/02-modo-en-blanco.png)

```bash
# Charger la démo fictive (8 clubs fictifs, 4 journées de Championnat + Coupe complète)
python scripts/demo_manager.py --load

# Vérifier l'état actuel (EN BLANCO / DEMO ACTIVA / CON DATOS)
python scripts/demo_manager.py --status

# Vider toutes les données et revenir à l'état à blanc
python scripts/demo_manager.py --reset
```

La démo génère des fichiers `.txt` synthétiques au format ESMS valide pour **8 clubs fictifs** (avec écussons fictifs et maillots génériques), **4 journées de Championnat** (`Primera División (Demo)`) et **1 Coupe à élimination directe** (`Copa Demo`, Quarts → Demies → Finale), ainsi que budgets, calendrier et transferts. En mode démo, le Hub de Compétitions n'affiche que ces 2 tournois.

### 3. Gestion Visuelle des Clubs, Écussons et Maillots

- **Création de clubs et écussons (`/admin/equipos`)** : enregistrez chaque club en important son effectif `.txt` ESMS (avec aperçu instantané des joueurs), en choisissant parmi les **32 écussons fictifs inclus** (`static/escudos_ficticios/`), en téléversant votre propre image ou en recherchant des écussons en ligne (TheSportsDB / Wikimedia Commons).
- **Gestionnaire de Maillots (`/admin/camisetas`)** :
  - **Envoi 1 à 1** : choisissez un club et une tenue (`1` Domicile, `2` Extérieur ou `3` Troisième) puis importez un PNG/JPG/WEBP ; l'image est normalisée en `256×256` RGBA au format court standard `static/camisetas/<cod><slot>.png`.
  - **Importation par ZIP avec affectation par club** : envoyez une archive `.zip` d'images, prévisualisez les miniatures avec suggestion automatique d'après le code court (ex. `aur1.png`, `sol2.png`) et attribuez manuellement le club et la tenue avant l'enregistrement.
  - **32 maillots génériques inclus** (`static/camisetas_genericas/`) : **16 domicile + 16 extérieur** prêts à être assignés en un clic.
- **Portraits de joueurs (optionnel en local)** : `static/jugadores/` est livré sans photos réelles (uniquement l'avatar neutre `default.png`) et ignoré par Git. Chaque communauté peut ajouter des photos en local ou utiliser `/admin/caras/inspector` et `scripts/descargar_caras.py`.

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/12-admin-equipos-escudos.png" alt="Panneau de gestion des clubs et écussons">
      <br>
      <sub><strong>Clubs et Écussons (<code>/admin/equipos</code>)</strong> — Ajout par <code>.txt</code>, 32 écussons fictifs et recherche d'écussons en ligne.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/11-admin-camisetas.png" alt="Gestionnaire de maillots avec 32 modèles génériques et import ZIP">
      <br>
      <sub><strong>Gestionnaire de Maillots (<code>/admin/camisetas</code>)</strong> — Envoi 1 à 1, import ZIP avec attribution par club et 32 maillots génériques (16 D + 16 E).</sub>
    </td>
  </tr>
</table>

### 4. Synchronisation Externe Configurable et Archives ZIP

- **Liens Externes (`/admin/enlaces`)** : si votre ligue utilise un forum (ex. Foroactivo), des liens Dropbox pour les effectifs `.txt` ou des calendriers Gesliga, vous pouvez renseigner toutes les URL manuellement depuis le panneau d'administration. Elles sont sauvegardées dans `data/forum_sources.json` (ignoré par Git ; modèle dans `config/forum_sources.example.json`).
- **Import / Export ZIP (`/admin`)** : importez les `.txt` de chaque journée dans un `.zip` ou transférez d'un bloc les dossiers `competiciones/`, `presupuestos/` et `calendario.json` entre votre PC local et un serveur web sans accès sortant au forum.

![Panneau de configuration manuelle des sources externes (Foroactivo, Dropbox, Gesliga)](docs/screenshots/13-admin-enlaces-externos.png)

---

## 📄 Formats ESMS Compatibles

Visual ESMS lit directement les fichiers générés par votre ligue ESMS sans nécessiter de base de données externe pour les données sportives :

#### 1. Effectif de Club (`competiciones/Liga/<Journée>/<cod>.txt`)
```plaintext
Name         Age Nat St Tk Ps Sh Ag KAb TAb PAb SAb Gam Sub  Min Mom Sav Con Ktk Kps Sht Gls Ass  DP Inj Sus Fit
----------------------------------------------------------------------------------------------------------------
A_Valverde    26 esp 11  1  1  1 20 510 300 300 300   4   0  360   0  14   3   0   0   0   0   0   0   0   0 100
M_Ortega      24 arg  1 11  5  2 22 300 480 410 320   4   0  360   0   0   0   7   2   1   0   0   4   0   0  98
R_Santana     23 bra  1  1  6 12 20 300 300 440 690   4   0  344   2   0   0   0   4  13   4   1   0   0   0  96
```

#### 2. Résumé de Journée (`competiciones/Primera/J1/J1.txt`) et Actes (`<dom>_<ext>.txt`)
```plaintext
--------------------------------------------------------------------------------------------
Atlético Aurora 2 - 1 Ferroviario CF
                             R_Santana (24,71)       J_Pardo (53)

R_Santana (Atlético Aurora) (man of the match)
HT: 1-0
```

#### 3. Budget de Club (`presupuestos/<cod>.txt`)
```plaintext
Concepto|Cantidad
Presupuesto Inicial|64.5
Patrocinador Principal|12.5
Derechos TV Temporada 1|8.0
Mantenimiento Estadio|-4.5
```

---

## 🔧 Prérequis

1. 🐍 **Python 3.10 ou supérieur** ([python.org](https://www.python.org/downloads/) — cochez *« Add Python to PATH »* sous Windows).
2. Un navigateur web moderne (Chrome, Edge, Firefox ou Safari).

---

## 🚀 Démarrage Rapide en Local (1-Clic sous Windows)

1. Clonez ou téléchargez le dépôt :
   ```powershell
   git clone https://github.com/ddomene/visual-esms.git
   cd visual-esms
   ```
2. *(Optionnel en local / recommandé sur serveur)* Copiez `.env.example` vers `.env` si vous préférez configurer les identifiants via variables d'environnement.
3. Double-cliquez sur **`start_local.bat`** ou exécutez dans PowerShell :
   ```powershell
   .\start_local.ps1
   ```

Le lanceur (`start_local.bat` / `start_local.ps1` + `run_local.py`) automatise toute la mise en route, y compris pour les utilisateurs non techniques :
- Vérifie la présence de Python 3.10+ et crée automatiquement un environnement virtuel isolé `.venv` au premier démarrage.
- **Contrôle si toutes les bibliothèques requises de `requirements.txt` sont installées** et, le cas échéant, les télécharge et les installe automatiquement avant de lancer le serveur.
- Sélectionne un port libre à partir de `5000`, active le rechargement à chaud (Jinja + Python + CSS/JS) et ouvre le portail dans le navigateur.

Options en ligne de commande :
```bash
python run_local.py --check-deps               # Valider/installer uniquement les dépendances requises
python run_local.py --port 8080 --no-browser   # Changer de port sans ouvrir le navigateur
python run_local.py --host 0.0.0.0 --no-reload # Exposer sur le réseau local sans auto-reload
```

> **Inscription unique du compte administrateur (`/admin/setup`) :** lors de votre premier accès au Panneau d'Administration (`/admin`), si aucun compte n'est encore configuré (ni dans `.env` ni enregistré sur disque), Visual ESMS vous redirige automatiquement vers un **formulaire d'inscription initiale** pour créer votre identifiant et mot de passe administrateur (stocké chiffré par hachage sécurisé dans `data/admin_credentials.json`, ignoré par Git). **Dès que le compte existe, ce formulaire est verrouillé définitivement et renvoie une erreur `404`** à toute tentative ultérieure. En déploiement serveur, vous pouvez également définir `ADMIN_USERNAME` et `ADMIN_PASSWORD_HASH` via variables d'environnement (`.env`).

---

## 🛠️ Installation Manuelle et Déploiement en Production

### 1. Installation Manuelle (Linux / macOS / Windows)

```bash
git clone https://github.com/ddomene/visual-esms.git
cd visual-esms

python -m venv .venv
# Linux / macOS :
source .venv/bin/activate
# Windows (PowerShell) :
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
cp .env.example .env
python run_local.py
```

### 2. Déploiement en Production (WSGI + HTTPS)

Générez vos secrets et le hash de votre mot de passe administrateur :

```bash
python -c "import secrets; print('SECRET_KEY=' + secrets.token_hex(32))"
python -c "import secrets; print('ANALYTICS_SALT=' + secrets.token_hex(16))"
python -c "from werkzeug.security import generate_password_hash; print('ADMIN_PASSWORD_HASH=' + generate_password_hash('votre_mot_de_passe_fort'))"
```

Configurez votre fichier `.env` :

```env
ESMS_DEV_MODE=0
SECRET_KEY=<cle-hex-64-caracteres>
ANALYTICS_SALT=<salt-hex-32-caracteres>
ADMIN_USERNAME=votre_admin
ADMIN_PASSWORD_HASH=<hash-werkzeug>
SESSION_COOKIE_SECURE=1
MAX_UPLOAD_MB=32
```

Exécutez avec un serveur WSGI derrière un proxy inverse HTTPS (Nginx / Caddy) :

```bash
# Linux / macOS (Gunicorn)
pip install gunicorn
gunicorn -w 2 -b 0.0.0.0:8000 app:app

# Windows (Waitress)
pip install waitress
waitress-serve --host=127.0.0.1 --port=8000 app:app
```

---

## 🏗️ Structure du Projet

```plaintext
visual-esms/
├── app.py                              # Serveur Flask : vues publiques, API REST et panneau admin
├── run_local.py                        # Lanceur local avec vérification auto des dépendances, port et hot-reload
├── start_local.bat / start_local.ps1   # Lanceurs 1-clic Windows avec installation automatique
├── requirements.txt                    # Dépendances d'exécution
├── requirements-dev.txt                # Dépendances de tests et linting (pytest, ruff)
├── pyproject.toml                      # Configuration pytest et ruff
├── .env.example                        # Modèle documenté de variables d'environnement
├── LICENSE / SECURITY.md / CONTRIBUTING.md
├── README.md / README.en.md / README.fr.md
│
├── .github/
│   ├── workflows/ci.yml                # CI GitHub Actions (Python 3.10 et 3.12 : ruff + pytest)
│   ├── PULL_REQUEST_TEMPLATE.md
│   └── ISSUE_TEMPLATE/
├── config/
│   └── forum_sources.example.json      # Modèle pour configurer Foroactivo / Dropbox / Gesliga
├── docs/
│   ├── badges/                         # Badges SVG avec drapeaux pour le sélecteur de langue
│   └── screenshots/                    # Captures officielles de l'interface pour les README
├── core/                               # Services modulaires (Python 3.10+)
│   ├── admin_auth_service.py           # Inscription admin unique (verrouillage 404) et authentification
│   ├── security_utils.py               # Protections Path Traversal, SSRF et Open Redirect
│   ├── site_config_service.py          # Marque dynamique et chargement sécurisé de .env
│   ├── demo_service.py                 # Générateur de Démo Fictive (Championnat + Coupe) et remise à blanc
│   ├── kit_service.py                  # 32 maillots génériques et importateur 1 à 1 / ZIP
│   ├── shield_generator.py             # 32 écussons fictifs générés avec Pillow
│   ├── team_service.py                 # Création de clubs (.txt), recherche d'écussons en ligne et annuaire
│   ├── competition_service.py          # Hub dynamique de compétitions, modèles et tableaux
│   ├── forum_service.py                # Synchronisation optionnelle configurable forum & Dropbox
│   ├── season_service.py               # Gestion multisaisons et palmarès
│   ├── parser/ & parser_reporte/       # Parseurs des fichiers et feuilles de match ESMS
│   └── ...                             # Multiplex, presse, scouting, Fair-Play, records, etc.
├── data/
│   ├── site_config.json                # Identité du portail (modifiable dans /admin)
│   ├── equipos_custom.json             # Clubs actifs
│   ├── competition_templates.json      # Modèles réutilisables de formats de tournois
│   └── caras_aprobadas.json            # Validation QA des portraits locaux
├── scripts/
│   ├── demo_manager.py                 # CLI pour charger (--load), consulter (--status) ou vider (--reset) la démo
│   └── descargar_caras.py              # CLI optionnelle pour télécharger des portraits en local
├── static/
│   ├── escudos/default.png             # Écusson par défaut (écussons téléversés ignorés par Git)
│   ├── escudos_ficticios/              # 32 écussons fictifs inclus
│   ├── camisetas_genericas/            # 32 maillots génériques inclus (16 domicile + 16 extérieur)
│   ├── audio/events/                   # Effets sonores libres de droits pour le multiplex
│   ├── trofeos/ & posicion/            # Iconographie des trophées et postes
│   ├── css/ & *.js                     # Feuilles de style et scripts du portail
│   ├── jugadores/default.png           # Silhouette neutre par défaut (photos locales ignorées par Git)
│   └── camisetas/                      # Dossier vide par défaut et ignoré par Git
├── templates/                          # Gabarits Jinja2 du portail public et de l'administration
├── competiciones/ & presupuestos/      # Dossiers de données ESMS (vides par défaut)
└── tests/
    └── test_visual_esms.py             # Suite de tests automatisés pytest
```

### Routes et Endpoints Principaux

| Groupe | Routes Clés |
| :--- | :--- |
| **Portail et Compétitions** | `/`, `/inicio`, `/competiciones`, `/primera`, `/segunda`, `/coparey`, `/federacion`, `/regional`, `/supercopa`, `/competicion/<slug>` |
| **Actes, Multiplex et Presse** | `/reporte/<comp>/<ronda>/<partido>`, `/carrusel-en-vivo`, `/prensa`, `/calendario` |
| **Effectifs, Scouting et Analyse** | `/equipo/<cod>`, `/buscador`, `/comparador`, `/scouting`, `/transferlab`, `/calculadora-liga`, `/simulador`, `/alineaciones` |
| **Finances, Histoire et Sélections** | `/presupuesto/<cod>`, `/fair-play`, `/mercado`, `/desarrollo`, `/retiradas`, `/managers`, `/records`, `/premios`, `/palmares`, `/convocatoria` |
| **Panneau d'Administration** | `/admin`, `/admin/setup` *(unique)*, `/admin/equipos`, `/admin/camisetas`, `/admin/enlaces`, `/admin/competiciones`, `/admin/calendario`, `/admin/sorteo-copas`, `/admin/caras/inspector` |
| **API de Gestion (`@admin_required`)** | `POST /api/admin/site-config`, `POST /api/admin/demo/cargar`, `POST /api/admin/demo/restablecer`, `POST /api/admin/camisetas/subir`, `POST /api/admin/camisetas/zip-aplicar`, `GET/POST /api/admin/forum-sources` |

---

## 🧪 Tests et Qualité de Code

```bash
pip install -r requirements-dev.txt

# Analyse statique (Ruff)
ruff check .

# Suite complète de tests (sécurité, verrouillage 404 admin, marque, mode blanc, maillots, liens et démo)
pytest -v
```

---

## 🔐 Sécurité Intégrée

- **Inscription unique et verrouillage `404`** : sur une installation vierge sans compte administrateur, le premier accès à `/admin` ouvre le formulaire d'inscription unique (`/admin/setup`), enregistre le mot de passe haché (Werkzeug) dans `data/admin_credentials.json` (ignoré par Git) et verrouille définitivement la route en erreur `404` dès la création du compte.
- **Aucun identifiant ni secret dans le code** : `SECRET_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH` et `ANALYTICS_SALT` sont chargés par variables d'environnement (`.env` exclu de `.gitignore`).
- **Contrôle d'accès strict et en-têtes défensifs** : toutes les vues `/admin/*` et les endpoints d'écriture/rechargement imposent `@admin_required`, complétés par des protections anti-*Path Traversal*, *SSRF*, *Open Redirect* et les en-têtes HTTP de sécurité (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).
- **Cookies sécurisés et limites d'envoi** : `HttpOnly`, `SameSite=Lax`, indicateur `Secure` configurable pour HTTPS, limite `MAX_CONTENT_LENGTH` (32 Mo) et validation anti-*Zip Slip* et anti-*zip bomb* sur chaque importation `.zip`.
- **Isolement des données privées** : `data/admin_credentials.json`, `data/forum_sources.json`, `data/analytics.db` et les images ajoutées localement restent hors du contrôle de version.

Consultez [SECURITY.md](SECURITY.md) pour signaler une vulnérabilité et [CONTRIBUTING.md](CONTRIBUTING.md) si vous souhaitez contribuer.

---

## 📃 Licence

Ce projet est distribué sous licence **[MIT](LICENSE)**.  
Copyright © 2026 **ddomene**.
