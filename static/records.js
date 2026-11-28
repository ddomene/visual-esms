/* ==========================================================================
   Visual ESMS HALL OF FAME — CLIENT CONTROLLER
   Tabs ARIA + Deep-links + Legends Filtering + Trophy Room + Champions Duel + Chart.js
   ========================================================================== */
(function () {
    "use strict";

    const DEFAULT_CREST = "/static/escudos/default.png";
    const VALID_TABS = new Set(["records", "leyendas", "vitrina", "palmares", "campeones"]);

    let boot = {
        campeones: [],
        clubes: [],
        medallero: [],
        rankings: {},
        initialTab: "records",
        initialClub: ""
    };

    let activeTab = "records";
    let legendsPosFilter = "ALL";
    let legendsSearchTerm = "";
    let legendsShowAll = false;
    let legendsChartMode = "goles";
    let legendsChartInstance = null;
    let medalleroChartInstance = null;
    let duelRadarChartInstance = null;
    let toastTimer = null;

    function escapeHtml(value) {
        return String(value ?? "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    function normalizeText(value) {
        return String(value ?? "")
            .normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "")
            .toLowerCase()
            .trim();
    }

    function hexToRgba(hex, alpha) {
        const clean = String(hex || "").replace("#", "");
        if (!/^[0-9a-fA-F]{6}$/.test(clean)) {
            return `rgba(245, 158, 11, ${alpha})`;
        }
        const r = parseInt(clean.slice(0, 2), 16);
        const g = parseInt(clean.slice(2, 4), 16);
        const b = parseInt(clean.slice(4, 6), 16);
        return `rgba(${r}, ${g}, ${b}, ${alpha})`;
    }

    function showToast(message) {
        const el = document.getElementById("recToast");
        const msgEl = document.getElementById("recToastText");
        if (!el || !msgEl) return;
        msgEl.textContent = message;
        el.classList.add("is-visible");
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => {
            el.classList.remove("is-visible");
        }, 2800);
    }

    function normalizeTabKey(raw) {
        const cleaned = String(raw || "").replace(/^tab-/, "").toLowerCase().trim();
        return VALID_TABS.has(cleaned) ? cleaned : "records";
    }

    /* ----------------------------------------------------------------------
       1. NAVEGACIÓN DE PESTAÑAS + DEEP LINKS + ACCESIBILIDAD TECLADO
       ---------------------------------------------------------------------- */
    function setActiveTab(rawTabKey, updateUrl = true) {
        const tabKey = normalizeTabKey(rawTabKey);
        activeTab = tabKey;

        document.querySelectorAll(".tab-btn[data-tab]").forEach((btn) => {
            const isActive = btn.dataset.tab === tabKey;
            btn.classList.toggle("active", isActive);
            btn.setAttribute("aria-selected", isActive ? "true" : "false");
            btn.setAttribute("tabindex", isActive ? "0" : "-1");
        });

        document.querySelectorAll(".tab-pane").forEach((pane) => {
            const isActive = pane.id === `tab-${tabKey}`;
            pane.classList.toggle("active", isActive);
            pane.hidden = !isActive;
        });

        if (updateUrl && window.history && typeof window.history.replaceState === "function") {
            const url = new URL(window.location.href);
            url.searchParams.set("tab", tabKey);
            window.history.replaceState({}, "", url.toString());
        }

        if (tabKey === "palmares") {
            renderMedalleroChart();
        } else if (tabKey === "campeones") {
            actualizarDueloCampeones();
        } else if (tabKey === "leyendas") {
            const panel = document.getElementById("legendsAnalyticsPanel");
            if (panel && !panel.hidden) {
                renderLegendsChart();
            }
        }
    }

    function bindTabs() {
        const tabBtns = Array.from(document.querySelectorAll(".tab-btn[data-tab]"));
        tabBtns.forEach((btn, idx) => {
            btn.addEventListener("click", () => {
                setActiveTab(btn.dataset.tab, true);
            });
            btn.addEventListener("keydown", (e) => {
                let nextIdx = null;
                if (e.key === "ArrowRight") nextIdx = (idx + 1) % tabBtns.length;
                else if (e.key === "ArrowLeft") nextIdx = (idx - 1 + tabBtns.length) % tabBtns.length;
                else if (e.key === "Home") nextIdx = 0;
                else if (e.key === "End") nextIdx = tabBtns.length - 1;

                if (nextIdx !== null) {
                    e.preventDefault();
                    const target = tabBtns[nextIdx];
                    setActiveTab(target.dataset.tab, true);
                    target.focus();
                }
            });
        });
    }

    /* ----------------------------------------------------------------------
       2. BOTÓN RECARGAR ARCHIVO & BOTONES EXPANDIR TOP 6 EN TAB 1
       ---------------------------------------------------------------------- */
    function bindHeroAndRecordDeck() {
        const reloadBtn = document.getElementById("btnReloadRecords");
        if (reloadBtn) {
            reloadBtn.addEventListener("click", async () => {
                reloadBtn.disabled = true;
                const icon = reloadBtn.querySelector("i");
                if (icon) icon.classList.add("fa-spin");
                try {
                    const res = await fetch("/api/records/recargar", { method: "POST" });
                    if (!res.ok) throw new Error(`HTTP ${res.status}`);
                    showToast("Archivo histórico actualizado. Recargando...");
                    setTimeout(() => window.location.reload(), 450);
                } catch (err) {
                    reloadBtn.disabled = false;
                    if (icon) icon.classList.remove("fa-spin");
                    showToast("No se pudo recargar el archivo histórico.");
                }
            });
        }

        document.querySelectorAll(".btn-expand-record[data-target]").forEach((btn) => {
            btn.addEventListener("click", () => {
                const containerId = btn.dataset.target;
                const cardList = document.getElementById(containerId);
                if (!cardList) return;
                const expanded = btn.getAttribute("aria-expanded") === "true";
                const nextState = !expanded;
                cardList.querySelectorAll(".is-extra-row").forEach((row) => {
                    row.hidden = !nextState;
                });
                btn.setAttribute("aria-expanded", nextState ? "true" : "false");
                const count = btn.dataset.totalCount || "6";
                btn.innerHTML = nextState
                    ? '<i class="fa-solid fa-chevron-up"></i> Mostrar solo Top 4'
                    : `<i class="fa-solid fa-chevron-down"></i> Ver Top ${escapeHtml(count)} completo`;
            });
        });
    }

    /* ----------------------------------------------------------------------
       3. TAB 2: SALÓN DE LEYENDAS (BUSCADOR, POSICIONES, TOP 15, CHART, CSV)
       ---------------------------------------------------------------------- */
    function applyLegendsFilters() {
        const cards = document.querySelectorAll(".legend-ranking-card");
        const hasActiveFilter = legendsPosFilter !== "ALL" || legendsSearchTerm.length > 0;

        cards.forEach((card) => {
            const tbody = card.querySelector("tbody");
            const emptyMsg = card.querySelector(".legend-empty-msg");
            const countChip = card.querySelector(".legend-visible-count");
            if (!tbody) return;

            const baseLimit = Number(tbody.dataset.baseLimit || 10);
            const rows = Array.from(tbody.querySelectorAll("tr"));
            let visibleCount = 0;

            rows.forEach((row, idx) => {
                const name = normalizeText(row.dataset.playerName);
                const club = normalizeText(row.dataset.playerClub);
                const pos = String(row.dataset.playerPos || "").toUpperCase();

                const matchesSearch = !legendsSearchTerm || name.includes(legendsSearchTerm) || club.includes(legendsSearchTerm);
                const matchesPos = legendsPosFilter === "ALL" || pos === legendsPosFilter;
                const withinLimit = legendsShowAll || hasActiveFilter || idx < baseLimit;

                const shouldShow = matchesSearch && matchesPos && withinLimit;
                row.classList.toggle("is-row-hidden", !shouldShow);
                if (shouldShow) visibleCount += 1;
            });

            if (emptyMsg) {
                emptyMsg.hidden = visibleCount > 0;
            }
            if (countChip) {
                countChip.textContent = `${visibleCount} mostrados`;
            }
        });
    }

    function renderLegendsChart() {
        const canvas = document.getElementById("legendsAnalyticsChart");
        if (!canvas || typeof window.Chart === "undefined") return;

        const r = boot.rankings || {};
        let labels = [];
        let datasets = [];

        if (legendsChartMode === "goles") {
            const list = (r.top_goleadores || []).slice(0, 10);
            labels = list.map((p) => `${p.nombre_limpio} (${(p.equipo_id || "").toUpperCase()})`);
            datasets = [
                {
                    label: "Goles",
                    data: list.map((p) => Number(p.goles || 0)),
                    backgroundColor: "rgba(251, 191, 36, 0.85)",
                    borderColor: "#fbbf24",
                    borderWidth: 1,
                    borderRadius: 6
                },
                {
                    label: "Asistencias",
                    data: list.map((p) => Number(p.asistencias || 0)),
                    backgroundColor: "rgba(56, 189, 248, 0.78)",
                    borderColor: "#38bdf8",
                    borderWidth: 1,
                    borderRadius: 6
                }
            ];
        } else if (legendsChartMode === "porteros") {
            const list = (r.top_porteros || []).slice(0, 10);
            labels = list.map((p) => `${p.nombre_limpio} (${(p.equipo_id || "").toUpperCase()})`);
            datasets = [
                {
                    label: "Porterías a cero",
                    data: list.map((p) => Number(p.porterias_a_cero || 0)),
                    backgroundColor: "rgba(52, 211, 153, 0.85)",
                    borderColor: "#34d399",
                    borderWidth: 1,
                    borderRadius: 6
                },
                {
                    label: "Paradas (÷10)",
                    data: list.map((p) => Number((Number(p.paradas || 0) / 10).toFixed(1))),
                    backgroundColor: "rgba(56, 189, 248, 0.65)",
                    borderColor: "#38bdf8",
                    borderWidth: 1,
                    borderRadius: 6
                }
            ];
        } else if (legendsChartMode === "asistencias") {
            const list = (r.top_asistentes || []).slice(0, 10);
            labels = list.map((p) => `${p.nombre_limpio} (${(p.equipo_id || "").toUpperCase()})`);
            datasets = [
                {
                    label: "Asistencias",
                    data: list.map((p) => Number(p.asistencias || 0)),
                    backgroundColor: "rgba(56, 189, 248, 0.85)",
                    borderColor: "#38bdf8",
                    borderWidth: 1,
                    borderRadius: 6
                },
                {
                    label: "Pases clave (÷5)",
                    data: list.map((p) => Number((Number(p.pases_clave || 0) / 5).toFixed(1))),
                    backgroundColor: "rgba(192, 132, 252, 0.72)",
                    borderColor: "#c084fc",
                    borderWidth: 1,
                    borderRadius: 6
                }
            ];
        } else {
            const list = (r.top_recuperadores || []).slice(0, 10);
            labels = list.map((p) => `${p.nombre_limpio} (${(p.equipo_id || "").toUpperCase()})`);
            datasets = [
                {
                    label: "Entradas recuperadas",
                    data: list.map((p) => Number(p.entradas || 0)),
                    backgroundColor: "rgba(251, 113, 133, 0.85)",
                    borderColor: "#fb7185",
                    borderWidth: 1,
                    borderRadius: 6
                }
            ];
        }

        if (legendsChartInstance) legendsChartInstance.destroy();
        legendsChartInstance = new window.Chart(canvas.getContext("2d"), {
            type: "bar",
            data: { labels, datasets },
            options: {
                indexAxis: "y",
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        labels: { color: "#cbd5e1", font: { family: "Inter", weight: "700" } }
                    },
                    tooltip: {
                        backgroundColor: "#0f172a",
                        borderColor: "rgba(251, 191, 36, 0.45)",
                        borderWidth: 1,
                        titleColor: "#fbbf24",
                        bodyColor: "#f8fafc"
                    }
                },
                scales: {
                    x: {
                        grid: { color: "rgba(148, 163, 184, 0.12)" },
                        ticks: { color: "#94a3b8", font: { family: "JetBrains Mono" } }
                    },
                    y: {
                        grid: { display: false },
                        ticks: { color: "#e2e8f0", font: { family: "Inter", weight: "600", size: 11 } }
                    }
                }
            }
        });
    }

    function exportVisibleLegendsCsv() {
        const rowsOut = [["Categoria", "PosRank", "Jugador", "Club", "Demarcacion", "Partidos", "Minutos", "Goles", "Asistencias", "CleanSheets", "Paradas", "Entradas"]];
        document.querySelectorAll(".legend-ranking-card").forEach((card) => {
            const cat = card.dataset.categoryTitle || "Ranking";
            const visibleRows = card.querySelectorAll("tbody tr:not(.is-row-hidden)");
            visibleRows.forEach((tr, idx) => {
                rowsOut.push([
                    cat,
                    idx + 1,
                    tr.dataset.playerName || "",
                    tr.dataset.playerClub || "",
                    tr.dataset.playerPos || "",
                    tr.dataset.partidos || 0,
                    tr.dataset.minutos || 0,
                    tr.dataset.goles || 0,
                    tr.dataset.asistencias || 0,
                    tr.dataset.cleanSheets || 0,
                    tr.dataset.paradas || 0,
                    tr.dataset.entradas || 0
                ]);
            });
        });

        const csvContent = "\uFEFF" + rowsOut
            .map((line) => line.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(","))
            .join("\r\n");

        const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
        const link = document.createElement("a");
        link.href = URL.createObjectURL(blob);
        link.download = "esms_salon_leyendas.csv";
        document.body.appendChild(link);
        link.click();
        link.remove();
        showToast("CSV del Salón de Leyendas exportado.");
    }

    function bindLegendsControls() {
        const searchInput = document.getElementById("legendsSearch");
        if (searchInput) {
            searchInput.addEventListener("input", () => {
                legendsSearchTerm = normalizeText(searchInput.value);
                applyLegendsFilters();
            });
        }

        document.querySelectorAll(".pos-filter-btn[data-pos]").forEach((btn) => {
            btn.addEventListener("click", () => {
                legendsPosFilter = btn.dataset.pos || "ALL";
                document.querySelectorAll(".pos-filter-btn").forEach((b) => b.classList.toggle("active", b === btn));
                applyLegendsFilters();
            });
        });

        const toggleAllBtn = document.getElementById("btnLegendsTopAll");
        if (toggleAllBtn) {
            toggleAllBtn.addEventListener("click", () => {
                legendsShowAll = !legendsShowAll;
                toggleAllBtn.classList.toggle("active", legendsShowAll);
                toggleAllBtn.setAttribute("aria-pressed", legendsShowAll ? "true" : "false");
                toggleAllBtn.innerHTML = legendsShowAll
                    ? '<i class="fa-solid fa-compress"></i> Vista compacta (Top 8/10)'
                    : '<i class="fa-solid fa-list-ol"></i> Ver Top 15 completo';
                applyLegendsFilters();
            });
        }

        const chartToggleBtn = document.getElementById("btnToggleLegendsChart");
        const chartPanel = document.getElementById("legendsAnalyticsPanel");
        if (chartToggleBtn && chartPanel) {
            chartToggleBtn.addEventListener("click", () => {
                const opening = chartPanel.hidden;
                chartPanel.hidden = !opening;
                chartToggleBtn.classList.toggle("active", opening);
                chartToggleBtn.setAttribute("aria-expanded", opening ? "true" : "false");
                if (opening) renderLegendsChart();
            });
        }

        document.querySelectorAll(".legend-chart-mode-btn[data-mode]").forEach((btn) => {
            btn.addEventListener("click", () => {
                legendsChartMode = btn.dataset.mode || "goles";
                document.querySelectorAll(".legend-chart-mode-btn").forEach((b) => b.classList.toggle("active", b === btn));
                renderLegendsChart();
            });
        });

        const exportBtn = document.getElementById("btnExportLegendsCsv");
        if (exportBtn) {
            exportBtn.addEventListener("click", exportVisibleLegendsCsv);
        }

        applyLegendsFilters();
    }

    /* ----------------------------------------------------------------------
       4. TAB 3: VITRINA INTERACTIVA DE TROFEOS POR CLUB
       ---------------------------------------------------------------------- */
    function seleccionarClubVitrina(clubId, updateUrl = true) {
        const clubs = boot.clubes || [];
        const club = clubs.find((c) => c.id === clubId) || clubs[0];
        if (!club) return;

        document.querySelectorAll(".club-select-item[data-club-id]").forEach((item) => {
            const isSelected = item.dataset.clubId === club.id;
            item.classList.toggle("active", isSelected);
            item.setAttribute("aria-selected", isSelected ? "true" : "false");
        });

        const showcaseBox = document.getElementById("trophy-showcase-box");
        if (showcaseBox) {
            showcaseBox.style.setProperty("--club-glow", hexToRgba(club.color, 0.24));
        }

        const crestEl = document.getElementById("showcase-crest");
        if (crestEl) {
            crestEl.src = club.escudo || DEFAULT_CREST;
            crestEl.alt = club.nombre || "Escudo del club";
        }

        const nameEl = document.getElementById("showcase-nombre");
        if (nameEl) nameEl.textContent = club.nombre || "";

        const clubLink = document.getElementById("showcase-club-link");
        if (clubLink) {
            clubLink.href = `/equipo/${encodeURIComponent(club.id)}`;
        }

        const champMatch = (boot.campeones || []).find((ch) => ch.club_id === club.id);
        const duelBtn = document.getElementById("showcase-duel-btn");
        if (duelBtn) {
            if (champMatch) {
                duelBtn.hidden = false;
                duelBtn.dataset.champId = champMatch.id;
            } else {
                duelBtn.hidden = true;
                delete duelBtn.dataset.champId;
            }
        }

        const counterEl = document.getElementById("showcase-trophy-counter");
        if (counterEl) {
            const divText = club.division ? `${club.division}ª División` : "Visual ESMS";
            const totalBadge = club.total_titulos > 0
                ? `<span class="record-badge badge-gold" style="margin:0;"><i class="fa-solid fa-trophy"></i> ${club.total_titulos} ${club.total_titulos === 1 ? "Título Oficial" : "Títulos Oficiales"}</span>`
                : `<span class="card-tag-muted">Sin títulos oficiales en palmarés</span>`;
            counterEl.innerHTML = `${totalBadge}<span class="card-tag-muted">${escapeHtml(divText)}</span>`;
        }

        const bdEl = document.getElementById("showcase-breakdown");
        if (bdEl) {
            const items = [
                { lbl: "1ª Div", val: club.total_primera || 0 },
                { lbl: "Copa Rey", val: club.total_rey || 0 },
                { lbl: "Supercopa", val: club.total_supercopa || 0 },
                { lbl: "Federación", val: club.total_federacion || 0 },
                { lbl: "2ª Div", val: club.total_segunda || 0 },
                { lbl: "Regional", val: club.total_regional || 0 }
            ];
            bdEl.innerHTML = items
                .map((it) => `
                    <div class="breakdown-mini ${it.val > 0 ? "has-val" : ""}">
                        <div class="breakdown-mini-val">${it.val}</div>
                        <div class="breakdown-mini-lbl">${it.lbl}</div>
                    </div>
                `)
                .join("");
        }

        const container = document.getElementById("showcase-trophies-container");
        if (container) {
            if (club.titulos && club.titulos.length > 0) {
                container.innerHTML = `<div class="trophy-grid">${club.titulos
                    .map((t) => `
                        <div class="trophy-slot">
                            <img src="${escapeHtml(t.trofeo_img || DEFAULT_CREST)}" alt="${escapeHtml(t.competicion)}" onerror="this.src='/static/escudos/default.png'">
                            <div class="trophy-slot-name">${escapeHtml(t.emoji || "🏆")} ${escapeHtml(t.competicion)}</div>
                            <div class="trophy-slot-season">${escapeHtml(t.temporada)}</div>
                        </div>
                    `)
                    .join("")}</div>`;
            } else {
                container.innerHTML = `
                    <div class="trophy-empty-state">
                        <i class="fa-solid fa-trophy" style="font-size: 2.8rem; color: #334155; margin-bottom: 12px;"></i>
                        <h4 style="margin:0; font-size: 1.05rem; color: #e2e8f0;">En busca de su primera estrella</h4>
                        <p style="font-size: 0.85rem; margin: 6px 0 0;">${escapeHtml(club.nombre)} aún no ha conquistado un trofeo oficial en la Visual ESMS.</p>
                    </div>
                `;
            }
        }

        if (updateUrl && window.history && typeof window.history.replaceState === "function" && activeTab === "vitrina") {
            const url = new URL(window.location.href);
            url.searchParams.set("tab", "vitrina");
            url.searchParams.set("club", club.id);
            window.history.replaceState({}, "", url.toString());
        }
    }

    function filterVitrinaClubs(mode, term) {
        const normalized = normalizeText(term);
        document.querySelectorAll(".club-select-item[data-club-id]").forEach((item) => {
            const clubName = normalizeText(item.dataset.clubName);
            const hasTitles = Number(item.dataset.clubTitles || 0) > 0;
            const matchesMode = mode !== "titles" || hasTitles;
            const matchesSearch = !normalized || clubName.includes(normalized);
            item.hidden = !(matchesMode && matchesSearch);
        });
    }

    function bindVitrinaControls() {
        let currentMode = "all";
        let currentTerm = "";

        document.querySelectorAll(".club-select-item[data-club-id]").forEach((item) => {
            item.addEventListener("click", () => seleccionarClubVitrina(item.dataset.clubId, true));
            item.addEventListener("keydown", (e) => {
                if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    seleccionarClubVitrina(item.dataset.clubId, true);
                }
            });
        });

        const searchEl = document.getElementById("clubVitrinaSearch");
        if (searchEl) {
            searchEl.addEventListener("input", () => {
                currentTerm = searchEl.value;
                filterVitrinaClubs(currentMode, currentTerm);
            });
        }

        document.querySelectorAll(".vitrina-filter-btn[data-mode]").forEach((btn) => {
            btn.addEventListener("click", () => {
                currentMode = btn.dataset.mode || "all";
                document.querySelectorAll(".vitrina-filter-btn").forEach((b) => b.classList.toggle("active", b === btn));
                filterVitrinaClubs(currentMode, currentTerm);
            });
        });

        const duelBtn = document.getElementById("showcase-duel-btn");
        if (duelBtn) {
            duelBtn.addEventListener("click", () => {
                const champId = duelBtn.dataset.champId;
                const selA = document.getElementById("sel-champ-a");
                if (selA && champId) selA.value = champId;
                setActiveTab("campeones", true);
            });
        }

        document.querySelectorAll(".btn-open-vitrina-club[data-club-id]").forEach((btn) => {
            btn.addEventListener("click", () => {
                const cid = btn.dataset.clubId;
                setActiveTab("vitrina", true);
                seleccionarClubVitrina(cid, true);
            });
        });

        if (boot.initialClub) {
            const exists = (boot.clubes || []).some((c) => c.id === boot.initialClub);
            if (exists) seleccionarClubVitrina(boot.initialClub, false);
        } else if ((boot.clubes || []).length > 0) {
            seleccionarClubVitrina(boot.clubes[0].id, false);
        }
    }

    /* ----------------------------------------------------------------------
       5. TAB 4: GRÁFICO DEL MEDALLERO OFICIAL (Chart.js)
       ---------------------------------------------------------------------- */
    function renderMedalleroChart() {
        const canvas = document.getElementById("palmaresMedalleroChart");
        if (!canvas || typeof window.Chart === "undefined") return;

        const medallero = boot.medallero || [];
        if (!medallero.length) return;

        if (medalleroChartInstance) medalleroChartInstance.destroy();
        medalleroChartInstance = new window.Chart(canvas.getContext("2d"), {
            type: "bar",
            data: {
                labels: medallero.map((m) => m.nombre),
                datasets: [
                    { label: "Primera", data: medallero.map((m) => m.primera || 0), backgroundColor: "#fbbf24" },
                    { label: "Copa del Rey", data: medallero.map((m) => m.rey || 0), backgroundColor: "#a855f7" },
                    { label: "Supercopa", data: medallero.map((m) => m.supercopa || 0), backgroundColor: "#6366f1" },
                    { label: "Federación", data: medallero.map((m) => m.federacion || 0), backgroundColor: "#14b8a6" },
                    { label: "Segunda", data: medallero.map((m) => m.segunda || 0), backgroundColor: "#38bdf8" },
                    { label: "Regional", data: medallero.map((m) => m.regional || 0), backgroundColor: "#f97316" }
                ]
            },
            options: {
                indexAxis: "y",
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: "bottom",
                        labels: { color: "#cbd5e1", boxWidth: 12, font: { family: "Inter", size: 11, weight: "700" } }
                    },
                    tooltip: {
                        backgroundColor: "#0f172a",
                        borderColor: "rgba(251, 191, 36, 0.45)",
                        borderWidth: 1,
                        titleColor: "#fbbf24",
                        bodyColor: "#f8fafc"
                    }
                },
                scales: {
                    x: {
                        stacked: true,
                        ticks: { stepSize: 1, color: "#94a3b8", font: { family: "JetBrains Mono" } },
                        grid: { color: "rgba(148, 163, 184, 0.12)" }
                    },
                    y: {
                        stacked: true,
                        ticks: { color: "#f8fafc", font: { family: "Inter", weight: "700", size: 11 } },
                        grid: { display: false }
                    }
                }
            }
        });
    }

    /* ----------------------------------------------------------------------
       6. TAB 5: COMPARADOR HISTÓRICO DE CAMPEONES (CÁLCULO CORREGIDO + RADAR)
       ---------------------------------------------------------------------- */
    function championHasStats(c) {
        return Boolean(c && c.estadisticas_disponibles !== false && Number(c.partidos || 0) > 0);
    }

    function renderDuelRadar(a, b) {
        const canvas = document.getElementById("duelRadarChart");
        if (!canvas || typeof window.Chart === "undefined") return;

        const hasA = championHasStats(a);
        const hasB = championHasStats(b);

        const pjA = Math.max(1, Number(a.partidos || 1));
        const pjB = Math.max(1, Number(b.partidos || 1));

        const gfPgA = hasA ? Number(a.goles_favor || 0) / pjA : 0;
        const gfPgB = hasB ? Number(b.goles_favor || 0) / pjB : 0;
        const maxGfPg = Math.max(gfPgA, gfPgB, 2.8);

        const gcPgA = hasA ? Number(a.goles_contra || 0) / pjA : 0;
        const gcPgB = hasB ? Number(b.goles_contra || 0) / pjB : 0;
        const solidezA = hasA ? Math.max(10, Math.min(100, Math.round((1 - Math.min(gcPgA, 2.0) / 2.2) * 100))) : 0;
        const solidezB = hasB ? Math.max(10, Math.min(100, Math.round((1 - Math.min(gcPgB, 2.0) / 2.2) * 100))) : 0;

        const dgPgA = hasA ? Number(a.dif_goles || 0) / pjA : 0;
        const dgPgB = hasB ? Number(b.dif_goles || 0) / pjB : 0;
        const maxDgPg = Math.max(dgPgA, dgPgB, 2.5);

        const winRateA = hasA ? (Number(a.victorias || 0) / pjA) * 100 : 0;
        const winRateB = hasB ? (Number(b.victorias || 0) / pjB) * 100 : 0;

        const datasets = [];
        if (hasA) {
            datasets.push({
                label: `${a.club_nombre} (${a.temporada_nombre})`,
                data: [
                    Math.round(Number(a.efectividad_pct || 0)),
                    Math.round(winRateA),
                    Math.round((gfPgA / maxGfPg) * 100),
                    solidezA,
                    Math.max(10, Math.round((Math.max(0, dgPgA) / maxDgPg) * 100))
                ],
                backgroundColor: "rgba(251, 191, 36, 0.2)",
                borderColor: "#fbbf24",
                pointBackgroundColor: "#fbbf24",
                borderWidth: 2
            });
        }
        if (hasB) {
            datasets.push({
                label: `${b.club_nombre} (${b.temporada_nombre})`,
                data: [
                    Math.round(Number(b.efectividad_pct || 0)),
                    Math.round(winRateB),
                    Math.round((gfPgB / maxGfPg) * 100),
                    solidezB,
                    Math.max(10, Math.round((Math.max(0, dgPgB) / maxDgPg) * 100))
                ],
                backgroundColor: "rgba(56, 189, 248, 0.2)",
                borderColor: "#38bdf8",
                pointBackgroundColor: "#38bdf8",
                borderWidth: 2
            });
        }

        if (!datasets.length) {
            datasets.push({
                label: "Ediciones sin actas en disco",
                data: [0, 0, 0, 0, 0],
                backgroundColor: "rgba(148, 163, 184, 0.12)",
                borderColor: "#64748b",
                pointBackgroundColor: "#64748b",
                borderWidth: 1
            });
        }

        if (duelRadarChartInstance) duelRadarChartInstance.destroy();
        duelRadarChartInstance = new window.Chart(canvas.getContext("2d"), {
            type: "radar",
            data: {
                labels: ["Efectividad %", "% Victorias", "Ataque (GF/P)", "Solidez Def.", "Margen (DG/P)"],
                datasets
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: "bottom",
                        labels: { color: "#e2e8f0", font: { family: "Inter", weight: "700", size: 11 } }
                    }
                },
                scales: {
                    r: {
                        min: 0,
                        max: 100,
                        ticks: { display: false, stepSize: 25 },
                        grid: { color: "rgba(148, 163, 184, 0.16)" },
                        angleLines: { color: "rgba(148, 163, 184, 0.18)" },
                        pointLabels: { color: "#cbd5e1", font: { family: "Inter", size: 11, weight: "700" } }
                    }
                }
            }
        });
    }

    function actualizarDueloCampeones() {
        const list = boot.campeones || [];
        if (!list.length) return;

        const selA = document.getElementById("sel-champ-a");
        const selB = document.getElementById("sel-champ-b");
        if (!selA || !selB) return;

        const a = list.find((c) => c.id === selA.value) || list[0];
        const b = list.find((c) => c.id === selB.value) || list[1] || list[0];

        // Tarjeta A y B
        const cardA = document.getElementById("card-champ-a");
        const cardB = document.getElementById("card-champ-b");
        if (cardA) cardA.style.setProperty("--champ-glow", hexToRgba(a.color, 0.22));
        if (cardB) cardB.style.setProperty("--champ-glow", hexToRgba(b.color, 0.22));

        const setImg = (id, src, alt) => {
            const el = document.getElementById(id);
            if (el) {
                el.src = src || DEFAULT_CREST;
                el.alt = alt || "";
            }
        };
        const setText = (id, val) => {
            const el = document.getElementById(id);
            if (el) el.textContent = val;
        };
        const setHref = (id, href) => {
            const el = document.getElementById(id);
            if (el) el.href = href;
        };

        const hasA = championHasStats(a);
        const hasB = championHasStats(b);

        setImg("crest-champ-a", a.escudo, a.club_nombre);
        setText("nom-champ-a", a.club_nombre);
        setHref("link-champ-a", `/equipo/${encodeURIComponent(a.club_id)}`);
        setText("tit-champ-a", a.titulo);
        setText("desc-champ-a", a.descripcion);
        setText("dos-ved-a", hasA ? `${a.victorias}V - ${a.empates}E - ${a.derrotas}D (${a.partidos} PJ)` : "Sin actas archivadas");
        setText("dos-dg-a", hasA ? `${a.dif_goles >= 0 ? "+" : ""}${a.dif_goles}` : "N/D");
        setText("dos-goleador-a", a.goleador_estrella || "—");
        setText("dos-portero-a", `${a.portero_titular || "—"} • ${a.entrenador || "Visual ESMS"}`);

        setImg("crest-champ-b", b.escudo, b.club_nombre);
        setText("nom-champ-b", b.club_nombre);
        setHref("link-champ-b", `/equipo/${encodeURIComponent(b.club_id)}`);
        setText("tit-champ-b", b.titulo);
        setText("desc-champ-b", b.descripcion);
        setText("dos-ved-b", hasB ? `${b.victorias}V - ${b.empates}E - ${b.derrotas}D (${b.partidos} PJ)` : "Sin actas archivadas");
        setText("dos-dg-b", hasB ? `${b.dif_goles >= 0 ? "+" : ""}${b.dif_goles}` : "N/D");
        setText("dos-goleador-b", b.goleador_estrella || "—");
        setText("dos-portero-b", `${b.portero_titular || "—"} • ${b.entrenador || "Visual ESMS"}`);

        const setBars = (idA, idB, pctA) => {
            document.getElementById(idA).style.width = `${pctA}%`;
            document.getElementById(idB).style.width = `${100 - pctA}%`;
        };

        const pjA = Math.max(1, Number(a.partidos || 1));
        const pjB = Math.max(1, Number(b.partidos || 1));
        const efA = Number(a.efectividad_pct || 0);
        const efB = Number(b.efectividad_pct || 0);
        const gfPgA = Number(a.goles_favor || 0) / pjA;
        const gfPgB = Number(b.goles_favor || 0) / pjB;
        const gcPgA = Number(a.goles_contra || 0) / pjA;
        const gcPgB = Number(b.goles_contra || 0) / pjB;
        const dgPgA = Number(a.dif_goles || 0) / pjA;
        const dgPgB = Number(b.dif_goles || 0) / pjB;

        if (!hasA || !hasB) {
            setText("label-pts-a", hasA ? (Number(a.puntos || 0) > 0 ? `${a.puntos} pts` : `${a.victorias} vic. (${a.partidos} PJ)`) : "Sin acta");
            setText("label-pts-b", hasB ? (Number(b.puntos || 0) > 0 ? `${b.puntos} pts` : `${b.victorias} vic. (${b.partidos} PJ)`) : "Sin acta");
            setText("label-efec-a", hasA ? `${efA}%` : "N/D");
            setText("label-efec-b", hasB ? `${efB}%` : "N/D");
            setText("label-gf-a", hasA ? `${a.goles_favor} GF (${gfPgA.toFixed(2)}/p)` : "N/D");
            setText("label-gf-b", hasB ? `${b.goles_favor} GF (${gfPgB.toFixed(2)}/p)` : "N/D");
            setText("label-gc-a", hasA ? `${a.goles_contra} GC (${gcPgA.toFixed(2)}/p)` : "N/D");
            setText("label-gc-b", hasB ? `${b.goles_contra} GC (${gcPgB.toFixed(2)}/p)` : "N/D");
            setText("label-dg-a", hasA ? `${a.dif_goles >= 0 ? "+" : ""}${a.dif_goles} (${dgPgA.toFixed(2)}/p)` : "N/D");
            setText("label-dg-b", hasB ? `${b.dif_goles >= 0 ? "+" : ""}${b.dif_goles} (${dgPgB.toFixed(2)}/p)` : "N/D");

            setBars("bar-pts-a", "bar-pts-b", 50);
            setBars("bar-efec-a", "bar-efec-b", 50);
            setBars("bar-gf-a", "bar-gf-b", 50);
            setBars("bar-gc-a", "bar-gc-b", 50);
            setBars("bar-dg-a", "bar-dg-b", 50);

            if (cardA && cardB) {
                cardA.classList.remove("winner");
                cardB.classList.remove("winner");
            }

            const verdictEl = document.getElementById("duel-verdict-text");
            if (verdictEl) {
                if (!hasA && !hasB) {
                    verdictEl.textContent = `Duelo oficial entre campeones (${a.club_nombre} vs ${b.club_nombre}); ninguna de las dos ediciones dispone de actas de partido archivadas en disco.`;
                } else {
                    const missing = !hasA ? `${a.club_nombre} (${a.temporada_nombre})` : `${b.club_nombre} (${b.temporada_nombre})`;
                    verdictEl.textContent = `Comparativa parcial: ${missing} figura en el palmarés oficial pero sin actas de partido archivadas en disco para esa edición.`;
                }
            }

            renderDuelRadar(a, b);
            return;
        }

        // Barras 1: Rendimiento / Puntos o Victorias
        const usePts = Number(a.puntos || 0) > 0 && Number(b.puntos || 0) > 0;
        const valRendA = usePts ? Number(a.puntos || 0) : Number(a.victorias || 0);
        const valRendB = usePts ? Number(b.puntos || 0) : Number(b.victorias || 0);
        setText("label-pts-a", usePts ? `${a.puntos} pts` : `${a.victorias} vic. (${a.partidos} PJ)`);
        setText("label-pts-b", usePts ? `${b.puntos} pts` : `${b.victorias} vic. (${b.partidos} PJ)`);
        const totalRend = Math.max(1, valRendA + valRendB);
        setBars("bar-pts-a", "bar-pts-b", Math.round((valRendA / totalRend) * 100));

        // Barras 2: Efectividad %
        setText("label-efec-a", `${efA}%`);
        setText("label-efec-b", `${efB}%`);
        const totalEf = Math.max(1, efA + efB);
        setBars("bar-efec-a", "bar-efec-b", Math.round((efA / totalEf) * 100));

        // Barras 3: Potencia ofensiva (GF + GF/partido)
        setText("label-gf-a", `${a.goles_favor} GF (${gfPgA.toFixed(2)}/p)`);
        setText("label-gf-b", `${b.goles_favor} GF (${gfPgB.toFixed(2)}/p)`);
        const totalGfPg = Math.max(0.01, gfPgA + gfPgB);
        setBars("bar-gf-a", "bar-gf-b", Math.round((gfPgA / totalGfPg) * 100));

        // Barras 4: Solidez defensiva (INVERSA: menos GC/partido => mayor porcentaje/ventaja)
        setText("label-gc-a", `${a.goles_contra} GC (${gcPgA.toFixed(2)}/p)${gcPgA < gcPgB ? " ★" : ""}`);
        setText("label-gc-b", `${b.goles_contra} GC (${gcPgB.toFixed(2)}/p)${gcPgB < gcPgA ? " ★" : ""}`);
        let pctSolA = 50;
        if (gcPgA + gcPgB > 0) {
            pctSolA = Math.round((gcPgB / (gcPgA + gcPgB)) * 100);
        }
        setBars("bar-gc-a", "bar-gc-b", pctSolA);

        // Barras 5: Diferencial de goles por partido
        setText("label-dg-a", `${a.dif_goles >= 0 ? "+" : ""}${a.dif_goles} (${dgPgA.toFixed(2)}/p)`);
        setText("label-dg-b", `${b.dif_goles >= 0 ? "+" : ""}${b.dif_goles} (${dgPgB.toFixed(2)}/p)`);
        const posDgA = Math.max(0.05, dgPgA);
        const posDgB = Math.max(0.05, dgPgB);
        setBars("bar-dg-a", "bar-dg-b", Math.round((posDgA / (posDgA + posDgB)) * 100));

        // Cálculo dinámico de ganador del duelo
        let ptsWinnerA = 0;
        let ptsWinnerB = 0;
        if (efA > efB) ptsWinnerA += 1;
        else if (efB > efA) ptsWinnerB += 1;

        if (gfPgA > gfPgB) ptsWinnerA += 1;
        else if (gfPgB > gfPgA) ptsWinnerB += 1;

        if (gcPgA < gcPgB) ptsWinnerA += 1;
        else if (gcPgB < gcPgA) ptsWinnerB += 1;

        if (dgPgA > dgPgB) ptsWinnerA += 1;
        else if (dgPgB > dgPgA) ptsWinnerB += 1;

        if (cardA && cardB) {
            cardA.classList.toggle("winner", ptsWinnerA >= ptsWinnerB && a.id !== b.id && ptsWinnerA > ptsWinnerB);
            cardB.classList.toggle("winner", ptsWinnerB > ptsWinnerA && a.id !== b.id);
        }

        const verdictEl = document.getElementById("duel-verdict-text");
        if (verdictEl) {
            if (a.id === b.id) {
                verdictEl.textContent = "Selecciona dos campeones distintos para comparar su dominio estadístico.";
            } else if (ptsWinnerA > ptsWinnerB) {
                verdictEl.textContent = `${a.club_nombre} (${a.temporada_nombre}) domina el cara a cara por ${ptsWinnerA} a ${ptsWinnerB} criterios clave (efectividad, producción por partido y solidez).`;
            } else if (ptsWinnerB > ptsWinnerA) {
                verdictEl.textContent = `${b.club_nombre} (${b.temporada_nombre}) domina el cara a cara por ${ptsWinnerB} a ${ptsWinnerA} criterios clave (efectividad, producción por partido y solidez).`;
            } else {
                verdictEl.textContent = `Empate técnico perfecto (${ptsWinnerA}-${ptsWinnerB}) entre ${a.club_nombre} y ${b.club_nombre} en los indicadores por partido.`;
            }
        }

        renderDuelRadar(a, b);
    }

    function applyDuelPreset(presetKey) {
        const list = boot.campeones || [];
        if (list.length < 2) return;
        const selA = document.getElementById("sel-champ-a");
        const selB = document.getElementById("sel-champ-b");
        if (!selA || !selB) return;

        let pickA = list[0];
        let pickB = list[1];

        if (presetKey === "liga") {
            const ligas = list.filter((c) => c.comp_key === "primera" || normalizeText(c.titulo).includes("primera"));
            if (ligas.length >= 2) {
                pickA = ligas[0];
                pickB = ligas[ligas.length - 1];
            }
        } else if (presetKey === "segunda") {
            const segs = list.filter((c) => c.comp_key === "segunda" || normalizeText(c.titulo).includes("segunda"));
            if (segs.length >= 2) {
                pickA = segs[0];
                pickB = segs[segs.length - 1];
            }
        } else if (presetKey === "rey") {
            const copas = list.filter((c) => c.comp_key === "rey" || normalizeText(c.titulo).includes("copa del rey"));
            if (copas.length >= 2) {
                pickA = copas[0];
                pickB = copas[copas.length - 1];
            }
        } else if (presetKey === "federacion") {
            const feds = list.filter((c) => c.comp_key === "federacion" || normalizeText(c.titulo).includes("federacion"));
            if (feds.length >= 2) {
                pickA = feds[0];
                pickB = feds[feds.length - 1];
            } else if (feds.length === 1) {
                pickA = feds[0];
                pickB = list.find((c) => c.id !== feds[0].id) || list[0];
            }
        } else if (presetKey === "supercopa") {
            const supers = list.filter((c) => c.comp_key === "supercopa" || normalizeText(c.titulo).includes("supercopa"));
            if (supers.length >= 2) {
                pickA = supers[0];
                pickB = supers[supers.length - 1];
            }
        } else if (presetKey === "ataque_defensa") {
            const withStats = list.filter(championHasStats);
            const pool = withStats.length >= 2 ? withStats : list;
            pickA = [...pool].sort((x, y) => (y.goles_favor / Math.max(1, y.partidos)) - (x.goles_favor / Math.max(1, x.partidos)))[0];
            pickB = [...pool].sort((x, y) => (x.goles_contra / Math.max(1, x.partidos)) - (y.goles_contra / Math.max(1, y.partidos)))[0];
            if (pickA.id === pickB.id && pool.length > 1) pickB = pool.find((c) => c.id !== pickA.id) || pool[1];
        }

        selA.value = pickA.id;
        selB.value = pickB.id;
        actualizarDueloCampeones();
    }

    function clearDuelPresetHighlight() {
        document.querySelectorAll(".duel-preset-btn").forEach((b) => b.classList.remove("active"));
    }

    function bindComparadorControls() {
        const selA = document.getElementById("sel-champ-a");
        const selB = document.getElementById("sel-champ-b");
        if (selA) {
            selA.addEventListener("change", () => {
                clearDuelPresetHighlight();
                actualizarDueloCampeones();
            });
        }
        if (selB) {
            selB.addEventListener("change", () => {
                clearDuelPresetHighlight();
                actualizarDueloCampeones();
            });
        }

        document.querySelectorAll(".duel-preset-btn[data-preset]").forEach((btn) => {
            btn.addEventListener("click", () => {
                document.querySelectorAll(".duel-preset-btn").forEach((b) => b.classList.toggle("active", b === btn));
                applyDuelPreset(btn.dataset.preset);
            });
        });

        const copyBtn = document.getElementById("btnCopyDuel");
        if (copyBtn) {
            copyBtn.addEventListener("click", async () => {
                const aNom = document.getElementById("nom-champ-a")?.textContent || "";
                const aTit = document.getElementById("tit-champ-a")?.textContent || "";
                const bNom = document.getElementById("nom-champ-b")?.textContent || "";
                const bTit = document.getElementById("tit-champ-b")?.textContent || "";
                const verdict = document.getElementById("duel-verdict-text")?.textContent || "";
                const summary = [
                    `Visual ESMS — Duelo Histórico de Campeones`,
                    `${aNom} (${aTit}) vs ${bNom} (${bTit})`,
                    `Efectividad: ${document.getElementById("label-efec-a")?.textContent} vs ${document.getElementById("label-efec-b")?.textContent}`,
                    `Ataque: ${document.getElementById("label-gf-a")?.textContent} vs ${document.getElementById("label-gf-b")?.textContent}`,
                    `Solidez: ${document.getElementById("label-gc-a")?.textContent} vs ${document.getElementById("label-gc-b")?.textContent}`,
                    verdict
                ].join("\n");

                try {
                    await navigator.clipboard.writeText(summary);
                    showToast("Comparativa copiada al portapapeles.");
                } catch (_) {
                    showToast("No se pudo acceder al portapapeles.");
                }
            });
        }
    }

    /* ----------------------------------------------------------------------
       INICIALIZACIÓN GLOBAL
       ---------------------------------------------------------------------- */
    document.addEventListener("DOMContentLoaded", () => {
        const bootEl = document.getElementById("records-bootstrap-data");
        if (bootEl) {
            try {
                boot = Object.assign(boot, JSON.parse(bootEl.textContent || "{}"));
            } catch (err) {
                console.error("Error parsing records bootstrap JSON:", err);
            }
        }

        bindTabs();
        bindHeroAndRecordDeck();
        bindLegendsControls();
        bindVitrinaControls();
        bindComparadorControls();

        // Inicializa comparador aunque no sea la pestaña activa para que las barras siempre sean reales
        actualizarDueloCampeones();

        // Respeta tab_activa (?tab=...) sin sobrescribir innecesariamente parámetros iniciales
        const initialTab = normalizeTabKey(boot.initialTab || "records");
        setActiveTab(initialTab, false);
    });
})();
