/* ==========================================================================
   Visual ESMS PALMARÉS HISTÓRICO — CLIENT CONTROLLER
   Tabs ARIA + URL Sync + Search + Medallero Sort/Filter + Chart.js + CSV
   ========================================================================== */
(function () {
    "use strict";

    const VALID_PANELS = new Set(["panel-cronologico", "panel-medallero", "panel-galeria"]);
    let medalleroData = [];
    let currentTabId = "panel-cronologico";
    let medalleroFilter = "all";
    let sortKey = "pos";
    let sortDir = "asc";
    let medalleroChart = null;

    function normalizeText(value) {
        return String(value ?? "")
            .normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "")
            .toLowerCase()
            .trim();
    }

    function normalizePanelId(raw) {
        const clean = String(raw || "").toLowerCase().trim();
        if (VALID_PANELS.has(clean)) return clean;
        if (clean === "cronologico" || clean === "medallero" || clean === "galeria") {
            return `panel-${clean}`;
        }
        return "panel-cronologico";
    }

    /* ----------------------------------------------------------------------
       1. PESTAÑAS ACCESIBLES + PERSISTENCIA EN URL (?tab=...)
       ---------------------------------------------------------------------- */
    function setActiveTab(rawTarget, updateUrl = true) {
        const targetId = normalizePanelId(rawTarget);
        currentTabId = targetId;

        document.querySelectorAll(".palmares-tab-btn[data-target]").forEach((btn) => {
            const isSelected = btn.dataset.target === targetId;
            btn.classList.toggle("active", isSelected);
            btn.setAttribute("aria-selected", isSelected ? "true" : "false");
            btn.setAttribute("tabindex", isSelected ? "0" : "-1");
        });

        document.querySelectorAll(".palmares-tab-panel").forEach((panel) => {
            const isActive = panel.id === targetId;
            panel.hidden = !isActive;
        });

        if (updateUrl && window.history && typeof window.history.replaceState === "function") {
            const url = new URL(window.location.href);
            url.searchParams.set("tab", targetId.replace("panel-", ""));
            window.history.replaceState({}, "", url.toString());
        }

        if (targetId === "panel-medallero") {
            const chartPanel = document.getElementById("medalleroChartPanel");
            if (chartPanel && !chartPanel.hidden) {
                renderMedalleroChart();
            }
        }

        updateVisibleCounter();
    }

    function bindTabs() {
        const btns = Array.from(document.querySelectorAll(".palmares-tab-btn[data-target]"));
        btns.forEach((btn, idx) => {
            btn.addEventListener("click", () => setActiveTab(btn.dataset.target, true));
            btn.addEventListener("keydown", (e) => {
                let next = null;
                if (e.key === "ArrowRight") next = (idx + 1) % btns.length;
                else if (e.key === "ArrowLeft") next = (idx - 1 + btns.length) % btns.length;
                else if (e.key === "Home") next = 0;
                else if (e.key === "End") next = btns.length - 1;
                if (next !== null) {
                    e.preventDefault();
                    setActiveTab(btns[next].dataset.target, true);
                    btns[next].focus();
                }
            });
        });
    }

    /* ----------------------------------------------------------------------
       2. BUSCADOR GLOBAL + RESALTADO EN VITRINA + ESTADOS VACÍOS
       ---------------------------------------------------------------------- */
    function updateVisibleCounter() {
        const badge = document.getElementById("palmaresMatchCount");
        if (!badge) return;

        let selector = "#cronologicoTable tbody tr";
        let unit = "temporadas";
        if (currentTabId === "panel-medallero") {
            selector = "#medalleroTable tbody tr";
            unit = "clubes";
        } else if (currentTabId === "panel-galeria") {
            selector = "#panel-galeria .season-gala-card";
            unit = "ediciones";
        }

        const total = document.querySelectorAll(selector).length;
        const visible = document.querySelectorAll(`${selector}:not(.is-pal-hidden)`).length;
        badge.textContent = `${visible} de ${total} ${unit}`;
    }

    function applyAllFilters() {
        const searchEl = document.getElementById("palmaresSearchInput");
        const clearBtn = document.getElementById("palmaresSearchClear");
        const q = normalizeText(searchEl ? searchEl.value : "");

        if (clearBtn) clearBtn.hidden = q.length === 0;

        // Resaltado interactivo en la Vitrina Oficial superior
        document.querySelectorAll(".comp-showcase-grid .comp-trophy-card").forEach((card) => {
            const text = normalizeText(card.textContent);
            const matches = q.length > 0 && text.includes(q);
            card.classList.toggle("is-search-match", matches);
            card.classList.toggle("is-search-dim", q.length > 0 && !matches);
        });

        // 1. Filtrar Tabla Cronológica
        const cronoRows = document.querySelectorAll("#cronologicoTable tbody tr");
        let cronoVis = 0;
        cronoRows.forEach((tr) => {
            const show = !q || normalizeText(tr.textContent).includes(q);
            tr.classList.toggle("is-pal-hidden", !show);
            if (show) cronoVis += 1;
        });
        const emptyCrono = document.getElementById("empty-cronologico");
        if (emptyCrono) emptyCrono.hidden = cronoVis > 0;

        // 2. Filtrar Medallero Histórico (búsqueda + categoría Liga/Copas)
        const medRows = document.querySelectorAll("#medalleroTable tbody tr");
        let medVis = 0;
        medRows.forEach((tr) => {
            const matchesText = !q || normalizeText(tr.textContent).includes(q);
            const ligas = Number(tr.dataset.primera || 0) + Number(tr.dataset.segunda || 0);
            const copas = Number(tr.dataset.rey || 0) + Number(tr.dataset.supercopa || 0) + Number(tr.dataset.federacion || 0) + Number(tr.dataset.regional || 0);

            let matchesCat = true;
            if (medalleroFilter === "liga") matchesCat = ligas > 0;
            else if (medalleroFilter === "copas") matchesCat = copas > 0;

            const show = matchesText && matchesCat;
            tr.classList.toggle("is-pal-hidden", !show);
            if (show) medVis += 1;
        });
        const emptyMed = document.getElementById("empty-medallero");
        if (emptyMed) emptyMed.hidden = medVis > 0;

        // 3. Filtrar Galería de Temporadas
        const galaCards = document.querySelectorAll("#panel-galeria .season-gala-card");
        let galaVis = 0;
        galaCards.forEach((card) => {
            const show = !q || normalizeText(card.textContent).includes(q);
            card.classList.toggle("is-pal-hidden", !show);
            if (show) galaVis += 1;
        });
        const emptyGala = document.getElementById("empty-galeria");
        if (emptyGala) emptyGala.hidden = galaVis > 0;

        updateVisibleCounter();
    }

    function bindSearchAndFilters() {
        const searchEl = document.getElementById("palmaresSearchInput");
        const clearBtn = document.getElementById("palmaresSearchClear");
        if (searchEl) {
            searchEl.addEventListener("input", applyAllFilters);
        }
        if (clearBtn && searchEl) {
            clearBtn.addEventListener("click", () => {
                searchEl.value = "";
                applyAllFilters();
                searchEl.focus();
            });
        }

        document.querySelectorAll(".pal-filter-pill[data-med-filter]").forEach((btn) => {
            btn.addEventListener("click", () => {
                medalleroFilter = btn.dataset.medFilter || "all";
                document.querySelectorAll(".pal-filter-pill[data-med-filter]").forEach((b) => {
                    b.classList.toggle("active", b === btn);
                });
                applyAllFilters();
            });
        });
    }

    /* ----------------------------------------------------------------------
       3. ORDENACIÓN DEL MEDALLERO HISTÓRICO
       ---------------------------------------------------------------------- */
    function sortMedalleroTable(newKey) {
        const tbody = document.querySelector("#medalleroTable tbody");
        if (!tbody) return;

        if (sortKey === newKey) {
            sortDir = sortDir === "desc" ? "asc" : "desc";
        } else {
            sortKey = newKey;
            sortDir = (newKey === "pos" || newKey === "nombre") ? "asc" : "desc";
        }

        const rows = Array.from(tbody.querySelectorAll("tr"));
        rows.sort((a, b) => {
            if (sortKey === "nombre") {
                const va = normalizeText(a.dataset.nombre);
                const vb = normalizeText(b.dataset.nombre);
                return sortDir === "asc" ? va.localeCompare(vb) : vb.localeCompare(va);
            }
            const na = Number(a.dataset[sortKey] || 0);
            const nb = Number(b.dataset[sortKey] || 0);
            if (na !== nb) {
                return sortDir === "asc" ? na - nb : nb - na;
            }
            return Number(a.dataset.pos || 0) - Number(b.dataset.pos || 0);
        });

        rows.forEach((row) => tbody.appendChild(row));

        document.querySelectorAll("#medalleroTable thead th[data-sort-key]").forEach((th) => {
            const active = th.dataset.sortKey === sortKey;
            th.classList.toggle("is-sorted", active);
            th.setAttribute("aria-sort", active ? (sortDir === "asc" ? "ascending" : "descending") : "none");
            const ind = th.querySelector(".sort-indicator");
            if (ind) {
                ind.textContent = active ? (sortDir === "asc" ? "▲" : "▼") : "↕";
            }
        });
    }

    function bindMedalleroSort() {
        document.querySelectorAll("#medalleroTable thead th[data-sort-key]").forEach((th) => {
            th.addEventListener("click", () => sortMedalleroTable(th.dataset.sortKey));
            th.addEventListener("keydown", (e) => {
                if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    sortMedalleroTable(th.dataset.sortKey);
                }
            });
        });
    }

    /* ----------------------------------------------------------------------
       4. GRÁFICO CHART.JS DEL MEDALLERO
       ---------------------------------------------------------------------- */
    function renderMedalleroChart() {
        const canvas = document.getElementById("palmaresMedalleroBarChart");
        if (!canvas || typeof window.Chart === "undefined" || !medalleroData.length) return;

        if (medalleroChart) medalleroChart.destroy();
        medalleroChart = new window.Chart(canvas.getContext("2d"), {
            type: "bar",
            data: {
                labels: medalleroData.map((m) => m.nombre),
                datasets: [
                    { label: "1ª División", data: medalleroData.map((m) => m.primera || 0), backgroundColor: "#f59e0b" },
                    { label: "Copa del Rey", data: medalleroData.map((m) => m.rey || 0), backgroundColor: "#d97706" },
                    { label: "Supercopa Visual ESMS", data: medalleroData.map((m) => m.supercopa || 0), backgroundColor: "#4f46e5" },
                    { label: "Copa Federación", data: medalleroData.map((m) => m.federacion || 0), backgroundColor: "#0d9488" },
                    { label: "2ª División", data: medalleroData.map((m) => m.segunda || 0), backgroundColor: "#0284c7" },
                    { label: "Copa Regional", data: medalleroData.map((m) => m.regional || 0), backgroundColor: "#ea580c" }
                ]
            },
            options: {
                indexAxis: "y",
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: "bottom",
                        labels: { color: "#334155", boxWidth: 12, font: { family: "Inter", size: 11, weight: "700" } }
                    }
                },
                scales: {
                    x: {
                        stacked: true,
                        ticks: { stepSize: 1, color: "#64748b", font: { weight: "700" } },
                        grid: { color: "rgba(148, 163, 184, 0.2)" }
                    },
                    y: {
                        stacked: true,
                        ticks: { color: "#0f172a", font: { family: "Inter", weight: "800", size: 11 } },
                        grid: { display: false }
                    }
                }
            }
        });
    }

    function bindChartToggle() {
        const btn = document.getElementById("btnToggleMedalleroChart");
        const panel = document.getElementById("medalleroChartPanel");
        if (!btn || !panel) return;
        btn.addEventListener("click", () => {
            const opening = panel.hidden;
            panel.hidden = !opening;
            btn.classList.toggle("active", opening);
            btn.setAttribute("aria-expanded", opening ? "true" : "false");
            if (opening) renderMedalleroChart();
        });
    }

    /* ----------------------------------------------------------------------
       5. EXPORTACIÓN CSV DEL PANEL ACTIVO
       ---------------------------------------------------------------------- */
    function exportActiveCsv() {
        let filename = "esms_palmares_cronologico.csv";
        const rows = [];

        if (currentTabId === "panel-medallero") {
            filename = "esms_medallero_historico.csv";
            rows.push(["Pos", "Club", "1a Div", "Copa Rey", "Supercopa", "Federacion", "2a Div", "Regional", "Total", "Conquistas"]);
            document.querySelectorAll("#medalleroTable tbody tr:not(.is-pal-hidden)").forEach((tr) => {
                rows.push([
                    tr.dataset.pos || "",
                    tr.dataset.nombre || "",
                    tr.dataset.primera || 0,
                    tr.dataset.rey || 0,
                    tr.dataset.supercopa || 0,
                    tr.dataset.federacion || 0,
                    tr.dataset.segunda || 0,
                    tr.dataset.regional || 0,
                    tr.dataset.total || 0,
                    tr.dataset.conquistas || ""
                ]);
            });
        } else {
            rows.push(["Temporada", "Primera", "Segunda", "Copa del Rey", "Supercopa Visual ESMS", "Copa Federacion", "Copa Regional"]);
            document.querySelectorAll("#cronologicoTable tbody tr:not(.is-pal-hidden)").forEach((tr) => {
                const cells = Array.from(tr.querySelectorAll("td")).map((td) =>
                    td.textContent.replace(/\s+/g, " ").trim()
                );
                if (cells.length) rows.push(cells);
            });
        }

        const csv = "\uFEFF" + rows
            .map((line) => line.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(","))
            .join("\r\n");

        const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        a.remove();
    }

    /* ----------------------------------------------------------------------
       INICIALIZACIÓN
       ---------------------------------------------------------------------- */
    document.addEventListener("DOMContentLoaded", () => {
        const bootEl = document.getElementById("palmares-bootstrap-data");
        if (bootEl) {
            try {
                const parsed = JSON.parse(bootEl.textContent || "{}");
                medalleroData = parsed.medallero || [];
            } catch (err) {
                console.error("Error parsing palmares bootstrap JSON:", err);
            }
        }

        bindTabs();
        bindSearchAndFilters();
        bindMedalleroSort();
        bindChartToggle();

        const exportBtn = document.getElementById("btnExportPalmaresCsv");
        if (exportBtn) {
            exportBtn.addEventListener("click", exportActiveCsv);
        }

        const params = new URLSearchParams(window.location.search);
        const tabParam = params.get("tab") || (window.location.hash ? window.location.hash.replace("#", "") : "cronologico");
        setActiveTab(tabParam, false);
        applyAllFilters();
    });
})();
