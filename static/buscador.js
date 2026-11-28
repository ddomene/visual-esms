let jugadores = [];
let lista_filtrada = [];
let orden_actual = { columna: "pos", direccion: 1 };
let pagina_actual = 1;
let filas_por_pagina = 15;
let vista_actual = "scouting";
const activePresets = new Set(["all"]);
const selectedCompareKeys = [];
let isApplyingState = false;

const STORAGE_VIEW_KEY = "lfv_buscador_view";
const STORAGE_PERPAGE_KEY = "lfv_buscador_perpage";

const ETIQUETAS_ORDEN = {
    name: "Jugador",
    equipo: "Club",
    pos: "Posición y Atributos de Rol",
    age: "Edad",
    nat: "Nacionalidad",
    st: "ST (Portería)",
    tk: "TK (Defensa)",
    ps: "PS (Pase)",
    sh: "SH (Tiro)",
    kab: "KAb",
    tab: "TAb",
    pab: "PAb",
    sab: "SAb",
    gam: "Partidos Jugados",
    potencial: "Potencial",
    salario: "Salario 1/2 Temp.",
    salario_anual: "Salario Anual",
    media: "Media ESMS",
    min: "Minutos",
    gls: "Goles",
    ass: "Asistencias",
    ga90: "G+A / 90 min",
    mom: "MVP Partido (MOM)",
    fit: "Forma Física (Fit %)",
    dp: "Disciplina (DP)"
};

/**
 * Criterio oficial de ordenación por rol/posición:
 * - Porteros (GK): 1º ST, 2º KAb.
 * - Defensas (DF): 1º TK, 2º PS, 3º SH, 4º TAb, 5º PAb, 6º SAb.
 * - Medios defensivos (DM): 1º PS, 2º TK, 3º SH, 4º PAb, 5º TAb, 6º SAb.
 * - Medios (MF): 1º PS, 2º la más alta entre TK o SH, 3º la menor entre TK o SH, 4º PAb, 5º mayor(TAb, SAb), 6º menor(TAb, SAb).
 * - Medios ofensivos (AM): 1º PS, 2º SH, 3º TK, 4º PAb, 5º SAb, 6º TAb.
 * - Delanteros (FW): 1º SH, 2º PS, 3º TK, 4º SAb, 5º PAb, 6º TAb.
 */
function compararPorRolEspecifico(a, b) {
    const posA = (a.pos || "").trim().toUpperCase();
    const posB = (b.pos || "").trim().toUpperCase();

    // 1) PORTEROS (GK): primero ST, luego KAb
    if (posA === "GK" && posB === "GK") {
        const stA = Number(a.st) || 0, stB = Number(b.st) || 0;
        if (stB !== stA) return stB - stA;
        const kabA = Number(a.kab) || 0, kabB = Number(b.kab) || 0;
        if (kabB !== kabA) return kabB - kabA;
        return (Number(b.potencial) || 0) - (Number(a.potencial) || 0);
    }

    // 2) DEFENSAS (DF): primero TK, 2º PS, 3º SH, 4º TAb, 5º PAb, 6º SAb
    const esDefA = ["DF", "CB", "LB", "RB"].includes(posA);
    const esDefB = ["DF", "CB", "LB", "RB"].includes(posB);
    if (esDefA && esDefB) {
        const tkA = Number(a.tk) || 0, tkB = Number(b.tk) || 0;
        if (tkB !== tkA) return tkB - tkA;
        const psA = Number(a.ps) || 0, psB = Number(b.ps) || 0;
        if (psB !== psA) return psB - psA;
        const shA = Number(a.sh) || 0, shB = Number(b.sh) || 0;
        if (shB !== shA) return shB - shA;
        const tabA = Number(a.tab) || 0, tabB = Number(b.tab) || 0;
        if (tabB !== tabA) return tabB - tabA;
        const pabA = Number(a.pab) || 0, pabB = Number(b.pab) || 0;
        if (pabB !== pabA) return pabB - pabA;
        const sabA = Number(a.sab) || 0, sabB = Number(b.sab) || 0;
        if (sabB !== sabA) return sabB - sabA;
        return (Number(b.potencial) || 0) - (Number(a.potencial) || 0);
    }

    // 3) MEDIOS DEFENSIVOS (DM): primero PS, 2º TK, 3º SH, 4º PAb, 5º TAb, 6º SAb
    if (posA === "DM" && posB === "DM") {
        const psA = Number(a.ps) || 0, psB = Number(b.ps) || 0;
        if (psB !== psA) return psB - psA;
        const tkA = Number(a.tk) || 0, tkB = Number(b.tk) || 0;
        if (tkB !== tkA) return tkB - tkA;
        const shA = Number(a.sh) || 0, shB = Number(b.sh) || 0;
        if (shB !== shA) return shB - shA;
        const pabA = Number(a.pab) || 0, pabB = Number(b.pab) || 0;
        if (pabB !== pabA) return pabB - pabA;
        const tabA = Number(a.tab) || 0, tabB = Number(b.tab) || 0;
        if (tabB !== tabA) return tabB - tabA;
        const sabA = Number(a.sab) || 0, sabB = Number(b.sab) || 0;
        if (sabB !== sabA) return sabB - sabA;
        return (Number(b.potencial) || 0) - (Number(a.potencial) || 0);
    }

    // 4) MEDIOS (MF): primero PS, 2º mayor(TK, SH), 3º menor(TK, SH), 4º PAb, 5º mayor(TAb, SAb), 6º menor(TAb, SAb)
    const esMedA = ["MF", "CM", "LM", "RM"].includes(posA);
    const esMedB = ["MF", "CM", "LM", "RM"].includes(posB);
    if (esMedA && esMedB) {
        const psA = Number(a.ps) || 0, psB = Number(b.ps) || 0;
        if (psB !== psA) return psB - psA;

        const tkA = Number(a.tk) || 0, shA = Number(a.sh) || 0;
        const tkB = Number(b.tk) || 0, shB = Number(b.sh) || 0;
        const maxB = Math.max(tkB, shB), maxA = Math.max(tkA, shA);
        if (maxB !== maxA) return maxB - maxA;

        const minB = Math.min(tkB, shB), minA = Math.min(tkA, shA);
        if (minB !== minA) return minB - minA;

        const pabA = Number(a.pab) || 0, pabB = Number(b.pab) || 0;
        if (pabB !== pabA) return pabB - pabA;

        const tabA = Number(a.tab) || 0, sabA = Number(a.sab) || 0;
        const tabB = Number(b.tab) || 0, sabB = Number(b.sab) || 0;
        const maxAbB = Math.max(tabB, sabB), maxAbA = Math.max(tabA, sabA);
        if (maxAbB !== maxAbA) return maxAbB - maxAbA;

        const minAbB = Math.min(tabB, sabB), minAbA = Math.min(tabA, sabA);
        if (minAbB !== minAbA) return minAbB - minAbA;

        return (Number(b.potencial) || 0) - (Number(a.potencial) || 0);
    }

    // 5) MEDIOS OFENSIVOS (AM): primero PS, 2º SH, 3º TK, 4º PAb, 5º SAb, 6º TAb
    const esMedOfA = ["AM", "RW", "LW", "CAM"].includes(posA);
    const esMedOfB = ["AM", "RW", "LW", "CAM"].includes(posB);
    if (esMedOfA && esMedOfB) {
        const psA = Number(a.ps) || 0, psB = Number(b.ps) || 0;
        if (psB !== psA) return psB - psA;
        const shA = Number(a.sh) || 0, shB = Number(b.sh) || 0;
        if (shB !== shA) return shB - shA;
        const tkA = Number(a.tk) || 0, tkB = Number(b.tk) || 0;
        if (tkB !== tkA) return tkB - tkA;
        const pabA = Number(a.pab) || 0, pabB = Number(b.pab) || 0;
        if (pabB !== pabA) return pabB - pabA;
        const sabA = Number(a.sab) || 0, sabB = Number(b.sab) || 0;
        if (sabB !== sabA) return sabB - sabA;
        const tabA = Number(a.tab) || 0, tabB = Number(b.tab) || 0;
        if (tabB !== tabA) return tabB - tabA;
        return (Number(b.potencial) || 0) - (Number(a.potencial) || 0);
    }

    // 6) DELANTEROS (FW): primero SH, 2º PS, 3º TK, 4º SAb, 5º PAb, 6º TAb
    const esDelA = ["FW", "ST", "CF"].includes(posA);
    const esDelB = ["FW", "ST", "CF"].includes(posB);
    if (esDelA && esDelB) {
        const shA = Number(a.sh) || 0, shB = Number(b.sh) || 0;
        if (shB !== shA) return shB - shA;
        const psA = Number(a.ps) || 0, psB = Number(b.ps) || 0;
        if (psB !== psA) return psB - psA;
        const tkA = Number(a.tk) || 0, tkB = Number(b.tk) || 0;
        if (tkB !== tkA) return tkB - tkA;
        const sabA = Number(a.sab) || 0, sabB = Number(b.sab) || 0;
        if (sabB !== sabA) return sabB - sabA;
        const pabA = Number(a.pab) || 0, pabB = Number(b.pab) || 0;
        if (pabB !== pabA) return pabB - pabA;
        const tabA = Number(a.tab) || 0, tabB = Number(b.tab) || 0;
        if (tabB !== tabA) return tabB - tabA;
        return (Number(b.potencial) || 0) - (Number(a.potencial) || 0);
    }

    // Jerarquía táctica entre demarcaciones diferentes
    function jerarquiaPos(p) {
        if (p === "GK") return 1;
        if (["DF", "CB", "LB", "RB"].includes(p)) return 2;
        if (p === "DM") return 3;
        if (["MF", "CM", "LM", "RM"].includes(p)) return 4;
        if (["AM", "RW", "LW", "CAM"].includes(p)) return 5;
        if (["FW", "ST", "CF"].includes(p)) return 6;
        return 99;
    }

    const jA = jerarquiaPos(posA);
    const jB = jerarquiaPos(posB);
    if (jA !== jB) return jA - jB;

    return (Number(b.potencial) || 0) - (Number(a.potencial) || 0);
}

function escHtml(val) {
    return String(val ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function playerKey(j) {
    return `${j.equipo_id || ""}::${j.name || ""}`;
}

function findPlayerByKey(key) {
    return jugadores.find(j => playerKey(j) === key) || null;
}

function calcGA90(j) {
    const min = Number(j.min) || 0;
    if (min < 90) return 0;
    return (((Number(j.gls) || 0) + (Number(j.ass) || 0)) * 90) / min;
}

function getSortVal(j, col) {
    if (col === "ga90") return calcGA90(j);
    return j[col];
}

function getActiveLimit() {
    const limitSelect = document.getElementById("f_limit");
    return limitSelect ? parseInt(limitSelect.value, 10) || 0 : 0;
}

function renderTableHeader() {
    const thead = document.getElementById("tabla-head");
    const table = document.getElementById("tabla-buscador");
    if (!thead || !table) return;

    table.classList.toggle("is-compact", vista_actual === "compact");

    if (vista_actual === "perf") {
        thead.innerHTML = `
            <tr>
                <th class="text-center" style="width: 72px;" title="Ranking y preselección para comparador rápido"># / Cmp</th>
                <th class="ordenable col-player-sticky" data-col="name" style="min-width: 215px;">Jugador / Rol</th>
                <th class="ordenable" data-col="equipo" style="min-width: 175px;">Club / División</th>
                <th class="ordenable text-center" data-col="pos" style="width: 60px;">Pos</th>
                <th class="ordenable text-center" data-col="age" style="width: 58px;">Edad</th>
                <th class="ordenable text-center" data-col="media" style="width: 68px;" title="Media ESMS">Media</th>
                <th class="ordenable text-center" data-col="min" style="width: 72px;" title="Minutos disputados">Min</th>
                <th class="ordenable text-center" data-col="gam" style="width: 58px;" title="Partidos jugados">PJ</th>
                <th class="ordenable text-center" data-col="gls" style="width: 56px;" title="Goles">G</th>
                <th class="ordenable text-center" data-col="ass" style="width: 56px;" title="Asistencias">A</th>
                <th class="ordenable text-center" data-col="ga90" style="width: 82px;" title="Goles + Asistencias por cada 90 min (mín. 90 min)">G+A/90'</th>
                <th class="ordenable text-center" data-col="mom" style="width: 62px;" title="Premios MVP de partido (MOM)">MOM</th>
                <th class="ordenable text-center" data-col="fit" style="width: 68px;" title="Estado físico actual (%)">Fit %</th>
                <th class="ordenable text-center" data-col="dp" style="width: 56px;" title="Puntos disciplinarios (DP)">DP</th>
                <th class="ordenable text-center" data-col="potencial" style="width: 92px;" title="Potencial total ESMS">Potencial</th>
                <th class="ordenable text-end" data-col="salario_anual" style="width: 118px; padding-right: 16px;" title="Salario anual estimado (2x media temp.)">Sal. Anual</th>
            </tr>
        `;
    } else {
        thead.innerHTML = `
            <tr>
                <th class="text-center" style="width: 72px;" title="Ranking y preselección para comparador rápido"># / Cmp</th>
                <th class="ordenable col-player-sticky" data-col="name" style="min-width: 215px;">Jugador / Rol</th>
                <th class="ordenable" data-col="equipo" style="min-width: 175px;">Club / División</th>
                <th class="ordenable text-center" data-col="pos" style="width: 60px;" title="Ordenar por Posición y atributos específicos del rol (GK: ST>KAb, DF: TK>PS>SH>TAb>PAb>SAb, DM: PS>TK>SH>PAb>TAb>SAb, MF: PS>TK/SH>PAb>TAb/SAb, AM: PS>SH>TK>PAb>SAb>TAb, FW: SH>PS>TK>SAb>PAb>TAb)">Pos</th>
                <th class="ordenable text-center" data-col="age" style="width: 58px;">Edad</th>
                <th class="ordenable text-center" data-col="nat" style="width: 72px;">Nac</th>
                <th class="ordenable text-center th-attr-st" data-col="st" style="width: 50px;" title="Portería (Shot Stopping)">ST</th>
                <th class="ordenable text-center th-attr-tk" data-col="tk" style="width: 50px;" title="Defensa (Tackling)">TK</th>
                <th class="ordenable text-center th-attr-ps" data-col="ps" style="width: 50px;" title="Pase (Passing)">PS</th>
                <th class="ordenable text-center th-attr-sh" data-col="sh" style="width: 50px;" title="Tiro (Shooting)">SH</th>
                <th class="ordenable text-center" data-col="kab" style="width: 62px;" title="Experiencia acumulada en Portería (0-999)">KAb</th>
                <th class="ordenable text-center" data-col="tab" style="width: 62px;" title="Experiencia acumulada en Defensa (0-999)">TAb</th>
                <th class="ordenable text-center" data-col="pab" style="width: 62px;" title="Experiencia acumulada en Pase (0-999)">PAb</th>
                <th class="ordenable text-center" data-col="sab" style="width: 62px;" title="Experiencia acumulada en Tiro (0-999)">SAb</th>
                <th class="ordenable text-center" data-col="gam" style="width: 96px;" title="Partidos Jugados / Goles / Asistencias">PJ / G / A</th>
                <th class="ordenable text-center" data-col="potencial" style="width: 96px;" title="Potencial total ESMS">Potencial</th>
                <th class="ordenable text-end" data-col="salario" style="width: 135px; padding-right: 16px;" title="Salario por media temporada y escala">Salario 1/2 T.</th>
            </tr>
        `;
    }

    actualizar_flechas(orden_actual.columna);
}

async function cargar() {
    try {
        const res = await fetch("/api/jugadores");
        jugadores = await res.json();
        const kpiTotal = document.getElementById("kpi-total");
        if (kpiTotal) kpiTotal.textContent = jugadores.length;

        initPreferencesAndUrl();
        renderTableHeader();
        syncPresetsFromInputs();
        filtrar(false);
    } catch (err) {
        console.error("Error cargando jugadores:", err);
        const tbody = document.getElementById("resultados");
        const colspan = vista_actual === "perf" ? 16 : 17;
        if (tbody) {
            tbody.innerHTML = `
                <tr>
                    <td colspan="${colspan}" class="text-center py-5 text-danger fw-bold">
                        <i class="fa-solid fa-triangle-exclamation me-2"></i> No se pudo cargar la base de datos de jugadores.
                    </td>
                </tr>`;
        }
    }
}

function initPreferencesAndUrl() {
    isApplyingState = true;
    try {
        const savedView = localStorage.getItem(STORAGE_VIEW_KEY);
        if (savedView && ["scouting", "perf", "compact"].includes(savedView)) {
            vista_actual = savedView;
        }
        const savedPer = parseInt(localStorage.getItem(STORAGE_PERPAGE_KEY) || "", 10);
        if ([15, 25, 50, 100].includes(savedPer)) {
            filas_por_pagina = savedPer;
        }
        readStateFromUrl();

        document.querySelectorAll(".bs-view-tab").forEach(btn => {
            btn.classList.toggle("active", btn.dataset.view === vista_actual);
        });
        const selPer = document.getElementById("f_per_page");
        if (selPer) selPer.value = String(filas_por_pagina);
    } finally {
        isApplyingState = false;
    }
}

const URL_FIELD_MAP = [
    ["q", "f_nombre"],
    ["nat", "f_nat"],
    ["eq", "f_equipo"],
    ["pos", "f_pos"],
    ["div", "f_div"],
    ["esc", "f_escala"],
    ["age_min", "f_age_min"],
    ["age_max", "f_age_max"],
    ["pot_min", "f_pot_min"],
    ["pot_max", "f_pot_max"],
    ["sal_min", "f_sal_min"],
    ["sal_max", "f_sal_max"],
    ["sec_min", "f_sec_min"],
    ["sec_max", "f_sec_max"],
    ["st_min", "f_st_min"],
    ["st_max", "f_st_max"],
    ["tk_min", "f_tk_min"],
    ["tk_max", "f_tk_max"],
    ["ps_min", "f_ps_min"],
    ["ps_max", "f_ps_max"],
    ["sh_min", "f_sh_min"],
    ["sh_max", "f_sh_max"],
    ["min", "f_min_min"],
    ["media", "f_media_min"],
    ["limit", "f_limit"]
];

function readStateFromUrl() {
    const params = new URLSearchParams(window.location.search);
    for (const [paramKey, elemId] of URL_FIELD_MAP) {
        const val = params.get(paramKey);
        const el = document.getElementById(elemId);
        if (val !== null && el) {
            el.value = val;
        }
    }
    const dispParam = params.get("disp");
    const dispEl = document.getElementById("f_disp");
    if (dispEl && dispParam === "1") dispEl.checked = true;

    const viewParam = params.get("view");
    if (viewParam && ["scouting", "perf", "compact"].includes(viewParam)) {
        vista_actual = viewParam;
    }
    const perParam = parseInt(params.get("per") || "", 10);
    if ([15, 25, 50, 100].includes(perParam)) {
        filas_por_pagina = perParam;
    }
    const sortParam = params.get("sort");
    if (sortParam && ETIQUETAS_ORDEN[sortParam]) {
        orden_actual.columna = sortParam;
    }
    const dirParam = params.get("dir");
    if (dirParam === "asc") orden_actual.direccion = 1;
    else if (dirParam === "desc") orden_actual.direccion = -1;

    const pageParam = parseInt(params.get("p") || "", 10);
    if (!Number.isNaN(pageParam) && pageParam >= 1) {
        pagina_actual = pageParam;
    }
}

function writeStateToUrl() {
    if (isApplyingState) return;
    const params = new URLSearchParams();

    for (const [paramKey, elemId] of URL_FIELD_MAP) {
        const el = document.getElementById(elemId);
        if (!el) continue;
        const val = (el.value || "").trim();
        if (elemId === "f_limit") {
            if (val && val !== "0") params.set(paramKey, val);
        } else if (val !== "") {
            params.set(paramKey, val);
        }
    }
    const dispEl = document.getElementById("f_disp");
    if (dispEl && dispEl.checked) params.set("disp", "1");

    if (vista_actual !== "scouting") params.set("view", vista_actual);
    if (filas_por_pagina !== 15) params.set("per", String(filas_por_pagina));
    if (orden_actual.columna !== "pos" || orden_actual.direccion !== 1) {
        params.set("sort", orden_actual.columna);
        params.set("dir", orden_actual.direccion === 1 ? "asc" : "desc");
    }
    if (pagina_actual > 1) params.set("p", String(pagina_actual));

    const qs = params.toString();
    const nextUrl = window.location.pathname + (qs ? `?${qs}` : "");
    window.history.replaceState(null, "", nextUrl);
}

// Ordenación al hacer clic en cabeceras (delegación para soportar cambio de columnas)
const tablaHead = document.getElementById("tabla-head");
if (tablaHead) {
    tablaHead.addEventListener("click", ev => {
        const th = ev.target.closest("th.ordenable");
        if (th && th.dataset.col) {
            ordenar(th.dataset.col);
        }
    });
}

function ordenar(col) {
    if (orden_actual.columna === col) {
        orden_actual.direccion *= -1;
    } else {
        orden_actual.columna = col;
        orden_actual.direccion = ["name", "equipo", "nat", "pos"].includes(col) ? 1 : -1;
    }

    pagina_actual = 1;
    actualizar_flechas(col);
    writeStateToUrl();
    aplicarOrdenYMostrar();
}

function actualizar_flechas(columna) {
    document.querySelectorAll("#tabla-head th.ordenable")
        .forEach(th => th.classList.remove("asc", "desc"));

    const th = document.querySelector(`#tabla-head th[data-col="${columna}"]`);
    if (th) {
        th.classList.add(orden_actual.direccion === 1 ? "asc" : "desc");
    }

    const label = document.getElementById("active-sort-label");
    if (label) {
        let nombreCol = ETIQUETAS_ORDEN[columna] || columna;
        const vPos = leerVal("f_pos");
        if (columna === "pos") {
            if (vPos === "GK") nombreCol = "Rol Portero (1º ST, 2º KAb)";
            else if (vPos === "DF") nombreCol = "Rol Defensa (1º TK, 2º PS, 3º SH, 4º TAb, 5º PAb, 6º SAb)";
            else if (vPos === "DM") nombreCol = "Rol Medio Defensivo (1º PS, 2º TK, 3º SH, 4º PAb, 5º TAb, 6º SAb)";
            else if (vPos === "MF") nombreCol = "Rol Medio (1º PS, 2º-3º TK/SH, 4º PAb, 5º-6º TAb/SAb)";
            else if (vPos === "AM") nombreCol = "Rol Medio Ofensivo (1º PS, 2º SH, 3º TK, 4º PAb, 5º SAb, 6º TAb)";
            else if (vPos === "ALL_MF") nombreCol = "Eje Medio (DM → MF → AM)";
            else if (vPos === "FW") nombreCol = "Rol Delantero (1º SH, 2º PS, 3º TK, 4º SAb, 5º PAb, 6º TAb)";
            else nombreCol = "Posición y Atributos de Rol";
        }
        const flecha = orden_actual.direccion === 1 ? "▲" : "▼";
        label.innerHTML = `Ordenado por: <strong>${escHtml(nombreCol)} (${flecha})</strong>`;
    }
}

function aplicarOrdenYMostrar() {
    const col = orden_actual.columna;
    const dir = orden_actual.direccion;

    if (col === "pos") {
        lista_filtrada.sort((a, b) => {
            const cmp = compararPorRolEspecifico(a, b);
            return dir === 1 ? cmp : -cmp;
        });
    } else if (col) {
        lista_filtrada.sort((a, b) => {
            let x = getSortVal(a, col);
            let y = getSortVal(b, col);

            if (typeof x === "string") x = x.toLowerCase();
            if (typeof y === "string") y = y.toLowerCase();

            if (x < y) return -1 * dir;
            if (x > y) return 1 * dir;

            const cmpRol = compararPorRolEspecifico(a, b);
            if (cmpRol !== 0) return cmpRol;

            return (b.potencial || 0) - (a.potencial || 0);
        });
    }

    actualizarKPIs(lista_filtrada);
    mostrar(lista_filtrada);
}

function actualizarKPIs(lista) {
    const totalFiltrados = lista.length;
    const elCount = document.getElementById("kpi-count");
    if (elCount) elCount.textContent = totalFiltrados;

    const clubesUnicos = new Set(lista.map(j => j.equipo_id || j.equipo)).size;
    const elClubsSub = document.getElementById("kpi-clubs-sub");
    if (elClubsSub) elClubsSub.textContent = `${clubesUnicos} clubes representados`;

    let countGK = 0, countDF = 0, countMF = 0, countFW = 0;
    lista.forEach(j => {
        const p = (j.pos || "").toUpperCase();
        if (p === "GK") countGK++;
        else if (p === "DF") countDF++;
        else if (["DM", "MF", "AM"].includes(p)) countMF++;
        else if (p === "FW") countFW++;
    });

    const elGK = document.getElementById("count-gk");
    const elDF = document.getElementById("count-df");
    const elMF = document.getElementById("count-mf");
    const elFW = document.getElementById("count-fw");
    if (elGK) elGK.textContent = countGK;
    if (elDF) elDF.textContent = countDF;
    if (elMF) elMF.textContent = countMF;
    if (elFW) elFW.textContent = countFW;

    const activePos = leerVal("f_pos");
    document.querySelectorAll(".pos-count-pill[data-pos-pill]").forEach(pill => {
        pill.classList.toggle("is-filtered", pill.dataset.posPill === activePos);
    });

    const elMvpLink = document.getElementById("kpi-mvp-link");
    if (totalFiltrados === 0) {
        ["kpi-pot-avg", "kpi-pot-max", "kpi-age-avg", "kpi-u23-count", "kpi-sal-avg", "kpi-mvp-name", "kpi-mvp-meta"].forEach(id => {
            const el = document.getElementById(id);
            if (el) el.textContent = "—";
        });
        if (elMvpLink) {
            elMvpLink.href = "#";
            elMvpLink.style.pointerEvents = "none";
            elMvpLink.setAttribute("aria-disabled", "true");
        }
        return;
    }

    let sumPot = 0, maxPot = 0, sumAge = 0, u23Count = 0, sumSal = 0;
    let mvp = lista[0];

    for (const j of lista) {
        const pot = Number(j.potencial) || 0;
        const age = Number(j.age) || 0;
        const sal = Number(j.salario) || 0;

        sumPot += pot;
        if (pot > maxPot) maxPot = pot;
        if (pot > (Number(mvp.potencial) || 0)) mvp = j;

        sumAge += age;
        if (age <= 23) u23Count++;
        sumSal += sal;
    }

    const elPotAvg = document.getElementById("kpi-pot-avg");
    const elPotMax = document.getElementById("kpi-pot-max");
    const elAgeAvg = document.getElementById("kpi-age-avg");
    const elU23 = document.getElementById("kpi-u23-count");
    const elSalAvg = document.getElementById("kpi-sal-avg");
    const elMvpName = document.getElementById("kpi-mvp-name");
    const elMvpMeta = document.getElementById("kpi-mvp-meta");

    if (elPotAvg) elPotAvg.textContent = (sumPot / totalFiltrados).toFixed(2);
    if (elPotMax) elPotMax.textContent = maxPot.toFixed(2);
    if (elAgeAvg) elAgeAvg.textContent = (sumAge / totalFiltrados).toFixed(1);
    if (elU23) elU23.textContent = u23Count;
    if (elSalAvg) elSalAvg.textContent = (sumSal / totalFiltrados).toFixed(2);

    if (elMvpName && mvp) {
        elMvpName.textContent = mvp.name_clean || mvp.name;
    }
    if (elMvpMeta && mvp) {
        elMvpMeta.innerHTML = `<span class="text-warning fw-bold">${Number(mvp.potencial).toFixed(2)} pts</span> · ${escHtml(mvp.equipo)} (${escHtml(mvp.pos)})`;
    }
    if (elMvpLink && mvp && mvp.equipo_id) {
        elMvpLink.href = `/jugador/${encodeURIComponent(mvp.equipo_id)}/${encodeURIComponent(mvp.name)}`;
        elMvpLink.style.pointerEvents = "";
        elMvpLink.removeAttribute("aria-disabled");
    }
}

function claseAtributo(valor, nombreStat, j) {
    const p = (j.pos || "").toUpperCase();
    const stats = [
        { k: "st", v: j.st },
        { k: "tk", v: j.tk },
        { k: "ps", v: j.ps },
        { k: "sh", v: j.sh }
    ].sort((a, b) => b.v - a.v);

    if (stats[0].k === nombreStat) return "stat-box stat-primary";
    if (stats[1].k === nombreStat && valor >= 5 && p !== "GK") return "stat-box stat-secondary";
    if (valor >= 5) return "stat-box stat-high";
    return "stat-box";
}

function renderAbCell(val) {
    const num = Number(val) || 0;
    const pct = Math.min(100, Math.max(0, Math.round((num / 1000) * 100)));
    const colorBar = num >= 800 ? "#10b981" : (num >= 500 ? "#3b82f6" : "#94a3b8");
    return `
        <div class="ab-cell">
            <span>${num}</span>
            <div class="ab-bar-track">
                <div class="ab-bar-fill" style="width:${pct}%;background:${colorBar};"></div>
            </div>
        </div>
    `;
}

function irAPagina(numPagina) {
    pagina_actual = numPagina;
    writeStateToUrl();
    mostrar(lista_filtrada);
    const tablaContainer = document.querySelector(".tm-table-container");
    if (tablaContainer) {
        const rect = tablaContainer.getBoundingClientRect();
        if (rect.top < 0) {
            tablaContainer.scrollIntoView({ behavior: "smooth", block: "start" });
        }
    }
}

function renderizarPaginacion(totalRegistros, totalPaginas, inicio, fin) {
    const infoEl = document.getElementById("paginacion-info");
    const controlesEl = document.getElementById("paginacion-controles");

    if (infoEl) {
        if (totalRegistros === 0) {
            infoEl.innerHTML = `Mostrando <strong>0</strong> de <strong>0</strong> jugadores`;
        } else {
            infoEl.innerHTML = `Mostrando <strong>${inicio + 1} - ${fin}</strong> de <strong>${totalRegistros}</strong> jugadores · Página <strong>${pagina_actual}</strong> de <strong>${totalPaginas}</strong>`;
        }
    }

    if (!controlesEl) return;
    controlesEl.innerHTML = "";

    if (totalRegistros === 0 || totalPaginas <= 1) {
        return;
    }

    const crearBoton = (html, targetPage, disabled = false, active = false, title = "") => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "tm-page-btn" + (active ? " active" : "");
        btn.innerHTML = html;
        btn.disabled = disabled;
        if (title) btn.title = title;
        if (!disabled && !active) {
            btn.addEventListener("click", () => irAPagina(targetPage));
        }
        return btn;
    };

    controlesEl.appendChild(crearBoton('<i class="fa-solid fa-angles-left"></i>', 1, pagina_actual === 1, false, "Primera página"));
    controlesEl.appendChild(crearBoton('<i class="fa-solid fa-angle-left"></i> Ant.', pagina_actual - 1, pagina_actual === 1, false, "Página anterior"));

    const paginas = [];
    const delta = 2;
    const left = Math.max(2, pagina_actual - delta);
    const right = Math.min(totalPaginas - 1, pagina_actual + delta);

    paginas.push(1);
    if (left > 2) paginas.push("...");
    for (let i = left; i <= right; i++) paginas.push(i);
    if (right < totalPaginas - 1) paginas.push("...");
    if (totalPaginas > 1) paginas.push(totalPaginas);

    paginas.forEach(p => {
        if (p === "...") {
            const span = document.createElement("span");
            span.className = "tm-page-ellipsis";
            span.textContent = "…";
            controlesEl.appendChild(span);
        } else {
            controlesEl.appendChild(crearBoton(String(p), p, false, p === pagina_actual, `Ir a página ${p}`));
        }
    });

    controlesEl.appendChild(crearBoton('Sig. <i class="fa-solid fa-angle-right"></i>', pagina_actual + 1, pagina_actual === totalPaginas, false, "Página siguiente"));
    controlesEl.appendChild(crearBoton('<i class="fa-solid fa-angles-right"></i>', totalPaginas, pagina_actual === totalPaginas, false, "Última página"));
}

function getPosStyles(pos) {
    const p = (pos || "MF").toUpperCase();
    if (p === "GK") return { clasePos: "bg-gk", avatarRing: "avatar-ring-gk" };
    if (["DF", "CB", "LB", "RB"].includes(p)) return { clasePos: "bg-df", avatarRing: "avatar-ring-df" };
    if (p === "DM") return { clasePos: "bg-dm", avatarRing: "avatar-ring-dm" };
    if (["MF", "CM", "RM", "LM"].includes(p)) return { clasePos: "bg-mf", avatarRing: "avatar-ring-mf" };
    if (["AM", "RW", "LW"].includes(p)) return { clasePos: "bg-am", avatarRing: "avatar-ring-am" };
    if (["FW", "ST"].includes(p)) return { clasePos: "bg-fw", avatarRing: "avatar-ring-fw" };
    return { clasePos: "bg-mf", avatarRing: "avatar-ring-mf" };
}

function getPotMeta(potVal) {
    const pot = Number(potVal) || 0;
    if (pot >= 16) return { potClass: "pot-elite", potIcon: `<i class="fa-solid fa-star" style="font-size:0.62rem;"></i>`, pot };
    if (pot >= 13) return { potClass: "pot-high", potIcon: "", pot };
    if (pot >= 10) return { potClass: "pot-mid", potIcon: "", pot };
    return { potClass: "pot-base", potIcon: "", pot };
}

function mostrar(lista) {
    const tbody = document.getElementById("resultados");
    if (!tbody) return;

    const limite = getActiveLimit();
    const recortada = (limite > 0 && lista.length > limite) ? lista.slice(0, limite) : lista;

    const totalRegistros = recortada.length;
    const totalPaginas = Math.max(1, Math.ceil(totalRegistros / filas_por_pagina));

    if (pagina_actual > totalPaginas) pagina_actual = totalPaginas;
    if (pagina_actual < 1) pagina_actual = 1;

    const inicio = (pagina_actual - 1) * filas_por_pagina;
    const fin = Math.min(inicio + filas_por_pagina, totalRegistros);
    const paginaItems = recortada.slice(inicio, fin);

    const badgeCount = document.getElementById("results-count-badge");
    if (badgeCount) {
        if (totalRegistros > 0) {
            badgeCount.textContent = `Mostrando ${inicio + 1}-${fin} de ${totalRegistros} jugadores`;
        } else {
            badgeCount.textContent = `0 jugadores`;
        }
    }

    renderizarPaginacion(totalRegistros, totalPaginas, inicio, fin);

    const colspan = vista_actual === "perf" ? 16 : 17;
    if (paginaItems.length === 0) {
        tbody.innerHTML = `
            <tr>
                <td colspan="${colspan}" class="text-center py-5 text-muted">
                    <i class="fa-solid fa-magnifying-glass fa-2x mb-2 text-secondary d-block"></i>
                    <span class="fw-bold text-dark">No se encontraron futbolistas con estos criterios de scouting.</span>
                    <div class="small mt-1">Prueba a ampliar los rangos de atributos o pulsa "Limpiar Todo".</div>
                </td>
            </tr>`;
        return;
    }

    const fragment = document.createDocumentFragment();

    paginaItems.forEach((j, idx) => {
        const tr = document.createElement("tr");
        const key = playerKey(j);
        const isCompared = selectedCompareKeys.includes(key);
        if (isCompared) tr.classList.add("is-compared");

        const p = j.pos ? j.pos.toUpperCase() : "MF";
        const { clasePos, avatarRing } = getPosStyles(p);

        const escudo = j.escudo || "https://placehold.co/22x22?text=Visual ESMS";
        const foto = j.foto || "/static/jugadores/default.png";
        const urlJugador = j.equipo_id ? `/jugador/${encodeURIComponent(j.equipo_id)}/${encodeURIComponent(j.name)}` : "#";
        const urlClub = j.equipo_id ? `/equipo/${encodeURIComponent(j.equipo_id)}` : "#";
        const nombreMostrar = escHtml(j.name_clean || j.name);
        const equipoMostrar = escHtml(j.equipo);
        const clubColor = /^#[0-9a-fA-F]{3,8}$/.test(j.color_club || "") ? j.color_club : "#0f172a";

        const { potClass, potIcon, pot } = getPotMeta(j.potencial);

        const divTag = j.division === 1
            ? `<span class="div-tag div-tag-1">1ª</span>`
            : `<span class="div-tag div-tag-2">2ª</span>`;

        const flagImg = j.flag
            ? `<img src="${escHtml(j.flag)}" alt="${escHtml(j.nat)}" class="flag-sm" onerror="this.style.display='none'">`
            : "";

        const escalaBadge = j.escala === "Secundaria"
            ? `<span class="escala-tag escala-sec" title="Escala Secundaria (Doble Habilidad: 2ª=${j.secundario})">2ªH</span>`
            : `<span class="escala-tag escala-pri" title="Escala Primaria">1ªH</span>`;

        let statusAlerts = "";
        if (j.inj > 0) {
            statusAlerts += `<span class="status-flag status-inj" title="Lesionado (${j.inj} sem.)"><i class="fa-solid fa-briefcase-medical"></i> ${j.inj}s</span>`;
        }
        if (j.sus > 0) {
            statusAlerts += `<span class="status-flag status-sus" title="Sancionado (${j.sus} part.)"><i class="fa-solid fa-square"></i> ${j.sus}p</span>`;
        }

        const rankNum = inicio + idx + 1;
        let rankClass = "rank-idx";
        if (rankNum === 1) rankClass = "rank-idx rank-top1";
        else if (rankNum === 2) rankClass = "rank-idx rank-top2";
        else if (rankNum === 3) rankClass = "rank-idx rank-top3";

        let ageClass = "age-pill age-prime";
        if (j.age <= 21) ageClass = "age-pill age-u21";
        else if (j.age <= 23) ageClass = "age-pill age-u23";
        else if (j.age >= 31) ageClass = "age-pill age-vet";

        const cmpBtnHtml = `
            <button type="button" class="btn-cmp-toggle ${isCompared ? "is-selected" : ""}" data-cmp-key="${escHtml(key)}" title="${isCompared ? "Quitar de comparativa" : "Añadir a comparativa (máx. 3)"}">
                <i class="fa-solid ${isCompared ? "fa-check" : "fa-plus"}"></i>
            </button>
        `;

        const playerCellHtml = `
            <td class="col-player-sticky">
                <div class="player-cell">
                    <span class="player-club-stripe" style="background-color: ${clubColor};"></span>
                    <img src="${escHtml(foto)}" alt="${nombreMostrar}" class="player-avatar-sm ${avatarRing}" onerror="this.src='/static/jugadores/default.png'">
                    <div>
                        <a href="${urlJugador}" class="player-name-link">${nombreMostrar}</a>${statusAlerts}
                        <div class="player-submeta">
                            <span>${escHtml(j.pos_larga || j.pos)}</span>
                            ${j.secundario >= 5 && p !== "GK" ? `<span class="sec-skill-chip">2ªHab ${j.secundario}</span>` : ""}
                        </div>
                    </div>
                </div>
            </td>
        `;

        const clubCellHtml = `
            <td>
                <div class="d-flex align-items-center justify-content-between gap-2">
                    <a href="${urlClub}" class="club-cell-link text-truncate" style="max-width: 150px;" title="${equipoMostrar}">
                        <img src="${escHtml(escudo)}" class="club-logo-sm" alt="${equipoMostrar}" onerror="this.src='https://placehold.co/24x24?text=Visual ESMS'">
                        <span class="text-truncate">${equipoMostrar}</span>
                    </a>
                    ${divTag}
                </div>
            </td>
        `;

        if (vista_actual === "perf") {
            const fit = Number(j.fit) || 0;
            const fitClass = fit >= 90 ? "fit-ok" : (fit >= 75 ? "fit-mid" : "fit-low");
            const ga90 = calcGA90(j);
            const salAnual = Number(j.salario_anual || (Number(j.salario) || 0) * 2).toFixed(2);

            tr.innerHTML = `
                <td class="text-center"><div class="rank-wrap"><span class="${rankClass}">${rankNum}</span>${cmpBtnHtml}</div></td>
                ${playerCellHtml}
                ${clubCellHtml}
                <td class="text-center"><span class="badge-pos ${clasePos}">${escHtml(j.pos)}</span></td>
                <td class="text-center"><span class="${ageClass}">${j.age}</span></td>
                <td class="text-center num-mono fw-bold">${Number(j.media || 0).toFixed(1)}</td>
                <td class="text-center num-mono text-dark fw-semibold">${Number(j.min || 0).toLocaleString("es-ES")}</td>
                <td class="text-center num-mono">${j.gam || 0}</td>
                <td class="text-center num-mono text-success fw-bold">${j.gls || 0}</td>
                <td class="text-center num-mono text-primary fw-bold">${j.ass || 0}</td>
                <td class="text-center num-mono fw-bold" style="color:#0f172a;">${Number(j.min || 0) >= 90 ? ga90.toFixed(2) : "—"}</td>
                <td class="text-center num-mono">${j.mom || 0}</td>
                <td class="text-center"><span class="fit-pill ${fitClass}">${fit}%</span></td>
                <td class="text-center num-mono ${Number(j.dp) > 0 ? "text-danger fw-bold" : "text-muted"}">${j.dp || 0}</td>
                <td class="text-center"><span class="pot-pill ${potClass}">${potIcon}${pot.toFixed(2)}</span></td>
                <td class="text-end" style="padding-right: 14px;" title="Salario 1/2 Temp.: ${Number(j.salario).toFixed(2)} M€">
                    <span class="sal-pill">${salAnual} M€</span>
                    ${escalaBadge}
                </td>
            `;
        } else {
            tr.innerHTML = `
                <td class="text-center"><div class="rank-wrap"><span class="${rankClass}">${rankNum}</span>${cmpBtnHtml}</div></td>
                ${playerCellHtml}
                ${clubCellHtml}
                <td class="text-center"><span class="badge-pos ${clasePos}">${escHtml(j.pos)}</span></td>
                <td class="text-center"><span class="${ageClass}">${j.age}</span></td>
                <td class="text-center">
                    <div class="nat-pill">
                        ${flagImg}
                        <span class="small text-uppercase fw-bold text-muted" style="font-size:0.7rem;">${escHtml(j.nat)}</span>
                    </div>
                </td>
                <td class="text-center bg-stat-core"><span class="${claseAtributo(j.st, 'st', j)}">${j.st}</span></td>
                <td class="text-center bg-stat-core"><span class="${claseAtributo(j.tk, 'tk', j)}">${j.tk}</span></td>
                <td class="text-center bg-stat-core"><span class="${claseAtributo(j.ps, 'ps', j)}">${j.ps}</span></td>
                <td class="text-center bg-stat-core"><span class="${claseAtributo(j.sh, 'sh', j)}">${j.sh}</span></td>
                <td class="text-center bg-stat-acc">${renderAbCell(j.kab)}</td>
                <td class="text-center bg-stat-acc">${renderAbCell(j.tab)}</td>
                <td class="text-center bg-stat-acc">${renderAbCell(j.pab)}</td>
                <td class="text-center bg-stat-acc">${renderAbCell(j.sab)}</td>
                <td class="text-center">
                    <span class="pga-capsule" title="Partidos Jugados / Goles / Asistencias">
                        <span class="fw-bold text-dark">${j.gam || 0}</span>
                        <span class="text-muted">·</span>
                        <span class="text-success fw-bold">${j.gls || 0}</span>
                        <span class="text-muted">·</span>
                        <span class="text-primary fw-bold">${j.ass || 0}</span>
                    </span>
                </td>
                <td class="text-center">
                    <span class="pot-pill ${potClass}">${potIcon}${pot.toFixed(2)}</span>
                </td>
                <td class="text-end" style="padding-right: 14px;" title="Salario Anual: ${(j.salario_anual || j.salario * 2).toFixed(2)} M€">
                    <span class="sal-pill">${Number(j.salario).toFixed(2)} M€</span>
                    ${escalaBadge}
                </td>
            `;
        }

        fragment.appendChild(tr);
    });

    tbody.innerHTML = "";
    tbody.appendChild(fragment);
}

function leerVal(id) {
    const el = document.getElementById(id);
    return el ? el.value.trim() : "";
}

function filtrar(resetPage = true) {
    const vNombre = leerVal("f_nombre").toLowerCase();
    const vNat = leerVal("f_nat").toLowerCase();
    const vEquipo = leerVal("f_equipo").toLowerCase();
    const vPos = leerVal("f_pos");
    const vDiv = leerVal("f_div");
    const vEscala = leerVal("f_escala");
    const elDisp = document.getElementById("f_disp");
    const soloDisp = Boolean(elDisp && elDisp.checked);

    if (vPos && orden_actual.columna === "potencial") {
        orden_actual.columna = "pos";
        orden_actual.direccion = 1;
    }

    const vAgeMin = leerVal("f_age_min") !== "" ? parseFloat(leerVal("f_age_min")) : null;
    const vAgeMax = leerVal("f_age_max") !== "" ? parseFloat(leerVal("f_age_max")) : null;
    const vPotMin = leerVal("f_pot_min") !== "" ? parseFloat(leerVal("f_pot_min")) : null;
    const vPotMax = leerVal("f_pot_max") !== "" ? parseFloat(leerVal("f_pot_max")) : null;
    const vSalMin = leerVal("f_sal_min") !== "" ? parseFloat(leerVal("f_sal_min")) : null;
    const vSalMax = leerVal("f_sal_max") !== "" ? parseFloat(leerVal("f_sal_max")) : null;
    const vSecMin = leerVal("f_sec_min") !== "" ? parseFloat(leerVal("f_sec_min")) : null;
    const vSecMax = leerVal("f_sec_max") !== "" ? parseFloat(leerVal("f_sec_max")) : null;
    const vMinMin = leerVal("f_min_min") !== "" ? parseInt(leerVal("f_min_min"), 10) : null;
    const vMediaMin = leerVal("f_media_min") !== "" ? parseFloat(leerVal("f_media_min")) : null;

    const vStMin = leerVal("f_st_min") !== "" ? parseInt(leerVal("f_st_min"), 10) : null;
    const vStMax = leerVal("f_st_max") !== "" ? parseInt(leerVal("f_st_max"), 10) : null;
    const vTkMin = leerVal("f_tk_min") !== "" ? parseInt(leerVal("f_tk_min"), 10) : null;
    const vTkMax = leerVal("f_tk_max") !== "" ? parseInt(leerVal("f_tk_max"), 10) : null;
    const vPsMin = leerVal("f_ps_min") !== "" ? parseInt(leerVal("f_ps_min"), 10) : null;
    const vPsMax = leerVal("f_ps_max") !== "" ? parseInt(leerVal("f_ps_max"), 10) : null;
    const vShMin = leerVal("f_sh_min") !== "" ? parseInt(leerVal("f_sh_min"), 10) : null;
    const vShMax = leerVal("f_sh_max") !== "" ? parseInt(leerVal("f_sh_max"), 10) : null;

    lista_filtrada = jugadores.filter(j => {
        if (vNombre) {
            const n1 = (j.name || "").toLowerCase();
            const n2 = (j.name_clean || "").toLowerCase();
            if (!n1.includes(vNombre) && !n2.includes(vNombre)) return false;
        }
        if (vNat) {
            const nat1 = (j.nat || "").toLowerCase();
            const iso1 = (j.iso || "").toLowerCase();
            if (!nat1.includes(vNat) && !iso1.includes(vNat)) return false;
        }
        if (vEquipo) {
            const eqNombre = (j.equipo || "").toLowerCase();
            const eqId = (j.equipo_id || "").toLowerCase();
            if (!eqNombre.includes(vEquipo) && eqId !== vEquipo) return false;
        }
        if (vPos) {
            if (vPos === "ALL_MF") {
                if (!["DM", "MF", "AM"].includes(j.pos)) return false;
            } else if (j.pos !== vPos) {
                return false;
            }
        }
        if (vDiv && String(j.division) !== vDiv) return false;
        if (vEscala && j.escala !== vEscala) return false;
        if (soloDisp && ((Number(j.inj) || 0) > 0 || (Number(j.sus) || 0) > 0)) return false;

        if (vAgeMin !== null && j.age < vAgeMin) return false;
        if (vAgeMax !== null && j.age > vAgeMax) return false;

        if (vPotMin !== null && j.potencial < vPotMin) return false;
        if (vPotMax !== null && j.potencial > vPotMax) return false;

        if (vSalMin !== null && j.salario < vSalMin) return false;
        if (vSalMax !== null && j.salario > vSalMax) return false;

        if (vSecMin !== null && (j.secundario || 0) < vSecMin) return false;
        if (vSecMax !== null && (j.secundario || 0) > vSecMax) return false;

        if (vMinMin !== null && (Number(j.min) || 0) < vMinMin) return false;
        if (vMediaMin !== null && (Number(j.media) || 0) < vMediaMin) return false;

        if (vStMin !== null && j.st < vStMin) return false;
        if (vStMax !== null && j.st > vStMax) return false;

        if (vTkMin !== null && j.tk < vTkMin) return false;
        if (vTkMax !== null && j.tk > vTkMax) return false;

        if (vPsMin !== null && j.ps < vPsMin) return false;
        if (vPsMax !== null && j.ps > vPsMax) return false;

        if (vShMin !== null && j.sh < vShMin) return false;
        if (vShMax !== null && j.sh > vShMax) return false;

        return true;
    });

    actualizarEstadoVisualFiltros();
    renderActiveChips();
    if (resetPage) pagina_actual = 1;
    actualizar_flechas(orden_actual.columna);
    writeStateToUrl();
    aplicarOrdenYMostrar();
}

function actualizarEstadoVisualFiltros() {
    let activos = 0;
    document.querySelectorAll(".filtros input, .filtros select").forEach(el => {
        if (el.type === "checkbox") {
            const wrap = document.getElementById("wrap_f_disp");
            if (wrap) wrap.classList.toggle("is-active", el.checked);
            if (el.checked) activos++;
            return;
        }
        const val = (el.value || "").trim();
        const esActivo = el.id === "f_limit" ? (val !== "" && val !== "0") : (val !== "");
        if (esActivo) {
            el.classList.add("filter-active");
            activos++;
        } else {
            el.classList.remove("filter-active");
        }
    });

    const badge = document.getElementById("active-filters-badge");
    if (badge) {
        if (activos > 0) {
            badge.textContent = `${activos} ${activos === 1 ? "filtro activo" : "filtros activos"}`;
            badge.classList.add("has-filters");
        } else {
            badge.textContent = "Sin filtros activos";
            badge.classList.remove("has-filters");
        }
    }
}

function renderActiveChips() {
    const row = document.getElementById("active-chips-row");
    if (!row) return;

    const chips = [];
    const addSingle = (id, labelFn) => {
        const val = leerVal(id);
        if (val) chips.push({ label: labelFn(val), clearIds: [id] });
    };
    const addRange = (minId, maxId, title, unit = "") => {
        const mn = leerVal(minId);
        const mx = leerVal(maxId);
        if (!mn && !mx) return;
        let txt = "";
        if (mn && mx) txt = `${title}: ${mn}–${mx}${unit}`;
        else if (mn) txt = `${title} ≥ ${mn}${unit}`;
        else txt = `${title} ≤ ${mx}${unit}`;
        chips.push({ label: txt, clearIds: [minId, maxId] });
    };

    addSingle("f_nombre", v => `Jugador: "${v}"`);
    addSingle("f_pos", v => `Pos: ${v === "ALL_MF" ? "DM/MF/AM" : v}`);
    addSingle("f_div", v => `${v}ª División`);
    addSingle("f_equipo", v => `Club: ${v}`);
    addSingle("f_nat", v => `País: ${v.toUpperCase()}`);
    addSingle("f_escala", v => `Escala: ${v}`);

    const dispEl = document.getElementById("f_disp");
    if (dispEl && dispEl.checked) {
        chips.push({ label: "Solo disponibles", clearIds: ["f_disp"] });
    }

    addRange("f_st_min", "f_st_max", "ST");
    addRange("f_tk_min", "f_tk_max", "TK");
    addRange("f_ps_min", "f_ps_max", "PS");
    addRange("f_sh_min", "f_sh_max", "SH");
    addRange("f_pot_min", "f_pot_max", "Potencial");
    addRange("f_age_min", "f_age_max", "Edad", "a");
    addRange("f_sal_min", "f_sal_max", "Salario", "M€");
    addRange("f_sec_min", "f_sec_max", "2ª Hab.");

    addSingle("f_min_min", v => `Min ≥ ${v}`);
    addSingle("f_media_min", v => `Media ≥ ${v}`);

    const limitVal = leerVal("f_limit");
    if (limitVal && limitVal !== "0") {
        chips.push({ label: `Tope: Top ${limitVal}`, clearIds: ["f_limit"] });
    }

    if (chips.length === 0) {
        row.innerHTML = "";
        row.classList.add("d-none");
        return;
    }

    row.classList.remove("d-none");
    row.innerHTML = chips.map(ch => `
        <span class="active-chip-item">
            <span>${escHtml(ch.label)}</span>
            <button type="button" class="active-chip-remove" data-clear-ids="${escHtml(ch.clearIds.join(","))}" title="Quitar filtro" aria-label="Quitar ${escHtml(ch.label)}">×</button>
        </span>
    `).join("") + (chips.length >= 2
        ? `<button type="button" class="active-chip-clear-all" id="btn-chips-clear-all"><i class="fa-solid fa-xmark"></i> Limpiar todo</button>`
        : "");
}

const activeChipsRow = document.getElementById("active-chips-row");
if (activeChipsRow) {
    activeChipsRow.addEventListener("click", ev => {
        const clearAll = ev.target.closest("#btn-chips-clear-all");
        if (clearAll) {
            resetAllFilters();
            return;
        }
        const btn = ev.target.closest(".active-chip-remove");
        if (!btn) return;
        const ids = (btn.dataset.clearIds || "").split(",").filter(Boolean);
        ids.forEach(id => {
            const el = document.getElementById(id);
            if (!el) return;
            if (el.type === "checkbox") el.checked = false;
            else if (id === "f_limit") el.value = "0";
            else el.value = "";
        });
        syncPresetsFromInputs();
        if (!leerVal("f_pos") && orden_actual.columna === "pos") {
            orden_actual = { columna: "potencial", direccion: -1 };
        }
        filtrar();
    });
}

function limpiarCamposFormulario() {
    const form = document.getElementById("form-scouting");
    if (form) form.reset();
    document.querySelectorAll(".filtros input, .filtros select").forEach(el => {
        if (el.type === "checkbox") el.checked = false;
        else if (el.id === "f_limit") el.value = "0";
        else el.value = "";
    });
}

function resetAllFilters() {
    limpiarCamposFormulario();
    activePresets.clear();
    activePresets.add("all");
    renderPresetButtons();
    orden_actual = { columna: "potencial", direccion: -1 };
    filtrar();
}

// Botón Limpiar Filtros
const btnReset = document.getElementById("btn-reset-filtros");
if (btnReset) {
    btnReset.addEventListener("click", resetAllFilters);
}

// Toggle Colapsable del Panel de Filtros (empieza abierto)
const btnToggleFiltros = document.getElementById("btn-toggle-filtros");
const filterPanelBody = document.getElementById("filter-panel-body");
const filterPanelTop = document.getElementById("filter-panel-top");
const toggleFiltrosLabel = document.getElementById("toggle-filtros-label");
if (btnToggleFiltros && filterPanelBody) {
    btnToggleFiltros.addEventListener("click", () => {
        const willCollapse = !filterPanelBody.classList.contains("is-collapsed");
        filterPanelBody.classList.toggle("is-collapsed", willCollapse);
        if (filterPanelTop) filterPanelTop.classList.toggle("has-body-open", !willCollapse);
        btnToggleFiltros.setAttribute("aria-expanded", String(!willCollapse));
        if (toggleFiltrosLabel) toggleFiltrosLabel.textContent = willCollapse ? "Mostrar filtros" : "Ocultar filtros";
    });
}

// Perfiles Rápidos COMBINABLES (Presets)
const PRESET_GROUPS = {
    age: ["u23", "u21"],
    div: ["div1", "div2"],
    pos: ["gk", "df", "mf", "fw"]
};

function renderPresetButtons() {
    document.querySelectorAll(".preset-btn").forEach(btn => {
        const key = btn.dataset.preset;
        btn.classList.toggle("active", activePresets.has(key));
    });
}

function syncPresetsFromInputs() {
    const potMin = parseFloat(leerVal("f_pot_min"));
    const ageMax = parseFloat(leerVal("f_age_max"));
    const salMax = parseFloat(leerVal("f_sal_max"));
    const secMin = parseFloat(leerVal("f_sec_min"));
    const escala = leerVal("f_escala");
    const div = leerVal("f_div");
    const pos = leerVal("f_pos");
    const dispEl = document.getElementById("f_disp");
    const disp = Boolean(dispEl && dispEl.checked);

    activePresets.clear();
    if (!Number.isNaN(potMin) && potMin >= 14.5) activePresets.add("stars");
    if (!Number.isNaN(ageMax) && ageMax <= 21) activePresets.add("u21");
    else if (!Number.isNaN(ageMax) && ageMax <= 23) activePresets.add("u23");
    if (!Number.isNaN(secMin) && secMin >= 5 && escala === "Secundaria") activePresets.add("dual");
    if (!Number.isNaN(potMin) && potMin >= 12 && !Number.isNaN(salMax) && salMax <= 1.0) activePresets.add("bargain");
    if (disp) activePresets.add("available");
    if (div === "1") activePresets.add("div1");
    else if (div === "2") activePresets.add("div2");
    if (pos === "GK") activePresets.add("gk");
    else if (pos === "DF") activePresets.add("df");
    else if (pos === "ALL_MF") activePresets.add("mf");
    else if (pos === "FW") activePresets.add("fw");

    const hasAnyFilter =
        leerVal("f_nombre") || leerVal("f_nat") || leerVal("f_equipo") ||
        leerVal("f_pos") || leerVal("f_div") || leerVal("f_escala") || disp ||
        leerVal("f_age_min") || leerVal("f_age_max") ||
        leerVal("f_pot_min") || leerVal("f_pot_max") ||
        leerVal("f_sal_min") || leerVal("f_sal_max") ||
        leerVal("f_sec_min") || leerVal("f_sec_max") ||
        leerVal("f_min_min") || leerVal("f_media_min") ||
        leerVal("f_st_min") || leerVal("f_st_max") ||
        leerVal("f_tk_min") || leerVal("f_tk_max") ||
        leerVal("f_ps_min") || leerVal("f_ps_max") ||
        leerVal("f_sh_min") || leerVal("f_sh_max");

    if (activePresets.size === 0 && !hasAnyFilter) {
        activePresets.add("all");
    }
    renderPresetButtons();
}

function setFieldVal(id, val) {
    const el = document.getElementById(id);
    if (!el) return;
    if (el.type === "checkbox") el.checked = Boolean(val);
    else el.value = val;
}

function toggleCombinablePreset(preset) {
    if (preset === "all") {
        resetAllFilters();
        return;
    }

    activePresets.delete("all");
    const wasActive = activePresets.has(preset);

    // Excluir conflictos dentro del mismo grupo lógico
    for (const members of Object.values(PRESET_GROUPS)) {
        if (members.includes(preset)) {
            members.forEach(m => {
                if (m !== preset) activePresets.delete(m);
            });
        }
    }

    if (wasActive) {
        activePresets.delete(preset);
    } else {
        activePresets.add(preset);
    }

    // Aplicar/limpiar únicamente los campos gestionados por cada grupo de preset
    if (PRESET_GROUPS.age.includes(preset)) {
        if (activePresets.has("u21")) setFieldVal("f_age_max", "21");
        else if (activePresets.has("u23")) setFieldVal("f_age_max", "23");
        else setFieldVal("f_age_max", "");
    }
    if (PRESET_GROUPS.div.includes(preset)) {
        if (activePresets.has("div1")) setFieldVal("f_div", "1");
        else if (activePresets.has("div2")) setFieldVal("f_div", "2");
        else setFieldVal("f_div", "");
    }
    if (PRESET_GROUPS.pos.includes(preset)) {
        if (activePresets.has("gk")) setFieldVal("f_pos", "GK");
        else if (activePresets.has("df")) setFieldVal("f_pos", "DF");
        else if (activePresets.has("mf")) setFieldVal("f_pos", "ALL_MF");
        else if (activePresets.has("fw")) setFieldVal("f_pos", "FW");
        else setFieldVal("f_pos", "");
    }
    if (preset === "dual") {
        if (activePresets.has("dual")) {
            setFieldVal("f_sec_min", "5");
            setFieldVal("f_escala", "Secundaria");
        } else {
            setFieldVal("f_sec_min", "");
            setFieldVal("f_escala", "");
        }
    }
    if (preset === "available") {
        setFieldVal("f_disp", activePresets.has("available"));
    }
    if (preset === "stars" || preset === "bargain") {
        if (activePresets.has("stars")) {
            setFieldVal("f_pot_min", "14.5");
        } else if (activePresets.has("bargain")) {
            setFieldVal("f_pot_min", "12");
        } else {
            setFieldVal("f_pot_min", "");
        }
        if (preset === "bargain") {
            setFieldVal("f_sal_max", activePresets.has("bargain") ? "1.0" : "");
        }
    }

    const activePos = leerVal("f_pos");
    if (PRESET_GROUPS.pos.includes(preset)) {
        if (activePos && (orden_actual.columna === "potencial" || orden_actual.columna === "pos")) {
            orden_actual = { columna: "pos", direccion: 1 };
        } else if (!activePos && orden_actual.columna === "pos") {
            orden_actual = { columna: "potencial", direccion: -1 };
        }
    }

    syncPresetsFromInputs();
    filtrar();
}

document.querySelectorAll(".preset-btn").forEach(btn => {
    btn.addEventListener("click", () => {
        toggleCombinablePreset(btn.dataset.preset);
    });
});

// Pills de breakdown posicional clicables en barra de tabla
document.querySelectorAll(".pos-count-pill[data-pos-pill]").forEach(pill => {
    pill.addEventListener("click", () => {
        const targetPos = pill.dataset.posPill;
        const posEl = document.getElementById("f_pos");
        if (!posEl) return;
        if (posEl.value === targetPos) {
            posEl.value = "";
            if (orden_actual.columna === "pos") {
                orden_actual = { columna: "potencial", direccion: -1 };
            }
        } else {
            posEl.value = targetPos;
            if (orden_actual.columna === "potencial" || orden_actual.columna === "pos") {
                orden_actual = { columna: "pos", direccion: 1 };
            }
        }
        syncPresetsFromInputs();
        filtrar();
    });
});

// Selector de Vista de Tabla (Scouting / Rendimiento / Compacta)
document.querySelectorAll(".bs-view-tab").forEach(tab => {
    tab.addEventListener("click", () => {
        const nextView = tab.dataset.view;
        if (!nextView || nextView === vista_actual) return;
        vista_actual = nextView;
        localStorage.setItem(STORAGE_VIEW_KEY, vista_actual);
        document.querySelectorAll(".bs-view-tab").forEach(t => t.classList.toggle("active", t === tab));

        // Si estaba ordenado por columnas exclusivas de rendimiento al pasar a Scouting, volver a Potencial
        if (vista_actual !== "perf" && ["media", "min", "gls", "ass", "ga90", "mom", "fit", "dp", "salario_anual"].includes(orden_actual.columna)) {
            orden_actual = { columna: "potencial", direccion: -1 };
        }

        renderTableHeader();
        writeStateToUrl();
        aplicarOrdenYMostrar();
    });
});

// Selector de filas por página
const selPerPage = document.getElementById("f_per_page");
if (selPerPage) {
    selPerPage.addEventListener("change", () => {
        const val = parseInt(selPerPage.value, 10);
        if ([15, 25, 50, 100].includes(val)) {
            filas_por_pagina = val;
            pagina_actual = 1;
            localStorage.setItem(STORAGE_PERPAGE_KEY, String(filas_por_pagina));
            writeStateToUrl();
            mostrar(lista_filtrada);
        }
    });
}

// Botón subir
const btnScrollTop = document.getElementById("btn-scroll-top");
if (btnScrollTop) {
    btnScrollTop.addEventListener("click", () => {
        const topEl = document.querySelector(".tm-wide-container");
        if (topEl) topEl.scrollIntoView({ behavior: "smooth", block: "start" });
        else window.scrollTo({ top: 0, behavior: "smooth" });
    });
}

// Exportación CSV de resultados actuales
function csvCell(v) {
    const s = String(v ?? "");
    return /[",\n\r;]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

const btnExportCsv = document.getElementById("btn-export-csv");
if (btnExportCsv) {
    btnExportCsv.addEventListener("click", () => {
        const limite = getActiveLimit();
        const filasExport = (limite > 0 && lista_filtrada.length > limite) ? lista_filtrada.slice(0, limite) : lista_filtrada;
        if (!filasExport.length) return;

        const headers = [
            "Ranking", "Jugador", "Club", "Division", "Pos", "Rol", "Edad", "Pais",
            "Media", "ST", "TK", "PS", "SH", "KAb", "TAb", "PAb", "SAb",
            "Minutos", "PJ", "Goles", "Asistencias", "MOM", "Fit%", "DP",
            "Potencial", "Salario_1_2_T_M", "Salario_Anual_M", "Escala", "Lesion_Sem", "Sancion_Part"
        ];
        const rows = [headers.join(",")];
        filasExport.forEach((j, idx) => {
            rows.push([
                idx + 1,
                j.name_clean || j.name,
                j.equipo,
                j.division,
                j.pos,
                j.pos_larga || j.pos,
                j.age,
                j.nat,
                j.media,
                j.st,
                j.tk,
                j.ps,
                j.sh,
                j.kab,
                j.tab,
                j.pab,
                j.sab,
                j.min,
                j.gam,
                j.gls,
                j.ass,
                j.mom,
                j.fit,
                j.dp,
                Number(j.potencial || 0).toFixed(2),
                Number(j.salario || 0).toFixed(2),
                Number(j.salario_anual || (j.salario || 0) * 2).toFixed(2),
                j.escala,
                j.inj,
                j.sus
            ].map(csvCell).join(","));
        });

        const blob = new Blob(["\uFEFF" + rows.join("\r\n")], { type: "text/csv;charset=utf-8;" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `esms_scouting_jugadores_${filasExport.length}.csv`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
    });
}

// Bandeja Flotante y Modal de Comparación Rápida (hasta 3 jugadores)
function toggleComparePlayer(key) {
    const idx = selectedCompareKeys.indexOf(key);
    if (idx !== -1) {
        selectedCompareKeys.splice(idx, 1);
    } else {
        if (selectedCompareKeys.length >= 3) {
            selectedCompareKeys.shift();
        }
        selectedCompareKeys.push(key);
    }
    renderCompareTray();
    mostrar(lista_filtrada);
}

function renderCompareTray() {
    const tray = document.getElementById("compare-tray");
    const chipsEl = document.getElementById("compare-chips");
    const countEl = document.getElementById("compare-count");
    const btnOpen = document.getElementById("btn-open-compare-modal");
    if (!tray || !chipsEl || !countEl || !btnOpen) return;

    const selectedPlayers = selectedCompareKeys.map(findPlayerByKey).filter(Boolean);
    countEl.textContent = String(selectedPlayers.length);

    if (selectedPlayers.length === 0) {
        tray.classList.add("d-none");
        chipsEl.innerHTML = "";
        btnOpen.disabled = true;
        return;
    }

    tray.classList.remove("d-none");
    btnOpen.disabled = selectedPlayers.length < 2;
    chipsEl.innerHTML = selectedPlayers.map(j => `
        <span class="bs-compare-chip">
            <img src="${escHtml(j.foto || "/static/jugadores/default.png")}" alt="" onerror="this.src='/static/jugadores/default.png'">
            <span>${escHtml(j.name_clean || j.name)} <small class="text-info">(${escHtml(j.pos)})</small></span>
            <button type="button" data-remove-cmp="${escHtml(playerKey(j))}" title="Quitar">×</button>
        </span>
    `).join("");
}

const tbodyResultados = document.getElementById("resultados");
if (tbodyResultados) {
    tbodyResultados.addEventListener("click", ev => {
        const btn = ev.target.closest(".btn-cmp-toggle");
        if (btn && btn.dataset.cmpKey) {
            toggleComparePlayer(btn.dataset.cmpKey);
        }
    });
}

const compareChipsEl = document.getElementById("compare-chips");
if (compareChipsEl) {
    compareChipsEl.addEventListener("click", ev => {
        const btn = ev.target.closest("button[data-remove-cmp]");
        if (btn && btn.dataset.removeCmp) {
            toggleComparePlayer(btn.dataset.removeCmp);
        }
    });
}

const btnClearCompare = document.getElementById("btn-clear-compare");
if (btnClearCompare) {
    btnClearCompare.addEventListener("click", () => {
        selectedCompareKeys.length = 0;
        renderCompareTray();
        mostrar(lista_filtrada);
    });
}

function buildCompareModalHtml(players) {
    const metrics = [
        { label: "Club / División", fn: j => `${escHtml(j.equipo)} (${j.division}ª)`, raw: null },
        { label: "Posición / Rol", fn: j => `<span class="badge-pos ${getPosStyles(j.pos).clasePos}">${escHtml(j.pos)}</span> <span class="ms-1 small text-muted">${escHtml(j.pos_larga || "")}</span>`, raw: null },
        { label: "Edad", fn: j => `${j.age} años`, raw: j => Number(j.age) || 0, mode: "min" },
        { label: "Potencial ESMS", fn: j => `${Number(j.potencial || 0).toFixed(2)} pts`, raw: j => Number(j.potencial) || 0, mode: "max" },
        { label: "Media ESMS", fn: j => `${Number(j.media || 0).toFixed(1)}`, raw: j => Number(j.media) || 0, mode: "max" },
        { label: "ST (Portería)", fn: j => `${j.st}`, raw: j => Number(j.st) || 0, mode: "max" },
        { label: "TK (Defensa)", fn: j => `${j.tk}`, raw: j => Number(j.tk) || 0, mode: "max" },
        { label: "PS (Pase)", fn: j => `${j.ps}`, raw: j => Number(j.ps) || 0, mode: "max" },
        { label: "SH (Tiro)", fn: j => `${j.sh}`, raw: j => Number(j.sh) || 0, mode: "max" },
        { label: "Exp. Ab (K/T/P/S)", fn: j => `${j.kab} / ${j.tab} / ${j.pab} / ${j.sab}`, raw: j => (j.kab || 0) + (j.tab || 0) + (j.pab || 0) + (j.sab || 0), mode: "max" },
        { label: "Minutos / PJ", fn: j => `${Number(j.min || 0).toLocaleString("es-ES")}' (${j.gam || 0} PJ)`, raw: j => Number(j.min) || 0, mode: "max" },
        { label: "Goles + Asist.", fn: j => `${j.gls || 0} G · ${j.ass || 0} A (${(j.gls || 0) + (j.ass || 0)})`, raw: j => (Number(j.gls) || 0) + (Number(j.ass) || 0), mode: "max" },
        { label: "G+A / 90 min", fn: j => Number(j.min || 0) >= 90 ? calcGA90(j).toFixed(2) : "—", raw: j => calcGA90(j), mode: "max" },
        { label: "MVP (MOM)", fn: j => `${j.mom || 0}`, raw: j => Number(j.mom) || 0, mode: "max" },
        { label: "Forma Física", fn: j => `${j.fit || 0}%`, raw: j => Number(j.fit) || 0, mode: "max" },
        { label: "Disciplina (DP)", fn: j => `${j.dp || 0}`, raw: j => Number(j.dp) || 0, mode: "min" },
        { label: "Salario 1/2 T.", fn: j => `${Number(j.salario || 0).toFixed(2)} M€ (${escHtml(j.escala)})`, raw: j => Number(j.salario) || 0, mode: "min" }
    ];

    const headersHtml = players.map(j => {
        const urlJ = `/jugador/${encodeURIComponent(j.equipo_id)}/${encodeURIComponent(j.name)}`;
        return `
            <th>
                <div class="cmp-player-card">
                    <img src="${escHtml(j.foto || "/static/jugadores/default.png")}" class="cmp-avatar" onerror="this.src='/static/jugadores/default.png'">
                    <div class="min-w-0">
                        <a href="${urlJ}" class="fw-bold text-dark text-decoration-none d-block text-truncate">${escHtml(j.name_clean || j.name)}</a>
                        <div class="small text-muted">${escHtml(j.equipo)} · <a href="${urlJ}" class="text-primary text-decoration-none">Ver ficha</a></div>
                    </div>
                </div>
            </th>
        `;
    }).join("");

    const bodyRows = metrics.map(m => {
        let bestVal = null;
        if (m.raw) {
            const vals = players.map(m.raw);
            bestVal = m.mode === "min" ? Math.min(...vals) : Math.max(...vals);
            if (new Set(vals).size <= 1) bestVal = null;
        }
        const tds = players.map(j => {
            const isBest = bestVal !== null && m.raw(j) === bestVal;
            const inner = m.fn(j);
            return `<td class="num-mono">${isBest ? `<span class="cmp-best-val">${inner}</span>` : inner}</td>`;
        }).join("");
        return `<tr><td class="cmp-metric-label">${m.label}</td>${tds}</tr>`;
    }).join("");

    return `
        <div class="table-responsive">
            <table class="cmp-matrix-table">
                <thead>
                    <tr>
                        <th class="cmp-metric-label">Métrica</th>
                        ${headersHtml}
                    </tr>
                </thead>
                <tbody>${bodyRows}</tbody>
            </table>
        </div>
    `;
}

const btnOpenCompareModal = document.getElementById("btn-open-compare-modal");
if (btnOpenCompareModal) {
    btnOpenCompareModal.addEventListener("click", () => {
        const selectedPlayers = selectedCompareKeys.map(findPlayerByKey).filter(Boolean);
        if (selectedPlayers.length < 2) return;

        const bodyEl = document.getElementById("compare-modal-body");
        if (bodyEl) bodyEl.innerHTML = buildCompareModalHtml(selectedPlayers);

        const clubLinkWrap = document.getElementById("compare-modal-club-link");
        if (clubLinkWrap) {
            const uniqueClubs = [...new Set(selectedPlayers.map(j => j.equipo_id).filter(Boolean))];
            if (uniqueClubs.length >= 2) {
                clubLinkWrap.innerHTML = `<a href="/comparador?eq1=${encodeURIComponent(uniqueClubs[0])}&eq2=${encodeURIComponent(uniqueClubs[1])}" class="btn btn-outline-primary btn-sm fw-bold"><i class="fa-solid fa-shield-halved me-1"></i> Comparar sus clubes en Comparador</a>`;
            } else {
                clubLinkWrap.innerHTML = "";
            }
        }

        const modalEl = document.getElementById("modalComparePlayers");
        if (modalEl && window.bootstrap && window.bootstrap.Modal) {
            window.bootstrap.Modal.getOrCreateInstance(modalEl).show();
        }
    });
}

// Eventos en Inputs y Selects de Filtro
const elPosSelect = document.getElementById("f_pos");
if (elPosSelect) {
    elPosSelect.addEventListener("change", () => {
        if (elPosSelect.value && (orden_actual.columna === "potencial" || orden_actual.columna === "pos")) {
            orden_actual = { columna: "pos", direccion: 1 };
        }
    });
}

document.querySelectorAll(".filtros input, .filtros select").forEach(e => {
    const evtName = (e.tagName === "SELECT" || e.type === "checkbox") ? "change" : "input";
    e.addEventListener(evtName, () => {
        if (e.id !== "f_limit") {
            syncPresetsFromInputs();
        }
        filtrar();
    });
});

cargar();