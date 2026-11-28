# ⚽ Visual ESMS – Portal Web Profesional para Ligas ESMS

[![Español](docs/badges/lang-es-active.svg)](README.md) [![English](docs/badges/lang-en.svg)](README.en.md) [![Français](docs/badges/lang-fr.svg)](README.fr.md)

[![CI](https://github.com/ddomene/visual-esms/actions/workflows/ci.yml/badge.svg)](https://github.com/ddomene/visual-esms/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue?style=flat-square)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white&style=flat-square)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.x-000000?logo=flask&logoColor=white&style=flat-square)](https://flask.palletsprojects.com/)
[![Formato](https://img.shields.io/badge/ESMS%20%2F%20ESMS%2B-.txt%20Nativo-0ea5e9?style=flat-square)](#-formatos-esms-compatibles)
[![Assets](https://img.shields.io/badge/Assets-32%20Escudos%20%2B%2032%20Camisetas-10b981?style=flat-square)](#3-gestión-visual-de-clubes-escudos-y-camisetas)
[![Inicio](https://img.shields.io/badge/Inicio-En%20Blanco%20%2B%20Demo%201--Clic-f59e0b?style=flat-square)](#2-arranque-en-blanco-y-demo-ficticia-en-1-clic)

**Visual ESMS** es un **portal web profesional y centro de analítica** diseñado para comunidades y ligas que juegan con **ESMS / ESMS+** (*Electronic Soccer Management Simulator*).

> **Importante — Qué es y qué NO es Visual ESMS:**  
> **Visual ESMS no simula partidos ni sustituye a los binarios de ESMS (`esms`, `updtr`, `rerater`).** Tu liga sigue ejecutando sus jornadas con el motor ESMS de siempre; Visual ESMS lee los archivos `.txt` que genera tu liga (plantillas, actas de partido, resúmenes de jornada, presupuestos y traspasos) y los convierte automáticamente en una web moderna con clasificaciones, cuadros de copa, visor interactivo de partidos, carrusel de jornada sin spoilers, prensa deportiva, scouting, control económico, archivo multitemporada y panel de administración.

El proyecto se distribuye **100% en blanco** (sin datos ni imágenes de ligas reales), con **nombre de liga personalizable en vivo desde `/admin`** y una **demo ficticia opcional en 1 clic** (8 clubes ficticios, 1 Liga + 1 Copa) para explorar la interfaz al instante.

<p align="center">
  <img src="docs/screenshots/01-portal-inicio.png" alt="Portal principal de Visual ESMS en modo demo ficticia" width="100%">
  <br>
  <sub><em>Vista principal de Visual ESMS ejecutando la Demo Ficticia (8 clubes con escudos ficticios y 2 torneos activos).</em></sub>
</p>

---

## 🗺️ Hoja de Ruta (Próximas Versiones)

| Versión | Enfoque Principal | Estado |
| :--- | :--- | :--- |
| **v1.0** | Portal web completo para ligas ESMS, identidad personalizable en `/admin`, inicio en blanco + demo ficticia, gestor de clubes/escudos/camisetas, enlaces externos configurables y CI | ![Publicado](https://img.shields.io/badge/Publicado-10b981?style=flat-square) |
| **v1.1** | Modularización progresiva de `app.py` en Flask Blueprints y protección CSRF nativa en formularios administrativos | ![Próxima](https://img.shields.io/badge/Pr%C3%B3xima%20Versi%C3%B3n-0ea5e9?style=flat-square) |
| **v1.2** | Contenedor Docker listo para producción (`Dockerfile` + `docker-compose.yml`) y exportación gráfica PNG de tablas y resúmenes para foros | ![Planificado](https://img.shields.io/badge/Planificado-f59e0b?style=flat-square) |
| **v1.3** | Webhooks opcionales para Discord / Telegram al publicar nuevas jornadas, crónicas de prensa o actas | ![Planificado](https://img.shields.io/badge/Planificado-f59e0b?style=flat-square) |
| **v2.0** | Soporte multi-idioma (`ES`/`EN`), temas visuales personalizables y perfiles de acceso para mánagers | ![Futuro](https://img.shields.io/badge/Futuro-64748b?style=flat-square) |

---

## 🎯 Punto de Partida

Cualquier comunidad que lleva años jugando una liga **ESMS** conoce tanto sus virtudes como sus limitaciones a la hora de mostrar la competición a los mánagers:

- **Bloques de texto plano difíciles de explorar**: consultar actas largas de ESMS+, revisar plantillas de 27 columnas, rastrear quién está a punto de subir de media (`ABs → 1000`) o cruzar goleadores entre Liga y Copas exige leer decenas de hilos en el foro o mantener hojas de cálculo paralelas. **Visual ESMS** lee directamente tus archivos `.txt` y genera vistas interactivas, fichas de equipo y jugador, rankings globales y portadas de prensa al vuelo.
- **Jornadas sin emoción visual ni formato multimedia**: publicar de golpe todos los resultados en un post mata la tensión de la jornada. Con el **Carrusel Multigol En Vivo**, los mánagers pueden reproducir minuto a minuto una jornada ya disputada en ESMS viendo caer los goles en todos los estadios a la vez y mutar la clasificación en tiempo real, sin spoilers.
- **Datos dispersos entre plantillas, actas y presupuestos**: controlar salarios, premios por objetivo, ciclos de tarjetas, traspasos, historial de mánagers y palmarés entre temporadas suele repartirse en múltiples herramientas. Aquí todo convive en un único portal web multitemporada que respeta al 100% los ficheros `.txt` estándar de ESMS.
- **Portales rígidos atados a una única liga**: en lugar de venir acoplado a los clubes, enlaces o marca de una comunidad concreta, **Visual ESMS** arranca limpio y permite configurar desde el panel de administración el **nombre de tu liga**, tus **clubes y plantillas `.txt`**, **escudos**, **camisetas** y **enlaces externos** (Foroactivo, Dropbox, Gesliga) sin editar código.

| Área | Liga ESMS Clásica (Solo Foro + `.txt`) | Con Visual ESMS |
| :--- | :--- | :--- |
| **Clasificaciones y Copas** | Tablas y cruces pegados manualmente | **Hub de Competiciones dinámico** con tablas, zonas, rachas, cuadros KO y estadísticas acumuladas |
| **Actas de Partido ESMS** | Texto plano monoespaciado | **Visor de Partido Broadcast**: onces con camisetas, cronología interactiva, `xG` estimado y *box score* |
| **Seguimiento de Jornada** | Resultados estáticos en un hilo | **Carrusel Multigol** minuto a minuto con audio y tabla clasificatoria en directo |
| **Plantillas y Scouting** | Archivos `.txt` sueltos por club | **Buscador Global**, **Comparador cara a cara**, **Scouting / Radares**, **Cantera (`ABs`)** y **Planificación** |
| **Economía y Mercado** | Hilos de presupuestos y hojas Excel | **Fair Play Financiero**, balances por club, masa salarial, tabla de premios y registro de traspasos |
| **Cobertura e Historia** | Crónicas manuales y archivos perdidos | **Prensa automática**, **Salón de la Fama**, **Récords**, **Premios**, **Managers** y **Archivo Multitemporada** |
| **Administración y Marca** | Cambios en código y rutas fijas | **Panel `/admin`**: nombre de liga editable, gestión de equipos/camisetas, enlaces manuales y sync por ZIP |

---

## 🧩 Módulos Incluidos

| Módulo | Capacidades Clave |
| :--- | :--- |
| 🏆 **Hub de Competiciones** (`/competiciones`) | ![Competiciones](https://img.shields.io/badge/Ligas%2C%20Copas%2C%20Brackets%20KO%2C%20Estad%C3%ADsticas%20y%20Torneos%20Custom-10b981?style=flat-square) |
| 📺 **Visor de Actas ESMS** (`/reporte/...`) | ![Actas](https://img.shields.io/badge/Marcador%2C%20onces%20con%20camisetas%2C%20timeline%2C%20xG%20derivado%20y%20box%20score-0ea5e9?style=flat-square) |
| 📻 **Carrusel Multigol** (`/carrusel-en-vivo`) | ![Carrusel](https://img.shields.io/badge/Reproducci%C3%B3n%20simult%C3%A1nea%20de%20actas%20ESMS%20con%20reloj%2C%20audio%20y%20tabla%20live-e11d48?style=flat-square) |
| 📰 **Prensa Deportiva** (`/prensa`) | ![Prensa](https://img.shields.io/badge/Portadas%2C%20titulares%2C%20cr%C3%B3nicas%20y%20res%C3%BAmenes%20generados%20desde%20las%20actas-0284c7?style=flat-square) |
| 📊 **Calculadoras Predictivas** (`/calculadora-liga`, `/simulador`) | ![Predictivas](https://img.shields.io/badge/Proyector%20Run--In%20What--If%20y%20calculadora%20pre--partido%20de%20probabilidades-7c3aed?style=flat-square) |
| 👥 **Clubes, Plantillas y Buscador** (`/equipo/<cod>`, `/buscador`, `/comparador`) | ![Clubes](https://img.shields.io/badge/Fichas%20de%20club%20y%20jugador%2C%20filtros%20cruzados%20y%20comparador%20cara%20a%20cara-64748b?style=flat-square) |
| 🔭 **Scouting, TransferLab y Mercado** (`/scouting`, `/transferlab`, `/mercado`) | ![Scouting](https://img.shields.io/badge/Radares%2C%20perfiles%20similares%2C%20valoraci%C3%B3n%20de%20traspasos%20y%20mercado-0ea5e9?style=flat-square) |
| ⚖️ **Fair Play y Presupuestos** (`/fair-play`, `/presupuesto/<cod>`) | ![Finanzas](https://img.shields.io/badge/Auditor%C3%ADa%20salarial%2C%20balances%20bancarios%2C%20premios%20por%20rango%20y%20rating%20FFP-10b981?style=flat-square) |
| 🌱 **Cantera, Retiradas y Managers** (`/desarrollo`, `/retiradas`, `/managers`) | ![Desarrollo](https://img.shields.io/badge/Progresi%C3%B3n%20de%20ABs%2C%20Sub--23%2C%20alertas%20de%20retirada%20y%20ranking%20de%20m%C3%A1nagers-f59e0b?style=flat-square) |
| 🏛️ **Salón de la Fama y Premios** (`/records`, `/premios`, `/palmares`, `/ascensos`) | ![Historia](https://img.shields.io/badge/R%C3%A9cords%20hist%C3%B3ricos%2C%20vitrina%20de%20trofeos%2C%20gala%20de%20premios%20y%20palmar%C3%A9s-d97706?style=flat-square) |
| 📋 **Alineaciones y Selecciones** (`/alineaciones`, `/convocatoria`) | ![Tactica](https://img.shields.io/badge/Asistente%20de%20alineaciones%20y%20exportador%20.txt%20de%20selecciones%20nacionales-0284c7?style=flat-square) |
| 🎨 **Admin · Identidad y Demo** (`/admin`) | ![Admin Marca](https://img.shields.io/badge/Nombre%20de%20liga%20din%C3%A1mico%2C%20Demo%20Ficticia%201--clic%20y%20multitemporada-7c3aed?style=flat-square) |
| 🛡️ **Admin · Equipos, Escudos y Camisetas** (`/admin/equipos`, `/admin/camisetas`) | ![Admin Assets](https://img.shields.io/badge/Alta%20.txt%2C%2032%20escudos%20ficticios%2C%2032%20camisetas%20gen%C3%A9ricas%20y%20carga%201%20a%201%20%2F%20ZIP-ec4899?style=flat-square) |
| 🔗 **Admin · Enlaces y Carga de Datos** (`/admin/enlaces`, `/admin/competiciones`) | ![Admin Sync](https://img.shields.io/badge/Foroactivo%2FDropbox%2FGesliga%20manual%2C%20gestor%20de%20torneos%20y%20paquetes%20ZIP-f59e0b?style=flat-square) |

### Detalle de cada bloque

- 🏆 **Hub de Competiciones (`/competiciones`)**: completamente dinámico. Nace vacío (`0` competiciones) y solo muestra las ligas y copas que configures en `/admin/competiciones` o cargues mediante actas ESMS (o la Liga + Copa de prueba si activas la demo). Cada competición enlaza a su clasificación, jornadas, cuadros KO y rankings estadísticos.
- 📺 **Visor de Actas ESMS (`/reporte/<comp>/<ronda>/<partido>`)**: interpreta automáticamente las actas `.txt` generadas por tu motor ESMS/ESMS+ y las presenta con marcador visual, escudos, camisetas local/visitante, onces titulares y suplentes, línea temporal filtrable de eventos, `xG` estimado a partir de las acciones del acta y tabla completa de estadísticas individuales.
- 📻 **Carrusel Multigol En Vivo (`/carrusel-en-vivo`)**: reproduce en paralelo todos los partidos de una jornada ya disputada en ESMS desde el minuto `0'` al `90'+` (a velocidad `1x`, `2x`, `5x` o `10x`), actualizando la tabla de clasificación al instante con cada gol y reproduciendo efectos de estadio libres de derechos (`static/audio/events/`).
- 📰 **Prensa Deportiva (`/prensa`)**: analiza los resultados, rachas, goleadas, MVPs y sorpresas de los partidos disputados para montar portadas de periódico, artículos por partido y resúmenes periódicos de la liga.
- 📊 **Calculadoras Predictivas (`/calculadora-liga`, `/simulador`)**: herramientas estadísticas orientadas al análisis previo de la jornada (no modifican ni simulan partidos oficiales de la liga). Permiten fijar resultados hipotéticos (*What-If*) para ver su impacto en la clasificación final o estimar probabilidades previas de un duelo a partir de las plantillas `.txt`.
- 👥 **Directorio de Clubes, Plantillas, Buscador y Comparador**: vistas dedicadas por club (`/equipo/<cod>`) y por futbolista (`/jugador/...`), buscador global con paleta de comandos Spotlight (`Ctrl+K`) y comparador cara a cara entre dos clubes o hasta tres jugadores.
- 🔭 **Scouting, TransferLab y Mercado**: gráficos radar de atributos, búsqueda de jugadores de perfil similar, calculadora de valoración/intercambios de plantilla y seguimiento histórico del mercado de fichajes (`traspasos.txt`).
- ⚖️ **Fair Play Financiero (`/fair-play`) y Presupuestos (`/presupuesto/<cod>`)**: calcula la masa salarial de cada club según `salarios.txt`, los movimientos bancarios de `presupuestos/<cod>.txt` y los ingresos por objetivos (`*_patro.txt`) para auditar la salud económica de la liga.
- 🌱 **Cantera & Desarrollo (`/desarrollo`), Retiradas (`/retiradas`) y Managers (`/managers`)**: rastrea los `ABs` (`KAb`, `TAb`, `PAb`, `SAb`) para detectar subidas inminentes al llegar a `1000`, identifica perlas Sub-23, avisa de jugadores en edad de retirada y recopila estadísticas y estilos tácticos por entrenador.
- 🏛️ **Salón de la Fama (`/records`), Premios (`/premios`) y Palmarés (`/palmares`)**: extrae de las actas históricas las mayores goleadas, rachas, pókers, porterías a cero y títulos acumulados temporada a temporada.
- 📋 **Asistente de Alineaciones (`/alineaciones`) y Selecciones Nacionales (`/convocatoria`)**: herramientas auxiliares para mánagers que permiten estudiar onces con sus camisetas o confeccionar convocatorias internacionales de hasta 25 futbolistas (máx. 3 porteros) y descargar la plantilla `.txt` con estadísticas a cero lista para usar en ESMS.

---

## 🖼️ Recorrido Visual por el Portal

Todas las capturas siguientes corresponden a **Visual ESMS** ejecutándose con la **Demo Ficticia integrada** (clubes ficticios, escudos ficticios y camisetas genéricas, sin datos ni imágenes de ligas reales).

### 📺 Visor de Actas ESMS y Carrusel Multigol

Cada acta `.txt` generada por tu liga ESMS se transforma en un centro de partido interactivo con escudos, camisetas local/visitante, crónica automática y MVP; y cada jornada completa puede revivirse minuto a minuto en el **Carrusel Multigol** con clasificación virtual en directo y alertas de gol:

![Visor de acta ESMS de partido en Visual ESMS](docs/screenshots/05-visor-acta-partido.png)
<sub><em>Centro de partido (`/reporte/...`): marcador, escudos ficticios, camisetas genéricas local/visitante, crónica oficial generada desde el acta y MVP.</em></sub>

![Carrusel Multigol En Vivo con 4 estadios simultáneos y clasificación en directo](docs/screenshots/06-carrusel-multigol.png)
<sub><em>Carrusel Multigol (`/carrusel-en-vivo`): conexión simultánea en todos los estadios de la jornada, teletipo de eventos y tabla clasificatoria actualizándose con cada gol.</em></sub>

### 🏆 Hub Dinámico de Competiciones, Clasificación y Prensa

![Tabla de clasificación oficial y líderes estadísticos](docs/screenshots/04-clasificacion-liga.png)
<sub><em>Clasificación oficial de Liga (`/primera`): tabla completa con escudos, zonas competitivas, racha de últimos 5 partidos y ranking de goleadores/asistentes/MVP.</em></sub>

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/03-hub-competiciones.png" alt="Hub dinámico de competiciones en modo demo">
      <br>
      <sub><strong>Hub de Competiciones (<code>/competiciones</code>)</strong> — Dinámico por temporada: arranca vacío (0 torneos) y en modo demo muestra únicamente <em>Primera División (Demo)</em> y <em>Copa Demo</em>.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/07-prensa-deportiva.png" alt="Portada del Diario Deportivo Visual ESMS">
      <br>
      <sub><strong>Diario Deportivo (<code>/prensa</code>)</strong> — Portadas, titulares, protagonista MVP y ficha técnica compuestos automáticamente a partir de las actas ESMS de cada jornada.</sub>
    </td>
  </tr>
</table>

### 👥 Plantillas ESMS y Auditoría de Fair Play Financiero

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/08-ficha-club-plantilla.png" alt="Ficha de club y radiografía de plantilla ESMS">
      <br>
      <sub><strong>Ficha de Club (<code>/equipo/&lt;cod&gt;</code>)</strong> — Potencial total, Top 16 oficial, masa salarial, jugador franquicia, radiografía por líneas y plantilla completa leída del <code>.txt</code>.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/09-fair-play-financiero.png" alt="Auditoría de Fair Play Financiero">
      <br>
      <sub><strong>Fair Play Financiero (<code>/fair-play</code>)</strong> — Tesorería en caja, masa salarial comprometida, cierre estimado, ratio FFP y calificación de solvencia por club.</sub>
    </td>
  </tr>
</table>

---

## ✨ Pilares de la Versión Publicable

### 1. Identidad 100% Personalizable desde `/admin`

Desde el panel **Nombre e Identidad de tu Liga** en `/admin` puedes sustituir en cualquier momento el nombre por defecto (**Visual ESMS**) por el nombre oficial de tu propia liga, junto con su subtítulo y texto de pie de página. La configuración se guarda en `data/site_config.json` y se refleja de inmediato en toda la web (barra superior, títulos de página, login, prensa, reportes y archivos exportados).

![Panel de personalización de identidad y control de Demo Ficticia en /admin](docs/screenshots/10-admin-marca-y-demo.png)

### 2. Arranque en Blanco y Demo Ficticia en 1 Clic

El repositorio se entrega **vacío de datos reales** (`0` clubes, `0` competiciones, sin imágenes de futbolistas ni enlaces privados). Si quieres ver cómo luce el portal completo antes de subir los archivos de tu liga, puedes activar o revertir la **Demo Ficticia** desde `/admin`, desde el banner de portada o mediante CLI:

![Estado inicial en blanco de Visual ESMS](docs/screenshots/02-modo-en-blanco.png)

```bash
# Cargar demo ficticia (8 clubes ficticios, 4 jornadas de Liga + Copa completa)
python scripts/demo_manager.py --load

# Comprobar estado actual (EN BLANCO / DEMO ACTIVA / CON DATOS)
python scripts/demo_manager.py --status

# Vaciar todos los datos y devolver el proyecto al estado en blanco
python scripts/demo_manager.py --reset
```

La demo genera archivos `.txt` sintéticos en formato ESMS válido para **8 clubes ficticios** (con escudos ficticios y camisetas genéricas), **4 jornadas de Liga** (`Primera División (Demo)`) y **1 Copa eliminatoria** (`Copa Demo`, Cuartos → Semifinales → Final), además de presupuestos, calendario y traspasos. En modo demo, el Hub de Competiciones muestra únicamente esos 2 torneos.

### 3. Gestión Visual de Clubes, Escudos y Camisetas

- **Alta de clubes y escudos (`/admin/equipos`)**: registra cada club subiendo su plantilla `.txt` ESMS (con previsualización instantánea de futbolistas), eligiendo entre los **32 escudos ficticios** incluidos (`static/escudos_ficticios/`), subiendo una imagen propia o buscando escudos online (TheSportsDB / Wikimedia Commons).
- **Gestor de Camisetas (`/admin/camisetas`)**:
  - **Subida 1 a 1**: elige club y equipación (`1` Local, `2` Visitante o `3` Tercera) y sube PNG/JPG/WEBP; se normaliza a `256×256` RGBA y se guarda con el formato corto estándar `static/camisetas/<cod><slot>.png`.
  - **Importación por ZIP con asignación por club**: sube un `.zip` con imágenes, visualiza miniaturas de cada archivo con sugerencia automática por nombre corto (ej. `aur1.png`, `sol2.png`) y asigna manualmente el club y equipación de cada imagen antes de guardar.
  - **32 camisetas genéricas incluidas** (`static/camisetas_genericas/`): **16 locales + 16 visitantes** listas para asignar con un clic.
- **Retratos de jugadores (opcional en local)**: `static/jugadores/` se distribuye sin fotos reales (solo el avatar genérico `default.png`), e ignorada en Git. Cada comunidad puede añadir fotos localmente o usar `/admin/caras/inspector` y `scripts/descargar_caras.py`.

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/12-admin-equipos-escudos.png" alt="Panel de gestión de equipos y escudos">
      <br>
      <sub><strong>Equipos y Escudos (<code>/admin/equipos</code>)</strong> — Alta desde <code>.txt</code>, 32 escudos ficticios y buscador online de escudos.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/11-admin-camisetas.png" alt="Gestor de camisetas con 32 diseños genéricos e importación ZIP">
      <br>
      <sub><strong>Gestor de Camisetas (<code>/admin/camisetas</code>)</strong> — Subida 1 a 1, importación ZIP con asignación por club y 32 equipaciones genéricas (16 L + 16 V).</sub>
    </td>
  </tr>
</table>

### 4. Sincronización Opcional Configurable y Paquetes ZIP

- **Enlaces Externos (`/admin/enlaces`)**: si tu liga utiliza un foro (p. ej. Foroactivo), enlaces de Dropbox para las plantillas `.txt` o calendarios de Gesliga, puedes configurar todas las URLs manualmente desde el panel de administración. Se guardan en `data/forum_sources.json` (ignorado por Git; plantilla de referencia en `config/forum_sources.example.json`).
- **Importación/Exportación ZIP (`/admin`)**: permite subir los `.txt` de cada jornada en un `.zip` o transferir de golpe las carpetas `competiciones/`, `presupuestos/` y `calendario.json` entre tu PC local y un servidor web sin necesidad de acceso saliente al foro.

![Panel de configuración manual de fuentes externas (Foroactivo, Dropbox, Gesliga)](docs/screenshots/13-admin-enlaces-externos.png)

---

## 📄 Formatos ESMS Compatibles

Visual ESMS lee directamente los ficheros generados por tu liga ESMS sin requerir base de datos externa para los datos deportivos:

#### 1. Plantilla de Club (`competiciones/Liga/<Jornada>/<cod>.txt`)
```plaintext
Name         Age Nat St Tk Ps Sh Ag KAb TAb PAb SAb Gam Sub  Min Mom Sav Con Ktk Kps Sht Gls Ass  DP Inj Sus Fit
----------------------------------------------------------------------------------------------------------------
A_Valverde    26 esp 11  1  1  1 20 510 300 300 300   4   0  360   0  14   3   0   0   0   0   0   0   0   0 100
M_Ortega      24 arg  1 11  5  2 22 300 480 410 320   4   0  360   0   0   0   7   2   1   0   0   4   0   0  98
R_Santana     23 bra  1  1  6 12 20 300 300 440 690   4   0  344   2   0   0   0   4  13   4   1   0   0   0  96
```

#### 2. Resumen de Jornada (`competiciones/Primera/J1/J1.txt`) y Actas (`<loc>_<vis>.txt`)
```plaintext
--------------------------------------------------------------------------------------------
Atlético Aurora 2 - 1 Ferroviario CF
                             R_Santana (24,71)       J_Pardo (53)

R_Santana (Atlético Aurora) (man of the match)
HT: 1-0
```

#### 3. Presupuesto de Club (`presupuestos/<cod>.txt`)
```plaintext
Concepto|Cantidad
Presupuesto Inicial|64.5
Patrocinador Principal|12.5
Derechos TV Temporada 1|8.0
Mantenimiento Estadio|-4.5
```

---

## 🔧 Requisitos Previos

1. 🐍 **Python 3.10 o superior** ([python.org](https://www.python.org/downloads/) — marca *"Add Python to PATH"* en Windows).
2. Navegador web moderno (Chrome, Edge, Firefox o Safari).

---

## 🚀 Arranque Rápido en Local (1-Clic en Windows)

1. Clona o descarga el repositorio:
   ```powershell
   git clone https://github.com/ddomene/visual-esms.git
   cd visual-esms
   ```
2. *(Recomendado)* Copia `.env.example` a `.env` y define tus credenciales de administrador.
3. Haz doble clic en **`start_local.bat`** o ejecuta en PowerShell:
   ```powershell
   .\start_local.ps1
   ```

El lanzador (`start_local.bat` / `start_local.ps1` + `run_local.py`) automatiza toda la puesta en marcha pensando también en usuarios sin conocimientos técnicos:
- Comprueba que Python 3.10+ esté instalado y crea automáticamente un entorno virtual `.venv` en el primer arranque.
- **Valida si todas las librerías necesarias de `requirements.txt` están instaladas** y, en caso de faltar alguna, las descarga e instala automáticamente antes de iniciar el servidor.
- Selecciona un puerto libre a partir del `5000`, activa la recarga en vivo (Jinja + Python + CSS/JS) y abre el portal en el navegador.

Opciones de línea de comandos:
```bash
python run_local.py --check-deps               # Solo validar/instalar dependencias requeridas
python run_local.py --port 8080 --no-browser   # Cambiar puerto sin abrir navegador
python run_local.py --host 0.0.0.0 --no-reload # Exponer en red local sin auto-reload
```

> **Registro único de cuenta de administrador (`/admin/setup`):** cuando accedes por primera vez al Panel de Administración (`/admin`) y todavía no existe ninguna cuenta configurada (ni en `.env` ni registrada en disco), Visual ESMS te redirige automáticamente a un **formulario de registro inicial** para crear tu usuario y contraseña de administrador (guardada con hash seguro en `data/admin_credentials.json`, ignorado por Git). **Una vez creada la cuenta, el formulario de registro se bloquea permanentemente y devuelve error `404`** ante cualquier intento posterior de acceso. En despliegues de servidor también puedes definir `ADMIN_USERNAME` y `ADMIN_PASSWORD_HASH` directamente mediante variables de entorno (`.env`).

---

## 🛠️ Instalación Manual y Despliegue en Producción

### 1. Instalación Manual (Linux / macOS / Windows)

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

### 2. Despliegue en Producción (WSGI + HTTPS)

Genera tus secretos y el hash de tu contraseña de administrador:

```bash
python -c "import secrets; print('SECRET_KEY=' + secrets.token_hex(32))"
python -c "import secrets; print('ANALYTICS_SALT=' + secrets.token_hex(16))"
python -c "from werkzeug.security import generate_password_hash; print('ADMIN_PASSWORD_HASH=' + generate_password_hash('tu_password_segura'))"
```

Configura tu `.env`:

```env
ESMS_DEV_MODE=0
SECRET_KEY=<clave-hex-64-caracteres>
ANALYTICS_SALT=<salt-hex-32-caracteres>
ADMIN_USERNAME=tu_admin
ADMIN_PASSWORD_HASH=<hash-werkzeug>
SESSION_COOKIE_SECURE=1
MAX_UPLOAD_MB=32
```

Ejecuta con un servidor WSGI detrás de un proxy inverso HTTPS (Nginx / Caddy):

```bash
# Linux / macOS (Gunicorn)
pip install gunicorn
gunicorn -w 2 -b 0.0.0.0:8000 app:app

# Windows (Waitress)
pip install waitress
waitress-serve --host=127.0.0.1 --port=8000 app:app
```

---

## 🏗️ Estructura del Proyecto

```plaintext
visual-esms/
├── app.py                              # Servidor Flask: vistas públicas, APIs REST y panel admin
├── run_local.py                        # Lanzador local con detección de puerto y hot-reload
├── start_local.bat / start_local.ps1   # Lanzadores 1-clic para Windows
├── requirements.txt                    # Dependencias de ejecución
├── requirements-dev.txt                # Dependencias de pruebas y linting (pytest, ruff)
├── pyproject.toml                      # Configuración de pytest y ruff
├── .env.example                        # Plantilla documentada de variables de entorno
├── LICENSE / SECURITY.md / CONTRIBUTING.md
├── README.md / README.en.md / README.fr.md
│
├── .github/
│   ├── workflows/ci.yml                # CI en GitHub Actions (Python 3.10 y 3.12: ruff + pytest)
│   ├── PULL_REQUEST_TEMPLATE.md
│   └── ISSUE_TEMPLATE/
├── config/
│   └── forum_sources.example.json      # Plantilla para configurar Foroactivo / Dropbox / Gesliga
├── docs/
│   ├── badges/                         # Badges SVG con banderas para el selector de idioma
│   └── screenshots/                    # Capturas oficiales de la interfaz para el README
├── core/                               # Servicios modulares (Python 3.10+)
│   ├── site_config_service.py          # Nombre de liga dinámico y carga segura de .env
│   ├── demo_service.py                 # Generador de Demo Ficticia (Liga + Copa) y reset a blanco
│   ├── kit_service.py                  # 32 camisetas genéricas e importador 1 a 1 / ZIP
│   ├── shield_generator.py             # 32 escudos ficticios generados con Pillow
│   ├── team_service.py                 # Alta de clubes (.txt), escudos online y directorio
│   ├── competition_service.py          # Hub dinámico de competiciones, plantillas y cuadros
│   ├── forum_service.py                # Sincronización opcional configurable con foro y Dropbox
│   ├── season_service.py               # Gestión multitemporada y palmarés
│   ├── parser/ & parser_reporte/       # Parsers de archivos y actas oficiales ESMS
│   └── ...                             # Carrusel, prensa, scouting, fair play, récords, etc.
├── data/
│   ├── site_config.json                # Identidad del portal (editable en /admin)
│   ├── equipos_custom.json             # Clubes activos
│   ├── competition_templates.json      # Plantillas reutilizables de formato
│   └── caras_aprobadas.json            # Validación QA de retratos locales
├── scripts/
│   ├── demo_manager.py                 # CLI para activar (--load), consultar (--status) o vaciar (--reset) la demo
│   └── descargar_caras.py              # CLI opcional para descargar retratos en local
├── static/
│   ├── escudos/default.png             # Escudo de respaldo (escudos subidos ignorados en Git)
│   ├── escudos_ficticios/              # 32 escudos ficticios incluidos
│   ├── camisetas_genericas/            # 32 camisetas genéricas (16 locales + 16 visitantes)
│   ├── audio/events/                   # Efectos de audio libres de derechos para el carrusel
│   ├── trofeos/ & posicion/            # Iconografía de trofeos y posiciones
│   ├── css/ & *.js                     # Hojas de estilo y scripts del portal
│   ├── jugadores/default.png           # Avatar genérico por defecto (fotos locales ignoradas en Git)
│   └── camisetas/                      # Carpeta vacía por defecto e ignorada en Git
├── templates/                          # Plantillas Jinja2 del portal público y administración
├── competiciones/ & presupuestos/      # Carpetas de datos ESMS (vacías por defecto)
└── tests/
    └── test_visual_esms.py             # Suite automatizada pytest
```

### Rutas y Endpoints Principales

| Grupo | Rutas Clave |
| :--- | :--- |
| **Portal y Competiciones** | `/`, `/inicio`, `/competiciones`, `/primera`, `/segunda`, `/coparey`, `/federacion`, `/regional`, `/supercopa`, `/competicion/<slug>` |
| **Actas, Carrusel y Prensa** | `/reporte/<comp>/<ronda>/<partido>`, `/carrusel-en-vivo`, `/prensa`, `/calendario` |
| **Plantillas, Scouting y Análisis** | `/equipo/<cod>`, `/buscador`, `/comparador`, `/scouting`, `/transferlab`, `/calculadora-liga`, `/simulador`, `/alineaciones` |
| **Economía, Historia y Selecciones** | `/presupuesto/<cod>`, `/fair-play`, `/mercado`, `/desarrollo`, `/retiradas`, `/managers`, `/records`, `/premios`, `/palmares`, `/convocatoria` |
| **Panel de Administración** | `/admin`, `/admin/equipos`, `/admin/camisetas`, `/admin/enlaces`, `/admin/competiciones`, `/admin/calendario`, `/admin/sorteo-copas`, `/admin/caras/inspector` |
| **APIs de Gestión (`@admin_required`)** | `POST /api/admin/site-config`, `POST /api/admin/demo/cargar`, `POST /api/admin/demo/restablecer`, `POST /api/admin/camisetas/subir`, `POST /api/admin/camisetas/zip-aplicar`, `GET/POST /api/admin/forum-sources` |

---

## 🧪 Pruebas y Calidad de Código

```bash
pip install -r requirements-dev.txt

# Comprobación estática (Ruff)
ruff check .

# Suite completa de pruebas (seguridad, marca dinámica, modo blanco, camisetas, enlaces y demo)
pytest -v
```

---

## 🔐 Seguridad Integrada

- **Registro único y cierre `404`**: en instalaciones limpias sin cuenta de administrador, el primer acceso a `/admin` abre el registro único (`/admin/setup`), guarda la contraseña cifrada (hash Werkzeug) en `data/admin_credentials.json` (ignorado en Git) y bloquea permanentemente el formulario con error `404` tras crear la cuenta.
- **Sin credenciales ni secretos en el código**: `SECRET_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH` y `ANALYTICS_SALT` se cargan mediante variables de entorno (`.env` excluido en `.gitignore`).
- **Control de acceso estricto y cabeceras defensivas**: todas las vistas `/admin/*` y endpoints de escritura/recarga aplican `@admin_required`, con protección contra *Path Traversal*, *SSRF*, *Open Redirect* y cabeceras HTTP de seguridad (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).
- **Cookies seguras y límites de subida**: `HttpOnly`, `SameSite=Lax`, `Secure` configurable para HTTPS, límite `MAX_CONTENT_LENGTH` (32 MB) y validación anti *Zip Slip* y anti *zip bomb* en todas las importaciones `.zip`.
- **Aislamiento de datos privados**: `data/forum_sources.json`, `data/analytics.db` y las imágenes subidas/descargadas localmente quedan fuera del control de versiones.

Consulta [SECURITY.md](SECURITY.md) para reportar vulnerabilidades y [CONTRIBUTING.md](CONTRIBUTING.md) si deseas colaborar.

---

## 📃 Licencia

Este proyecto se distribuye bajo la licencia **[MIT](LICENSE)**.  
Copyright © 2026 **ddomene**.
