/**
 * Visual ESMS — Observatorio de Masas Salariales (static/totales.js)
 * Gestiona ordenación multicriterio, filtros combinables, totales dinámicos,
 * comparador 1-a-1, gráficos Chart.js plegables y exportación CSV.
 */
(function () {
    'use strict';

    document.addEventListener('DOMContentLoaded', function () {
        const workspace = document.getElementById('totWorkspace');
        if (!workspace) return;

        const storageKey = 'lfv_totales_state';

        const viewBtns = document.querySelectorAll('#totalesViewPills .tot-filter-pill');
        const rangoBtns = document.querySelectorAll('#totalesRangoPills .tot-rango-pill');
        const searchInput = document.getElementById('clubSalarySearch');
        const searchClearBtn = document.getElementById('btnClearSalarySearch');
        const resetFiltersBtn = document.getElementById('btnResetFilters');
        const resetSortBtn = document.getElementById('btnResetSort');
        const toggleChartsBtn = document.getElementById('btnToggleCharts');
        const exportCsvBtn = document.getElementById('btnExportCsv');

        const splitContainer = document.getElementById('splitDivisionContainer');
        const colPrimera = document.getElementById('colPrimeraDiv');
        const colSegunda = document.getElementById('colSegundaDiv');
        const globalContainer = document.getElementById('globalRankingContainer');

        const analyticsPanel = document.getElementById('totAnalyticsPanel');
        const chartTabBtns = document.querySelectorAll('#totChartTabs .tot-chart-tab');
        const chartCanvas = document.getElementById('totAnalyticsCanvas');
        const chartWrap = document.getElementById('totChartCanvasWrap');
        const chartSubtitle = document.getElementById('totChartSubtitle');

        const compareBar = document.getElementById('totCompareBar');
        const compareSlots = document.getElementById('totCompareSlots');
        const compareActionWrap = document.getElementById('totCompareActionWrap');

        const STRING_KEYS = new Set(['name', 'rango']);
        const ASC_DEFAULT_KEYS = new Set(['rank', 'name', 'rango']);

        const state = {
            view: 'SPLIT',
            rango: 'ALL',
            query: '',
            chartType: 'stack',
            compare: [],
            sorts: {
                tablePrimera: { key: 'rank', dir: 'asc' },
                tableSegunda: { key: 'rank', dir: 'asc' },
                tableGlobal: { key: 'rank', dir: 'asc' }
            }
        };

        let activeChart = null;

        function loadSavedState() {
            try {
                const raw = sessionStorage.getItem(storageKey);
                if (!raw) return;
                const saved = JSON.parse(raw);
                if (saved && ['SPLIT', 'DIV1', 'DIV2', 'GLOBAL'].includes(saved.view)) {
                    state.view = saved.view;
                }
                if (saved && ['ALL', 'A', 'B', 'C', 'D'].includes(saved.rango)) {
                    state.rango = saved.rango;
                }
            } catch (_) {
                // Ignorar storage bloqueado
            }
        }

        function persistState() {
            try {
                sessionStorage.setItem(storageKey, JSON.stringify({
                    view: state.view,
                    rango: state.rango
                }));
            } catch (_) {
                // Ignorar storage bloqueado
            }
        }

        function setActiveView(view, shouldSave) {
            state.view = view;
            viewBtns.forEach(function (btn) {
                btn.classList.toggle('active', btn.dataset.view === view);
            });

            if (view === 'SPLIT') {
                splitContainer.classList.remove('d-none');
                globalContainer.classList.add('d-none');
                colPrimera.classList.remove('d-none', 'col-xl-12');
                colPrimera.classList.add('col-xl-6');
                colSegunda.classList.remove('d-none', 'col-xl-12');
                colSegunda.classList.add('col-xl-6');
            } else if (view === 'DIV1') {
                splitContainer.classList.remove('d-none');
                globalContainer.classList.add('d-none');
                colPrimera.classList.remove('d-none', 'col-xl-6');
                colPrimera.classList.add('col-xl-12');
                colSegunda.classList.add('d-none');
            } else if (view === 'DIV2') {
                splitContainer.classList.remove('d-none');
                globalContainer.classList.add('d-none');
                colSegunda.classList.remove('d-none', 'col-xl-6');
                colSegunda.classList.add('col-xl-12');
                colPrimera.classList.add('d-none');
            } else if (view === 'GLOBAL') {
                splitContainer.classList.add('d-none');
                globalContainer.classList.remove('d-none');
            }

            if (shouldSave) persistState();
            updateChartIfOpen();
        }

        function setActiveRango(rango, shouldSave) {
            state.rango = rango;
            rangoBtns.forEach(function (btn) {
                btn.classList.toggle('active', btn.dataset.rango === rango);
            });
            if (shouldSave) persistState();
            applyAllFilters();
        }

        function filterSingleTable(cfg) {
            const table = document.getElementById(cfg.tableId);
            if (!table) return;

            const query = state.query;
            const rango = state.rango;
            const rows = table.querySelectorAll('tbody tr.club-sal-row');
            let count = 0;
            let sumHalf = 0;
            let sumFull = 0;

            rows.forEach(function (row) {
                const searchTxt = row.dataset.search || '';
                const rowRango = (row.dataset.rango || '').toUpperCase();
                const sal = parseFloat(row.dataset.sal) || 0;
                const anual = parseFloat(row.dataset.anual) || 0;

                const matchesQuery = !query || searchTxt.indexOf(query) !== -1;
                const matchesRango = rango === 'ALL' || rowRango === rango;
                const show = matchesQuery && matchesRango;

                row.style.display = show ? '' : 'none';
                if (show) {
                    count++;
                    sumHalf += sal;
                    sumFull += anual;
                }
            });

            const badge = document.getElementById(cfg.badgeId);
            if (badge) badge.textContent = count + ' ' + cfg.suffix;

            const elHalf = document.getElementById(cfg.sumHalfId);
            if (elHalf) elHalf.textContent = sumHalf.toFixed(2) + ' M€';

            const elFull = document.getElementById(cfg.sumFullId);
            if (elFull) elFull.textContent = sumFull.toFixed(2) + ' M€';

            const elLabel = document.getElementById(cfg.labelId);
            if (elLabel) {
                const media = count > 0 ? (sumHalf / count) : 0;
                elLabel.textContent = cfg.prefix + ' (' + count + ' clubes · Media: ' + media.toFixed(2) + ' M€)';
            }

            const emptyBox = document.getElementById(cfg.emptyId);
            if (emptyBox) emptyBox.classList.toggle('d-none', count > 0);

            updateDynamicSortIndices(cfg.tableId);
        }

        function applyAllFilters() {
            state.query = searchInput ? searchInput.value.trim().toLowerCase() : '';
            if (searchClearBtn) {
                searchClearBtn.classList.toggle('d-none', !state.query);
            }
            if (resetFiltersBtn) {
                const hasCustom = Boolean(state.query) || state.rango !== 'ALL';
                resetFiltersBtn.classList.toggle('d-none', !hasCustom);
            }

            filterSingleTable({
                tableId: 'tablePrimera',
                badgeId: 'badgeCountPrimera',
                sumHalfId: 'footSumPrimera',
                sumFullId: 'footAnualPrimera',
                labelId: 'footLabelPrimera',
                emptyId: 'emptyPrimera',
                suffix: 'Equipos',
                prefix: 'Total 1ª División'
            });
            filterSingleTable({
                tableId: 'tableSegunda',
                badgeId: 'badgeCountSegunda',
                sumHalfId: 'footSumSegunda',
                sumFullId: 'footAnualSegunda',
                labelId: 'footLabelSegunda',
                emptyId: 'emptySegunda',
                suffix: 'Equipos',
                prefix: 'Total 2ª División'
            });
            filterSingleTable({
                tableId: 'tableGlobal',
                badgeId: 'badgeCountGlobal',
                sumHalfId: 'footSumGlobal',
                sumFullId: 'footAnualGlobal',
                labelId: 'footLabelGlobal',
                emptyId: 'emptyGlobal',
                suffix: 'Clubes',
                prefix: 'Volumen Total Visual ESMS'
            });

            updateChartIfOpen();
        }

        function getSortValue(row, key) {
            if (STRING_KEYS.has(key)) {
                return (row.dataset[key] || '').toLowerCase();
            }
            const val = parseFloat(row.dataset[key]);
            return Number.isNaN(val) ? 0 : val;
        }

        function updateDynamicSortIndices(tableId) {
            const table = document.getElementById(tableId);
            const cfg = state.sorts[tableId];
            if (!table || !cfg) return;

            const showIdx = !(cfg.key === 'rank' && cfg.dir === 'asc');
            let pos = 1;
            table.querySelectorAll('tbody tr.club-sal-row').forEach(function (row) {
                const badge = row.querySelector('.tot-sort-idx');
                if (!badge) return;
                if (!showIdx || row.style.display === 'none') {
                    badge.classList.add('d-none');
                    badge.textContent = '';
                } else {
                    badge.classList.remove('d-none');
                    badge.textContent = pos + 'º';
                    pos++;
                }
            });
        }

        function updateSortIndicators(tableId, key, dir) {
            const table = document.getElementById(tableId);
            if (!table) return;

            table.querySelectorAll('thead th.tot-sortable').forEach(function (th) {
                th.classList.remove('is-sorted-asc', 'is-sorted-desc');
                const icon = th.querySelector('.tot-sort-icon');
                if (icon) icon.className = 'fa-solid fa-sort tot-sort-icon';
            });

            table.querySelectorAll('thead .tot-subsort-btn').forEach(function (btn) {
                btn.classList.toggle('is-active', btn.dataset.subsort === key);
            });

            const activeTh = table.querySelector('thead th[data-sort="' + key + '"]') ||
                (table.querySelector('thead .tot-subsort-btn[data-subsort="' + key + '"]')
                    ? table.querySelector('thead .tot-subsort-btn[data-subsort="' + key + '"]').closest('th')
                    : null);

            if (activeTh) {
                activeTh.classList.add(dir === 'asc' ? 'is-sorted-asc' : 'is-sorted-desc');
                const icon = activeTh.querySelector('.tot-sort-icon');
                if (icon) {
                    icon.className = 'fa-solid ' + (dir === 'asc' ? 'fa-sort-up' : 'fa-sort-down') + ' tot-sort-icon';
                }
            }

            if (resetSortBtn) {
                const anySorted = Object.keys(state.sorts).some(function (id) {
                    return state.sorts[id].key !== 'rank' || state.sorts[id].dir !== 'asc';
                });
                resetSortBtn.classList.toggle('d-none', !anySorted);
            }
        }

        function sortTable(tableId, key, forcedDir) {
            const table = document.getElementById(tableId);
            if (!table) return;
            const tbody = table.querySelector('tbody');
            if (!tbody) return;

            const current = state.sorts[tableId] || { key: 'rank', dir: 'asc' };
            let nextDir;
            if (forcedDir) {
                nextDir = forcedDir;
            } else if (current.key === key) {
                nextDir = current.dir === 'asc' ? 'desc' : 'asc';
            } else {
                nextDir = ASC_DEFAULT_KEYS.has(key) ? 'asc' : 'desc';
            }

            state.sorts[tableId] = { key: key, dir: nextDir };

            const rows = Array.from(tbody.querySelectorAll('tr.club-sal-row'));
            rows.sort(function (a, b) {
                const va = getSortValue(a, key);
                const vb = getSortValue(b, key);
                let cmp = 0;

                if (typeof va === 'string' && typeof vb === 'string') {
                    cmp = va.localeCompare(vb, 'es');
                } else {
                    cmp = va - vb;
                }

                if (cmp === 0) {
                    return (parseFloat(a.dataset.rank) || 0) - (parseFloat(b.dataset.rank) || 0);
                }
                return nextDir === 'asc' ? cmp : -cmp;
            });

            const frag = document.createDocumentFragment();
            rows.forEach(function (r) { frag.appendChild(r); });
            tbody.appendChild(frag);

            updateSortIndicators(tableId, key, nextDir);
            updateDynamicSortIndices(tableId);
            updateChartIfOpen();
        }

        function attachTableSorting(tableId) {
            const table = document.getElementById(tableId);
            if (!table) return;

            table.querySelectorAll('thead th.tot-sortable').forEach(function (th) {
                th.addEventListener('click', function (ev) {
                    if (ev.target.closest('.tot-subsort-btn')) return;
                    const key = th.dataset.sort;
                    if (key) sortTable(tableId, key);
                });
            });

            table.querySelectorAll('thead .tot-subsort-btn').forEach(function (btn) {
                btn.addEventListener('click', function (ev) {
                    ev.stopPropagation();
                    const subKey = btn.dataset.subsort;
                    if (subKey) sortTable(tableId, subKey);
                });
            });

            updateSortIndicators(tableId, 'rank', 'asc');
        }

        function syncCompareUI() {
            const selectedIds = new Set(state.compare.map(function (c) { return c.equipo; }));
            document.querySelectorAll('.tot-cmp-btn').forEach(function (btn) {
                const picked = selectedIds.has(btn.dataset.equipo);
                btn.classList.toggle('is-picked', picked);
                btn.textContent = picked ? '✓ Cmp' : '+ Cmp';
            });

            if (!compareBar || !compareSlots || !compareActionWrap) return;
            if (state.compare.length === 0) {
                compareBar.classList.add('d-none');
                return;
            }

            compareBar.classList.remove('d-none');
            compareSlots.innerHTML = '';

            state.compare.forEach(function (club, idx) {
                if (idx === 1) {
                    const vs = document.createElement('span');
                    vs.className = 'small fw-bold text-secondary';
                    vs.textContent = 'VS';
                    compareSlots.appendChild(vs);
                }
                const chip = document.createElement('span');
                chip.className = 'tot-compare-chip';

                const img = document.createElement('img');
                img.src = '/static/escudos/' + club.equipo + '.png';
                img.alt = club.nombre;
                img.onerror = function () { this.src = '/static/escudos/default.png'; };

                const txt = document.createElement('span');
                txt.textContent = club.nombre;

                const rm = document.createElement('button');
                rm.type = 'button';
                rm.title = 'Quitar de comparación';
                rm.innerHTML = '<i class="fa-solid fa-xmark"></i>';
                rm.addEventListener('click', function () {
                    state.compare = state.compare.filter(function (c) { return c.equipo !== club.equipo; });
                    syncCompareUI();
                });

                chip.appendChild(img);
                chip.appendChild(txt);
                chip.appendChild(rm);
                compareSlots.appendChild(chip);
            });

            if (state.compare.length === 1) {
                const hint = document.createElement('span');
                hint.className = 'small text-secondary ms-1';
                hint.textContent = 'Selecciona un 2º club en cualquier tabla para comparar';
                compareSlots.appendChild(hint);
            }

            compareActionWrap.innerHTML = '';
            if (state.compare.length === 2) {
                const link = document.createElement('a');
                link.className = 'tot-compare-launch';
                link.href = '/comparador?eq1=' + encodeURIComponent(state.compare[0].equipo) +
                    '&eq2=' + encodeURIComponent(state.compare[1].equipo);
                link.innerHTML = '<i class="fa-solid fa-scale-balanced"></i> Comparar cara a cara';
                compareActionWrap.appendChild(link);
            }

            const clearBtn = document.createElement('button');
            clearBtn.type = 'button';
            clearBtn.className = 'tot-tool-btn ms-2';
            clearBtn.textContent = 'Limpiar';
            clearBtn.addEventListener('click', function () {
                state.compare = [];
                syncCompareUI();
            });
            compareActionWrap.appendChild(clearBtn);
        }

        function toggleCompareClub(equipo, nombre) {
            const exists = state.compare.some(function (c) { return c.equipo === equipo; });
            if (exists) {
                state.compare = state.compare.filter(function (c) { return c.equipo !== equipo; });
            } else {
                if (state.compare.length >= 2) {
                    state.compare.shift();
                }
                state.compare.push({ equipo: equipo, nombre: nombre });
            }
            syncCompareUI();
        }

        function getActiveScopeRows() {
            if (state.view === 'DIV1') {
                return Array.from(document.querySelectorAll('#tablePrimera tbody tr.club-sal-row'))
                    .filter(function (r) { return r.style.display !== 'none'; });
            }
            if (state.view === 'DIV2') {
                return Array.from(document.querySelectorAll('#tableSegunda tbody tr.club-sal-row'))
                    .filter(function (r) { return r.style.display !== 'none'; });
            }
            return Array.from(document.querySelectorAll('#tableGlobal tbody tr.club-sal-row'))
                .filter(function (r) { return r.style.display !== 'none'; });
        }

        function renderAnalyticsChart() {
            if (!analyticsPanel || analyticsPanel.classList.contains('d-none')) return;
            if (!chartCanvas || typeof Chart === 'undefined') return;

            const rows = getActiveScopeRows();
            if (chartSubtitle) {
                const label = state.view === 'DIV1' ? '1ª División'
                    : (state.view === 'DIV2' ? '2ª División' : 'Global Visual ESMS');
                chartSubtitle.textContent = label + ' · ' + rows.length + ' clubes visibles';
            }

            if (activeChart) {
                activeChart.destroy();
                activeChart = null;
            }

            if (rows.length === 0) {
                if (chartWrap) chartWrap.style.height = '180px';
                return;
            }

            const labelsPlugin = {
                id: 'lfvTotScatterLabels',
                afterDatasetsDraw: function (chart) {
                    if (chart.config.type !== 'scatter') return;
                    const ctx = chart.ctx;
                    ctx.save();
                    ctx.font = '700 10px "JetBrains Mono", monospace';
                    ctx.textAlign = 'left';
                    ctx.textBaseline = 'middle';
                    chart.data.datasets.forEach(function (dataset, dsIdx) {
                        const meta = chart.getDatasetMeta(dsIdx);
                        meta.data.forEach(function (point, ptIdx) {
                            const raw = dataset.data[ptIdx];
                            if (!raw || !raw.code) return;
                            ctx.fillStyle = '#334155';
                            ctx.fillText(raw.code, point.x + 7, point.y - 5);
                        });
                    });
                    ctx.restore();
                }
            };

            if (state.chartType === 'stack') {
                const dynHeight = Math.max(360, rows.length * 23 + 75);
                if (chartWrap) chartWrap.style.height = dynHeight + 'px';

                const labels = rows.map(function (r) {
                    return '#' + r.dataset.rank + ' ' + (r.dataset.nombre || '').slice(0, 18);
                });
                const starData = rows.map(function (r) {
                    return parseFloat(r.dataset.estrella) || 0;
                });
                const restData = rows.map(function (r) {
                    const tot = parseFloat(r.dataset.sal) || 0;
                    const st = parseFloat(r.dataset.estrella) || 0;
                    return Math.max(0, Number((tot - st).toFixed(2)));
                });

                activeChart = new Chart(chartCanvas.getContext('2d'), {
                    type: 'bar',
                    data: {
                        labels: labels,
                        datasets: [
                            {
                                label: 'Ficha Más Alta (M€)',
                                data: starData,
                                backgroundColor: '#f59e0b',
                                borderRadius: 4
                            },
                            {
                                label: 'Resto de Plantilla (M€)',
                                data: restData,
                                backgroundColor: '#10b981',
                                borderRadius: 4
                            }
                        ]
                    },
                    options: {
                        indexAxis: 'y',
                        responsive: true,
                        maintainAspectRatio: false,
                        interaction: { mode: 'index', intersect: false },
                        plugins: {
                            legend: { position: 'top', labels: { font: { family: 'Inter', weight: '700' } } },
                            tooltip: {
                                callbacks: {
                                    afterBody: function (items) {
                                        if (!items || !items.length) return '';
                                        const r = rows[items[0].dataIndex];
                                        if (!r) return '';
                                        return 'Total 1/2: ' + r.dataset.sal + ' M€ · Anual: ' + r.dataset.anual + ' M€ · Estrella: ' + r.dataset.estrellaNombre + ' · Sec: ' + r.dataset.sec;
                                    }
                                }
                            }
                        },
                        scales: {
                            x: {
                                stacked: true,
                                grid: { color: '#e2e8f0' },
                                title: { display: true, text: 'Masa Salarial 1/2 Temporada (M€)', font: { weight: '700' } }
                            },
                            y: {
                                stacked: true,
                                grid: { display: false },
                                ticks: { font: { family: 'Inter', size: 11, weight: '600' } }
                            }
                        }
                    }
                });
            } else {
                if (chartWrap) chartWrap.style.height = '440px';
                const div1Pts = [];
                const div2Pts = [];

                rows.forEach(function (r) {
                    const pt = {
                        x: parseFloat(r.dataset.sal) || 0,
                        y: parseFloat(r.dataset.pot) || 0,
                        code: (r.dataset.equipo || '').toUpperCase(),
                        nombre: r.dataset.nombre || '',
                        anual: r.dataset.anual || '',
                        efic: r.dataset.efic || '',
                        sec: r.dataset.sec || ''
                    };
                    if (r.dataset.div === '1') div1Pts.push(pt);
                    else div2Pts.push(pt);
                });

                activeChart = new Chart(chartCanvas.getContext('2d'), {
                    type: 'scatter',
                    data: {
                        datasets: [
                            {
                                label: '1ª División',
                                data: div1Pts,
                                backgroundColor: 'rgba(2, 132, 199, 0.85)',
                                borderColor: '#0369a1',
                                borderWidth: 1.5,
                                pointRadius: 6,
                                pointHoverRadius: 8
                            },
                            {
                                label: '2ª División',
                                data: div2Pts,
                                backgroundColor: 'rgba(16, 185, 129, 0.85)',
                                borderColor: '#047857',
                                borderWidth: 1.5,
                                pointRadius: 6,
                                pointHoverRadius: 8
                            }
                        ]
                    },
                    plugins: [labelsPlugin],
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: {
                            legend: { position: 'top', labels: { font: { family: 'Inter', weight: '700' } } },
                            tooltip: {
                                callbacks: {
                                    label: function (ctx) {
                                        const d = ctx.raw;
                                        return d.nombre + ' (' + d.code + '): ' + d.x + ' M€ -> ' + d.y + ' pts (' + d.efic + ' pts/M€ · ' + d.sec + ' sec.)';
                                    }
                                }
                            }
                        },
                        scales: {
                            x: {
                                title: { display: true, text: 'Masa Salarial 1/2 Temporada (M€)', font: { weight: '700' } },
                                grid: { color: '#e2e8f0' }
                            },
                            y: {
                                title: { display: true, text: 'Potencial Total de Plantilla (pts)', font: { weight: '700' } },
                                grid: { color: '#e2e8f0' }
                            }
                        }
                    }
                });
            }
        }

        function updateChartIfOpen() {
            if (analyticsPanel && !analyticsPanel.classList.contains('d-none')) {
                renderAnalyticsChart();
            }
        }

        function escapeCsv(val) {
            const s = String(val == null ? '' : val);
            if (/[",\r\n]/.test(s)) {
                return '"' + s.replace(/"/g, '""') + '"';
            }
            return s;
        }

        function exportCurrentCsv() {
            let exportRows = [];
            if (state.view === 'SPLIT') {
                const p1 = Array.from(document.querySelectorAll('#tablePrimera tbody tr.club-sal-row'))
                    .filter(function (r) { return r.style.display !== 'none'; });
                const p2 = Array.from(document.querySelectorAll('#tableSegunda tbody tr.club-sal-row'))
                    .filter(function (r) { return r.style.display !== 'none'; });
                exportRows = p1.concat(p2);
            } else {
                exportRows = getActiveScopeRows();
            }

            const header = [
                'Pos_Ranking', 'Club', 'Codigo', 'Division', 'Rango_Liga', 'Rango_Copa',
                'Fichas', 'Tarifa_Secundaria', 'Estrella', 'Salario_Estrella_ME',
                'Salario_Medio_ME', 'Potencial_Total', 'Eficiencia_Pts_ME',
                'Masa_Half_ME', 'Proyeccion_Anual_ME'
            ];

            const lines = [header.join(',')];
            exportRows.forEach(function (r) {
                const cols = [
                    r.dataset.rank,
                    r.dataset.nombre,
                    (r.dataset.equipo || '').toUpperCase(),
                    r.dataset.div === '1' ? '1a Division' : '2a Division',
                    r.dataset.rango,
                    r.dataset.rangocopa,
                    r.dataset.fichas,
                    r.dataset.sec,
                    r.dataset.estrellaNombre,
                    r.dataset.estrella,
                    r.dataset.media,
                    r.dataset.pot,
                    r.dataset.efic,
                    r.dataset.sal,
                    r.dataset.anual
                ].map(escapeCsv);
                lines.push(cols.join(','));
            });

            const csvContent = '\uFEFF' + lines.join('\r\n');
            const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = 'esms_masas_salariales.csv';
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
        }

        // Inicialización
        loadSavedState();

        viewBtns.forEach(function (btn) {
            btn.addEventListener('click', function () {
                setActiveView(btn.dataset.view, true);
            });
        });

        rangoBtns.forEach(function (btn) {
            btn.addEventListener('click', function () {
                setActiveRango(btn.dataset.rango, true);
            });
        });

        if (searchInput) {
            searchInput.addEventListener('input', applyAllFilters);
        }

        if (searchClearBtn) {
            searchClearBtn.addEventListener('click', function () {
                if (searchInput) {
                    searchInput.value = '';
                    searchInput.focus();
                }
                applyAllFilters();
            });
        }

        function resetAllFilters() {
            if (searchInput) searchInput.value = '';
            setActiveRango('ALL', true);
        }

        if (resetFiltersBtn) {
            resetFiltersBtn.addEventListener('click', resetAllFilters);
        }

        document.querySelectorAll('.tot-empty-reset').forEach(function (btn) {
            btn.addEventListener('click', resetAllFilters);
        });

        if (resetSortBtn) {
            resetSortBtn.addEventListener('click', function () {
                sortTable('tablePrimera', 'rank', 'asc');
                sortTable('tableSegunda', 'rank', 'asc');
                sortTable('tableGlobal', 'rank', 'asc');
            });
        }

        if (toggleChartsBtn && analyticsPanel) {
            toggleChartsBtn.addEventListener('click', function () {
                const isClosed = analyticsPanel.classList.contains('d-none');
                analyticsPanel.classList.toggle('d-none', !isClosed);
                toggleChartsBtn.classList.toggle('is-open', isClosed);
                toggleChartsBtn.setAttribute('aria-expanded', isClosed ? 'true' : 'false');
                if (isClosed) {
                    renderAnalyticsChart();
                }
            });
        }

        chartTabBtns.forEach(function (tab) {
            tab.addEventListener('click', function () {
                chartTabBtns.forEach(function (t) { t.classList.remove('active'); });
                tab.classList.add('active');
                state.chartType = tab.dataset.chart || 'stack';
                renderAnalyticsChart();
            });
        });

        if (exportCsvBtn) {
            exportCsvBtn.addEventListener('click', exportCurrentCsv);
        }

        document.addEventListener('click', function (ev) {
            const cmpBtn = ev.target.closest('.tot-cmp-btn');
            if (!cmpBtn) return;
            toggleCompareClub(cmpBtn.dataset.equipo, cmpBtn.dataset.nombre);
        });

        attachTableSorting('tablePrimera');
        attachTableSorting('tableSegunda');
        attachTableSorting('tableGlobal');

        setActiveView(state.view, false);
        setActiveRango(state.rango, false);
        syncCompareUI();
    });
})();
