# ⚽ Visual ESMS – Professional Web Portal for ESMS Leagues

[![Español](docs/badges/lang-es.svg)](README.md) [![English](docs/badges/lang-en-active.svg)](README.en.md) [![Français](docs/badges/lang-fr.svg)](README.fr.md)

[![CI](https://github.com/ddomene/visual-esms/actions/workflows/ci.yml/badge.svg)](https://github.com/ddomene/visual-esms/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue?style=flat-square)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white&style=flat-square)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.x-000000?logo=flask&logoColor=white&style=flat-square)](https://flask.palletsprojects.com/)
[![Format](https://img.shields.io/badge/ESMS%20%2F%20ESMS%2B-Native%20.txt-0ea5e9?style=flat-square)](#-supported-esms-formats)
[![Assets](https://img.shields.io/badge/Assets-32%20Crests%20%2B%2032%20Kits-10b981?style=flat-square)](#3-visual-management-of-clubs-crests-and-kits)
[![Start](https://img.shields.io/badge/Start-Blank%20State%20%2B%201--Click%20Demo-f59e0b?style=flat-square)](#2-blank-state-start-and-1-click-fictional-demo)

**Visual ESMS** is a **professional web portal and analytics hub** built for communities and leagues running on **ESMS / ESMS+** (*Electronic Soccer Management Simulator*).

> **Important — What Visual ESMS IS and IS NOT:**  
> **Visual ESMS does not simulate official matches and does not replace classic ESMS binaries (`esms`, `updtr`, `rerater`).** Your league keeps running matchdays with your existing ESMS engine; Visual ESMS reads the `.txt` files produced by your league (squad rosters, match reports, round summaries, budgets, and transfers) and automatically turns them into a modern web portal featuring standings, cup brackets, an interactive match viewer, a spoiler-free live matchday carousel, sports press, scouting, financial control, multi-season archives, and an admin panel.

The repository ships **100% blank** (no real-league data or copyrighted club/player imagery), with **live customizable league branding from `/admin`** and an optional **1-click fictional demo** (8 fictional clubs, 1 League + 1 Cup) so you can explore the full interface right away.

<p align="center">
  <img src="docs/screenshots/01-portal-inicio.png" alt="Visual ESMS main portal running in fictional demo mode" width="100%">
  <br>
  <sub><em>Main portal view of Visual ESMS running the built-in Fictional Demo (8 clubs with fictional crests and 2 active competitions).</em></sub>
</p>

---

## 🗺️ Roadmap (Upcoming Versions)

| Version | Main Focus | Status |
| :--- | :--- | :--- |
| **v1.0** | Full web portal for ESMS leagues, live branding customization in `/admin`, blank-state start + fictional demo, club/crest/kit manager, configurable external links, and CI | ![Released](https://img.shields.io/badge/Released-10b981?style=flat-square) |
| **v1.1** | Progressive modularization of `app.py` into Flask Blueprints and native CSRF protection on admin forms | ![Next](https://img.shields.io/badge/Next%20Release-0ea5e9?style=flat-square) |
| **v1.2** | Production-ready Docker container (`Dockerfile` + `docker-compose.yml`) and PNG graphic exports of standings and round summaries for forums | ![Planned](https://img.shields.io/badge/Planned-f59e0b?style=flat-square) |
| **v1.3** | Optional Discord / Telegram webhooks when publishing new matchdays, press chronicles, or match reports | ![Planned](https://img.shields.io/badge/Planned-f59e0b?style=flat-square) |
| **v2.0** | Multi-language UI support (`ES`/`EN`/`FR`), customizable visual themes, and manager user accounts | ![Future](https://img.shields.io/badge/Future-64748b?style=flat-square) |

---

## 🎯 Why Visual ESMS

Any community that has played an **ESMS** league for years knows both its strengths and its friction points when presenting the competition to managers:

- **Plain-text blocks that are tedious to browse**: reading long ESMS+ match reports, inspecting 27-column squad sheets, tracking players about to level up (`ABs → 1000`), or combining scorers across League and Cups forces everyone to dig through forum threads or maintain separate spreadsheets. **Visual ESMS** parses your `.txt` files directly and generates interactive views, club & player profiles, global rankings, and press front pages on the fly.
- **Matchdays without visual drama or broadcast feel**: pasting all scores at once in a forum thread kills the suspense. With the **Live Multi-Goal Carousel**, managers can replay an already-played ESMS matchday minute by minute, watching goals drop across every stadium simultaneously and the live table shift in real time — completely spoiler-free.
- **Data scattered across rosters, reports, and budgets**: tracking wages, objective bonuses, suspension cycles, transfers, manager history, and season-by-season trophies is usually split across disconnected tools. Here everything lives inside one unified, multi-season web portal that stays 100% compatible with standard ESMS `.txt` files.
- **Rigid portals hardwired to a single league**: instead of shipping coupled to one community's clubs, links, or branding, **Visual ESMS** starts completely clean and lets you configure your **league name**, **clubs and `.txt` rosters**, **crests**, **kits**, and **external links** (Foroactivo, Dropbox, Gesliga) straight from the admin panel with zero code edits.

| Area | Classic ESMS League (Forum + `.txt` Only) | With Visual ESMS |
| :--- | :--- | :--- |
| **Standings & Cups** | Tables and matchups pasted manually | **Dynamic Competition Hub** with tables, zones, form streaks, KO brackets, and cumulative stats |
| **ESMS Match Reports** | Monospaced plain text | **Broadcast Match Viewer**: lineups with kits, interactive timeline, derived `xG`, and box score |
| **Matchday Tracking** | Static scores in a single post | **Multi-Goal Carousel** minute by minute with stadium audio and live-updating standings |
| **Squads & Scouting** | Separate `.txt` files per club | **Global Search**, **Head-to-Head Comparator**, **Scouting / Radars**, **Youth (`ABs`)**, and **Planning** |
| **Finances & Transfers** | Budget threads and Excel sheets | **Financial Fair Play**, club balances, wage bill, prize tables, and transfer registry |
| **Media & History** | Manual write-ups and lost archives | **Automated Sports Press**, **Hall of Fame**, **Records**, **Awards**, **Managers**, and **Multi-Season Archive** |
| **Admin & Branding** | Code edits and fixed paths | **`/admin` Panel**: editable league name, team/kit manager, manual links, and ZIP sync |

---

## 🧩 Included Modules

| Module | Key Capabilities |
| :--- | :--- |
| 🏆 **Competition Hub** (`/competiciones`) | ![Competitions](https://img.shields.io/badge/Leagues%2C%20Cups%2C%20KO%20Brackets%2C%20Stats%20%26%20Custom%20Tournaments-10b981?style=flat-square) |
| 📺 **ESMS Match Viewer** (`/reporte/...`) | ![Reports](https://img.shields.io/badge/Scoreboard%2C%20lineups%20with%20kits%2C%20timeline%2C%20derived%20xG%20%26%20box%20score-0ea5e9?style=flat-square) |
| 📻 **Live Multi-Goal Carousel** (`/carrusel-en-vivo`) | ![Carousel](https://img.shields.io/badge/Simultaneous%20ESMS%20report%20replay%20with%20clock%2C%20audio%20%26%20live%20table-e11d48?style=flat-square) |
| 📰 **Sports Press** (`/prensa`) | ![Press](https://img.shields.io/badge/Front%20pages%2C%20headlines%2C%20match%20chronicles%20%26%20roundups%20from%20reports-0284c7?style=flat-square) |
| 📊 **Predictive Calculators** (`/calculadora-liga`, `/simulador`) | ![Predictive](https://img.shields.io/badge/What--If%20Run--In%20projector%20%26%20pre--match%20probability%20calculator-7c3aed?style=flat-square) |
| 👥 **Clubs, Squads & Search** (`/equipo/<cod>`, `/buscador`, `/comparador`) | ![Clubs](https://img.shields.io/badge/Club%20%26%20player%20profiles%2C%20cross%20filters%20%26%20head--to--head%20comparator-64748b?style=flat-square) |
| 🔭 **Scouting, TransferLab & Market** (`/scouting`, `/transferlab`, `/mercado`) | ![Scouting](https://img.shields.io/badge/Attribute%20radars%2C%20similar%20profiles%2C%20trade%20valuation%20%26%20transfer%20history-0ea5e9?style=flat-square) |
| ⚖️ **Financial Fair Play & Budgets** (`/fair-play`, `/presupuesto/<cod>`) | ![Finances](https://img.shields.io/badge/Wage%20audit%2C%20bank%20balances%2C%20tier%20bonuses%20%26%20FFP%20ratings-10b981?style=flat-square) |
| 🌱 **Youth, Retirements & Managers** (`/desarrollo`, `/retiradas`, `/managers`) | ![Development](https://img.shields.io/badge/ABs%20progression%2C%20U--23%20gems%2C%20retirement%20alerts%20%26%20manager%20rankings-f59e0b?style=flat-square) |
| 🏛️ **Hall of Fame & Awards** (`/records`, `/premios`, `/palmares`, `/ascensos`) | ![History](https://img.shields.io/badge/All--time%20records%2C%20trophy%20cabinet%2C%20awards%20gala%20%26%20honors%20roll-d97706?style=flat-square) |
| 📋 **Lineups & National Teams** (`/alineaciones`, `/convocatoria`) | ![Tactics](https://img.shields.io/badge/Lineup%20assistant%20%26%20national%20team%20.txt%20roster%20exporter-0284c7?style=flat-square) |
| 🎨 **Admin · Branding & Demo** (`/admin`) | ![Admin Brand](https://img.shields.io/badge/Dynamic%20league%20name%2C%201--click%20Fictional%20Demo%20%26%20multi--season-7c3aed?style=flat-square) |
| 🛡️ **Admin · Clubs, Crests & Kits** (`/admin/equipos`, `/admin/camisetas`) | ![Admin Assets](https://img.shields.io/badge/.txt%20onboarding%2C%2032%20fictional%20crests%2C%2032%20generic%20kits%20%26%201--by--1%20%2F%20ZIP-ec4899?style=flat-square) |
| 🔗 **Admin · Links & Data Sync** (`/admin/enlaces`, `/admin/competiciones`) | ![Admin Sync](https://img.shields.io/badge/Manual%20Foroactivo%2FDropbox%2FGesliga%2C%20tournament%20manager%20%26%20ZIP%20bundles-f59e0b?style=flat-square) |

### Module Breakdown

- 🏆 **Competition Hub (`/competiciones`)**: fully dynamic. Starts empty (`0` competitions) and only displays the leagues and cups you configure in `/admin/competiciones` or load via ESMS reports (or the sample League + Cup when demo mode is active). Every competition links to its standings, matchdays, KO brackets, and stat rankings.
- 📺 **ESMS Match Viewer (`/reporte/<comp>/<ronda>/<partido>`)**: automatically parses official `.txt` match reports generated by your ESMS/ESMS+ engine and presents them with a visual scoreboard, crests, home/away kits, starting XIs and benches, a filterable event timeline, `xG` derived from match actions, and complete player box scores.
- 📻 **Live Multi-Goal Carousel (`/carrusel-en-vivo`)**: replays every match of an already-played ESMS round in parallel from minute `0'` to `90'+` (at `1x`, `2x`, `5x`, or `10x` speed), updating the virtual standings table instantly on every goal with royalty-free stadium sound effects (`static/audio/events/`).
- 📰 **Sports Press (`/prensa`)**: analyzes results, streaks, blowouts, MVPs, and upsets from played matches to assemble newspaper front pages, per-match articles, and periodic league roundups.
- 📊 **Predictive Calculators (`/calculadora-liga`, `/simulador`)**: statistical pre-match analysis tools (they never alter or simulate official league fixtures). They let managers test hypothetical *What-If* results on the final table or estimate pre-match probabilities from `.txt` squads.
- 👥 **Club Directory, Squads, Search & Comparator**: dedicated club (`/equipo/<cod>`) and player (`/jugador/...`) profiles, global Spotlight search palette (`Ctrl+K`), and head-to-head comparison between two clubs or up to three players.
- 🔭 **Scouting, TransferLab & Market**: attribute radar charts, similar-player finder, squad swap/valuation calculator, and historical transfer log (`traspasos.txt`).
- ⚖️ **Financial Fair Play (`/fair-play`) & Budgets (`/presupuesto/<cod>`)**: computes each club's wage bill from `salarios.txt`, bank transactions from `presupuestos/<cod>.txt`, and objective bonuses (`*_patro.txt`) to audit league-wide financial health.
- 🌱 **Youth & Development (`/desarrollo`), Retirements (`/retiradas`) & Managers (`/managers`)**: tracks `ABs` (`KAb`, `TAb`, `PAb`, `SAb`) to spot upcoming rating upgrades approaching `1000`, highlights U-23 prospects, warns about retiring players, and compiles manager stats and tactical profiles.
- 🏛️ **Hall of Fame (`/records`), Awards (`/premios`) & Honors Roll (`/palmares`)**: mines historical reports for record wins, streaks, four-goal hauls, clean sheets, and cumulative trophies across seasons.
- 📋 **Lineup Assistant (`/alineaciones`) & National Teams (`/convocatoria`)**: manager utilities to explore XIs with club kits or build international call-ups of up to 25 players (max. 3 GKs) and export a zeroed-stats `.txt` roster ready for ESMS.

---

## 🖼️ Visual Tour of the Portal

All screenshots below show **Visual ESMS** running its built-in **Fictional Demo** (fictional clubs, fictional crests, and generic kits — zero real-league data or imagery).

### 📺 ESMS Match Viewer & Live Multi-Goal Carousel

Every `.txt` report generated by your ESMS league becomes an interactive match center with crests, home/away kits, automated chronicle, and MVP; and every matchday can be relived minute by minute in the **Multi-Goal Carousel** with live standings and goal alerts:

![Visual ESMS interactive match report viewer](docs/screenshots/05-visor-acta-partido.png)
<sub><em>Match Center (`/reporte/...`): scoreboard, fictional crests, generic home/away kits, auto-generated official match report, and MVP spotlight.</em></sub>

![Live Multi-Goal Carousel with 4 simultaneous stadiums and live table](docs/screenshots/06-carrusel-multigol.png)
<sub><em>Multi-Goal Carousel (`/carrusel-en-vivo`): simultaneous coverage across every stadium in the round, live event ticker, goal alerts, and real-time virtual standings.</em></sub>

### 🏆 Dynamic Competition Hub, League Table & Sports Press

![Official league standings table and statistical leaders](docs/screenshots/04-clasificacion-liga.png)
<sub><em>Official League Table (`/primera`): full standings with crests, competitive zones, last-5 form pills, and top scorers / assists / MVP leaderboard.</em></sub>

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/03-hub-competiciones.png" alt="Dynamic Competition Hub in demo mode">
      <br>
      <sub><strong>Competition Hub (<code>/competiciones</code>)</strong> — Dynamic per season: starts empty (0 tournaments) and in demo mode displays only <em>Primera División (Demo)</em> and <em>Copa Demo</em>.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/07-prensa-deportiva.png" alt="Visual ESMS Sports Newspaper front page">
      <br>
      <sub><strong>Sports Newspaper (<code>/prensa</code>)</strong> — Front pages, headlines, MVP spotlight, and match fact sheets generated automatically from each round's ESMS reports.</sub>
    </td>
  </tr>
</table>

### 👥 ESMS Squads & Financial Fair Play Audit

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/08-ficha-club-plantilla.png" alt="Club profile and ESMS squad breakdown">
      <br>
      <sub><strong>Club Profile (<code>/equipo/&lt;cod&gt;</code>)</strong> — Total potential, official Top 16, wage bill, franchise player, positional breakdown, and full roster parsed from <code>.txt</code>.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/09-fair-play-financiero.png" alt="Financial Fair Play audit dashboard">
      <br>
      <sub><strong>Financial Fair Play (<code>/fair-play</code>)</strong> — Cash balance, committed wage bill, projected closing balance, FFP ratio, and solvency rating per club.</sub>
    </td>
  </tr>
</table>

---

## ✨ Key Pillars of the Public Release

### 1. 100% Customizable Branding from `/admin`

From the **League Name & Identity** card in `/admin`, you can replace the default name (**Visual ESMS**) at any time with your own league's official name, subtitle, and footer text. Settings are persisted in `data/site_config.json` and reflected immediately across the entire portal (navbar, page titles, login, press, match reports, and exported files).

![League branding editor and Fictional Demo controls in /admin](docs/screenshots/10-admin-marca-y-demo.png)

### 2. Blank-State Start and 1-Click Fictional Demo

The repository ships **completely free of real data** (`0` clubs, `0` competitions, no player photos, no private URLs). If you want to preview the full portal before uploading your league's files, you can enable or reset the **Fictional Demo** from `/admin`, from the home banner, or via CLI:

![Clean blank-state start screen of Visual ESMS](docs/screenshots/02-modo-en-blanco.png)

```bash
# Load fictional demo (8 fictional clubs, 4 League matchdays + full knockout Cup)
python scripts/demo_manager.py --load

# Check current state (BLANK / DEMO ACTIVE / WITH DATA)
python scripts/demo_manager.py --status

# Wipe all demo/league data and restore clean blank state
python scripts/demo_manager.py --reset
```

The demo generates valid synthetic ESMS `.txt` files for **8 fictional clubs** (with fictional crests and generic kits), **4 League matchdays** (`Primera División (Demo)`), and **1 Knockout Cup** (`Copa Demo`, Quarterfinals → Semifinals → Final), plus budgets, calendar, and transfers. In demo mode, the Competition Hub shows exclusively those 2 tournaments.

### 3. Visual Management of Clubs, Crests, and Kits

- **Club & Crest Onboarding (`/admin/equipos`)**: register each club by uploading its ESMS `.txt` squad (with instant player preview), choosing from **32 included fictional crests** (`static/escudos_ficticios/`), uploading your own image, or searching crests online (TheSportsDB / Wikimedia Commons).
- **Kit Manager (`/admin/camisetas`)**:
  - **1-by-1 Upload**: pick a club and kit slot (`1` Home, `2` Away, or `3` Third) and upload PNG/JPG/WEBP; images are normalized to `256×256` RGBA and saved using the standard short-code convention `static/camisetas/<cod><slot>.png`.
  - **Bulk ZIP Import with Club Assignment**: upload a `.zip` containing kit images, preview thumbnails with automatic short-code suggestions (e.g. `aur1.png`, `sol2.png`), and assign each image to its club and kit slot before saving.
  - **32 Generic Kits Included** (`static/camisetas_genericas/`): **16 home + 16 away** jerseys ready to assign in one click.
- **Player Portraits (optional locally)**: `static/jugadores/` ships without real photos (only the neutral `default.png` silhouette avatar) and is gitignored. Each community can add photos locally or use `/admin/caras/inspector` and `scripts/descargar_caras.py`.

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/12-admin-equipos-escudos.png" alt="Club and crest management panel">
      <br>
      <sub><strong>Clubs &amp; Crests (<code>/admin/equipos</code>)</strong> — <code>.txt</code> onboarding, 32 fictional crests, and online crest search.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/11-admin-camisetas.png" alt="Kit manager with 32 generic jerseys and ZIP import">
      <br>
      <sub><strong>Kit Manager (<code>/admin/camisetas</code>)</strong> — 1-by-1 upload, ZIP import with per-club assignment, and 32 generic kits (16 H + 16 A).</sub>
    </td>
  </tr>
</table>

### 4. Configurable External Sync & ZIP Bundles

- **External Links (`/admin/enlaces`)**: if your league uses a forum (e.g. Foroactivo), Dropbox links for `.txt` squads, or Gesliga schedules, you can enter all URLs manually in the admin panel. They are stored in `data/forum_sources.json` (gitignored; reference template in `config/forum_sources.example.json`).
- **ZIP Import / Export (`/admin`)**: upload each round's `.txt` reports in a `.zip` or transfer `competiciones/`, `presupuestos/`, and `calendario.json` in one bundle between your local PC and a web server without needing outbound forum access.

![Manual external sources configuration panel (Foroactivo, Dropbox, Gesliga)](docs/screenshots/13-admin-enlaces-externos.png)

---

## 📄 Supported ESMS Formats

Visual ESMS reads your ESMS league's text files directly without requiring an external database for sports data:

#### 1. Club Roster (`competiciones/Liga/<Round>/<cod>.txt`)
```plaintext
Name         Age Nat St Tk Ps Sh Ag KAb TAb PAb SAb Gam Sub  Min Mom Sav Con Ktk Kps Sht Gls Ass  DP Inj Sus Fit
----------------------------------------------------------------------------------------------------------------
A_Valverde    26 esp 11  1  1  1 20 510 300 300 300   4   0  360   0  14   3   0   0   0   0   0   0   0   0 100
M_Ortega      24 arg  1 11  5  2 22 300 480 410 320   4   0  360   0   0   0   7   2   1   0   0   4   0   0  98
R_Santana     23 bra  1  1  6 12 20 300 300 440 690   4   0  344   2   0   0   0   4  13   4   1   0   0   0  96
```

#### 2. Round Summary (`competiciones/Primera/J1/J1.txt`) & Match Reports (`<home>_<away>.txt`)
```plaintext
--------------------------------------------------------------------------------------------
Atlético Aurora 2 - 1 Ferroviario CF
                             R_Santana (24,71)       J_Pardo (53)

R_Santana (Atlético Aurora) (man of the match)
HT: 1-0
```

#### 3. Club Budget (`presupuestos/<cod>.txt`)
```plaintext
Concepto|Cantidad
Presupuesto Inicial|64.5
Patrocinador Principal|12.5
Derechos TV Temporada 1|8.0
Mantenimiento Estadio|-4.5
```

---

## 🔧 Prerequisites

1. 🐍 **Python 3.10 or higher** ([python.org](https://www.python.org/downloads/) — check *"Add Python to PATH"* on Windows).
2. A modern web browser (Chrome, Edge, Firefox, or Safari).

---

## 🚀 Quick Local Start (1-Click on Windows)

1. Clone or download the repository:
   ```powershell
   git clone https://github.com/ddomene/visual-esms.git
   cd visual-esms
   ```
2. *(Optional for local use / recommended for servers)* Copy `.env.example` to `.env` if you prefer configuring credentials via environment variables.
3. Double-click **`start_local.bat`** or run in PowerShell:
   ```powershell
   .\start_local.ps1
   ```

The launcher (`start_local.bat` / `start_local.ps1` + `run_local.py`) automates the entire setup — designed for non-technical league commissioners as well:
- Verifies Python 3.10+ is installed and automatically creates an isolated `.venv` virtual environment on first run.
- **Validates whether all required packages from `requirements.txt` are installed** and automatically downloads and installs any missing libraries before starting the server.
- Picks an available port starting at `5000`, enables live auto-reload (Jinja + Python + CSS/JS), and opens the portal in your browser.

Command-line options:
```bash
python run_local.py --check-deps               # Only validate/install required dependencies
python run_local.py --port 8080 --no-browser   # Use a custom port without opening a browser
python run_local.py --host 0.0.0.0 --no-reload # Expose on LAN without auto-reload
```

> **One-Time Admin Account Registration (`/admin/setup`):** when you open the Admin Panel (`/admin`) for the first time and no admin account exists yet (neither in `.env` nor registered on disk), Visual ESMS automatically redirects you to a **first-run registration form** to create your admin username and password (stored securely hashed in `data/admin_credentials.json`, gitignored). **Once the account is created, the registration form locks permanently and returns HTTP `404`** on any subsequent request. For server deployments, you can also set `ADMIN_USERNAME` and `ADMIN_PASSWORD_HASH` directly via environment variables (`.env`).

---

## 🛠️ Manual Installation & Production Deployment

### 1. Manual Installation (Linux / macOS / Windows)

```bash
git clone https://github.com/ddomene/visual-esms.git
cd visual-esms

python -m venv .venv
# Linux / macOS:
source .venv/bin/activate
# Windows (PowerShell):
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
cp .env.example .env
python run_local.py
```

### 2. Production Deployment (WSGI + HTTPS)

Generate your secrets and admin password hash:

```bash
python -c "import secrets; print('SECRET_KEY=' + secrets.token_hex(32))"
python -c "import secrets; print('ANALYTICS_SALT=' + secrets.token_hex(16))"
python -c "from werkzeug.security import generate_password_hash; print('ADMIN_PASSWORD_HASH=' + generate_password_hash('your_strong_password'))"
```

Configure your `.env`:

```env
ESMS_DEV_MODE=0
SECRET_KEY=<64-char-hex-secret>
ANALYTICS_SALT=<32-char-hex-salt>
ADMIN_USERNAME=your_admin
ADMIN_PASSWORD_HASH=<werkzeug-hash>
SESSION_COOKIE_SECURE=1
MAX_UPLOAD_MB=32
```

Run with a production WSGI server behind an HTTPS reverse proxy (Nginx / Caddy):

```bash
# Linux / macOS (Gunicorn)
pip install gunicorn
gunicorn -w 2 -b 0.0.0.0:8000 app:app

# Windows (Waitress)
pip install waitress
waitress-serve --host=127.0.0.1 --port=8000 app:app
```

---

## 🏗️ Project Structure

```plaintext
visual-esms/
├── app.py                              # Flask server: public views, REST APIs, and admin panel
├── run_local.py                        # Local launcher with dependency auto-check, port detection & hot-reload
├── start_local.bat / start_local.ps1   # 1-click Windows launchers with automatic setup
├── requirements.txt                    # Runtime dependencies
├── requirements-dev.txt                # Testing and linting dependencies (pytest, ruff)
├── pyproject.toml                      # pytest and ruff configuration
├── .env.example                        # Documented environment variable template
├── LICENSE / SECURITY.md / CONTRIBUTING.md
├── README.md / README.en.md / README.fr.md
│
├── .github/
│   ├── workflows/ci.yml                # GitHub Actions CI (Python 3.10 & 3.12: ruff + pytest)
│   ├── PULL_REQUEST_TEMPLATE.md
│   └── ISSUE_TEMPLATE/
├── config/
│   └── forum_sources.example.json      # Template for Foroactivo / Dropbox / Gesliga links
├── docs/
│   ├── badges/                         # SVG country-flag language switcher badges
│   └── screenshots/                    # Official UI screenshots embedded in the READMEs
├── core/                               # Modular services (Python 3.10+)
│   ├── admin_auth_service.py           # One-time admin registration (404 lockout) & auth verification
│   ├── security_utils.py               # Path Traversal, SSRF, and Open Redirect guards
│   ├── site_config_service.py          # Dynamic league branding and safe .env loader
│   ├── demo_service.py                 # Fictional Demo generator (League + Cup) and blank reset
│   ├── kit_service.py                  # 32 generic kits and 1-by-1 / ZIP kit importer
│   ├── shield_generator.py             # 32 Pillow-generated fictional crests
│   ├── team_service.py                 # Club onboarding (.txt), online crest search & directory
│   ├── competition_service.py          # Dynamic Competition Hub, templates, and brackets
│   ├── forum_service.py                # Optional configurable forum & Dropbox sync
│   ├── season_service.py               # Multi-season management and honors roll
│   ├── parser/ & parser_reporte/       # Official ESMS file and match report parsers
│   └── ...                             # Carousel, press, scouting, Fair Play, records, etc.
├── data/
│   ├── site_config.json                # Portal identity (editable in /admin)
│   ├── equipos_custom.json             # Active clubs
│   ├── competition_templates.json      # Reusable tournament templates
│   └── caras_aprobadas.json            # Local portrait QA validation
├── scripts/
│   ├── demo_manager.py                 # CLI to load (--load), inspect (--status), or wipe (--reset) the demo
│   └── descargar_caras.py              # Optional CLI to fetch portraits locally
├── static/
│   ├── escudos/default.png             # Fallback crest (uploaded crests gitignored)
│   ├── escudos_ficticios/              # 32 included fictional crests
│   ├── camisetas_genericas/            # 32 included generic kits (16 home + 16 away)
│   ├── audio/events/                   # Royalty-free stadium SFX for the live carousel
│   ├── trofeos/ & posicion/            # Trophy and position icons
│   ├── css/ & *.js                     # Portal stylesheets and frontend scripts
│   ├── jugadores/default.png           # Neutral default player silhouette (local photos gitignored)
│   └── camisetas/                      # Empty by default and gitignored
├── templates/                          # Jinja2 templates for public views and admin panel
├── competiciones/ & presupuestos/      # ESMS data folders (empty by default)
└── tests/
    └── test_visual_esms.py             # Automated pytest suite
```

### Main Routes & Endpoints

| Group | Key Routes |
| :--- | :--- |
| **Portal & Competitions** | `/`, `/inicio`, `/competiciones`, `/primera`, `/segunda`, `/coparey`, `/federacion`, `/regional`, `/supercopa`, `/competicion/<slug>` |
| **Reports, Carousel & Press** | `/reporte/<comp>/<ronda>/<partido>`, `/carrusel-en-vivo`, `/prensa`, `/calendario` |
| **Squads, Scouting & Analytics** | `/equipo/<cod>`, `/buscador`, `/comparador`, `/scouting`, `/transferlab`, `/calculadora-liga`, `/simulador`, `/alineaciones` |
| **Finances, History & National Teams** | `/presupuesto/<cod>`, `/fair-play`, `/mercado`, `/desarrollo`, `/retiradas`, `/managers`, `/records`, `/premios`, `/palmares`, `/convocatoria` |
| **Admin Panel** | `/admin`, `/admin/setup` *(1-time)*, `/admin/equipos`, `/admin/camisetas`, `/admin/enlaces`, `/admin/competiciones`, `/admin/calendario`, `/admin/sorteo-copas`, `/admin/caras/inspector` |
| **Management APIs (`@admin_required`)** | `POST /api/admin/site-config`, `POST /api/admin/demo/cargar`, `POST /api/admin/demo/restablecer`, `POST /api/admin/camisetas/subir`, `POST /api/admin/camisetas/zip-aplicar`, `GET/POST /api/admin/forum-sources` |

---

## 🧪 Testing & Code Quality

```bash
pip install -r requirements-dev.txt

# Static linting (Ruff)
ruff check .

# Full test suite (security, 404 admin setup lockout, branding, blank state, kits, links, demo)
pytest -v
```

---

## 🔐 Built-In Security

- **One-time registration & `404` lockout**: on fresh installs with no admin account, the first visit to `/admin` opens the one-time setup form (`/admin/setup`), stores a Werkzeug password hash in `data/admin_credentials.json` (gitignored), and permanently locks the endpoint with HTTP `404` once created.
- **Zero hardcoded credentials or secrets**: `SECRET_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH`, and `ANALYTICS_SALT` are loaded via environment variables (`.env` excluded in `.gitignore`).
- **Strict access control & defensive headers**: all `/admin/*` views and mutating/reload endpoints enforce `@admin_required`, paired with *Path Traversal*, *SSRF*, and *Open Redirect* protection plus security HTTP headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).
- **Hardened cookies & upload limits**: `HttpOnly`, `SameSite=Lax`, configurable HTTPS `Secure` flag, `MAX_CONTENT_LENGTH` (32 MB), and anti-*Zip Slip* / anti-*zip bomb* validation on every `.zip` import.
- **Private data isolation**: `data/admin_credentials.json`, `data/forum_sources.json`, `data/analytics.db`, and locally uploaded/downloaded images stay completely outside version control.

See [SECURITY.md](SECURITY.md) to report vulnerabilities and [CONTRIBUTING.md](CONTRIBUTING.md) if you would like to contribute.

---

## 📃 License

This project is distributed under the **[MIT](LICENSE)** license.  
Copyright © 2026 **ddomene**.
