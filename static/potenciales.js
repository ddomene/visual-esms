/**
 * Visual ESMS — Observatorio de Potenciales V1 & V2 (static/potenciales.js)
 * Gestiona ordenación multicriterio, filtros combinables, comparador 1-a-1,
 * laboratorio analítico Chart.js plegable y exportación CSV.
 */
(function () {
    'use strict';

    document.addEventListener('DOMContentLoaded', function () {
        const workspace = document.getElementById('potWorkspace');
        if (!workspace) return;

        const modo = workspace.dataset.modo || 'v1';
        const jornada = workspace.dataset.jornada || '';
        const storageKey = 'lfv_pot_state_' + modo;

        const viewBtns = document.querySelectorAll('#potViewPills .pot-filter-pill');
        const rangoBtns = document.querySelectorAll('#potRangoPills .pot-rango-pill');
        const searchInput = document.getElementById('clubPotSearch');
        const searchClearBtn = document.getElementById('btnClearPotSearch');
        const resetFiltersBtn = document.getElementById('btnResetFilters');
        const resetSortBtn = document.getElementById('btnResetSort');
        const toggleChartsBtn = document.getElementById('btnToggleCharts');
        const exportCsvBtn = document.getElementById('btnExportCsv');

        const globalContainer = document.getElementById('globalPotContainer');
        const splitContainer = document.getElementById('splitPotContainer');
        const colPrimera = document.getElementById('colPotPrimera');
        const colSegunda = document.getElementById('colPotSegunda');

        const analyticsPanel = document.getElementById('potAnalyticsPanel');
        const chartTabBtns = document.querySelectorAll('#potChartTabs .pot-chart-tab');
        const chartCanvas = document.getElementById('potAnalyticsCanvas');
        const chartWrap = document.getElementById('potChartCanvasWrap');
        const chartSubtitle = document.getElementById('potChartSubtitle');

        const compareBar = document.getElementById('potCompareBar');
        const compareSlots = document.getElementById('potCompareSlots');
        const compareActionWrap = document.getElementById('potCompareActionWrap');

        const STRING_KEYS = new Set(['name', 'rango']);
        const ASC_DEFAULT_KEYS = new Set(['rank', 'name', 'rango', 'edad']);

        const state = {
            view: 'GLOBAL',
            rango: 'ALL',
            query: '',
            chartType: 'stack',
            scatterX: 'edad',
            compare: [],
            sorts: {
                tableGlobalPot: { key: 'rank', dir: 'asc' },
                tablePrimeraPot: { key: 'rank', dir: 'asc' },
                tableSegundaPot: { key: 'rank', dir: 'asc' }
            }
        };

        let activeChart = null;

        function loadSavedState() {
            try {
                const raw = sessionStorage.getItem(storageKey);
                if (!raw) return;
                const saved = JSON.parse(raw);
                if (saved && ['GLOBAL', 'SPLIT', 'DIV1', 'DIV2'].includes(saved.view)) {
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

            if (view === 'GLOBAL') {
                globalContainer.classList.remove('d-none');
                splitContainer.classList.add('d-none');
            } else if (view === 'SPLIT') {
                globalContainer.classList.add('d-none');
                splitContainer.classList.remove('d-none');
                colPrimera.classList.remove('d-none', 'col-xl-12');
                colPrimera.classList.add('col-xl-6');
                colSegunda.classList.remove('d-none', 'col-xl-12');
                colSegunda.classList.add('col-xl-6');
            } else if (view === 'DIV1') {
                globalContainer.classList.add('d-none');
                splitContainer.classList.remove('d-none');
                colPrimera.classList.remove('d-none', 'col-xl-6');
                colPrimera.classList.add('col-xl-12');
                colSegunda.classList.add('d-none');
            } else if (view === 'DIV2') {
                globalContainer.classList.add('d-none');
                splitContainer.classList.remove('d-none');
                colSegunda.classList.remove('d-none', 'col-xl-6');
                colSegunda.classList.add('col-xl-12');
                colPrimera.classList.add('d-none');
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

        function filterSingleTable(tableId, badgeId, emptyId, suffixText) {
            const table = document.getElementById(tableId);
            if (!table) return 0;

            const query = state.query;
            const rango = state.rango;
            const rows = table.querySelectorAll('tbody tr.club-pot-row');
            let count = 0;

            rows.forEach(function (row) {
                const searchTxt = row.dataset.search || '';
                const rowRango = (row.dataset.rango || '').toUpperCase();
                const matchesQuery = !query || searchTxt.indexOf(query) !== -1;
                const matchesRango = rango === 'ALL' || rowRango === rango;
                const show = matchesQuery && matchesRango;

                row.style.display = show ? '' : 'none';
                if (show) count++;
            });

            const badge = document.getElementById(badgeId);
            if (badge) badge.textContent = count + ' ' + suffixText;

            const emptyBox = document.getElementById(emptyId);
            if (emptyBox) emptyBox.classList.toggle('d-none', count > 0);

            updateDynamicSortIndices(tableId);
            return count;
        }

        function applyAllFilters() {
            state.query = searchInput ? searchInput.value.trim().toLowerCase() : '';
            if (searchClearBtn) {
                searchClearBtn.classList.toggle('d-none', !state.query);
            }
            if (resetFiltersBtn) {
                const hasCustomFilter = Boolean(state.query) || state.rango !== 'ALL';
                resetFiltersBtn.classList.toggle('d-none', !hasCustomFilter);
            }

            filterSingleTable('tableGlobalPot', 'badgeCountGlobal', 'emptyGlobalPot', 'Clubes');
            filterSingleTable('tablePrimeraPot', 'badgeCountPrimera', 'emptyPrimeraPot', 'Equipos');
            filterSingleTable('tableSegundaPot', 'badgeCountSegunda', 'emptySegundaPot', 'Equipos');

            updateChartIfOpen();
        }

        function getSortValue(row, key) {
            if (STRING_KEYS.has(key)) {
                return (row.dataset[key] || '').toLowerCase();
            }
            const parsed = parseFloat(row.dataset[key]);
            return Number.isNaN(parsed) ? 0 : parsed;
        }

        function updateDynamicSortIndices(tableId) {
            const table = document.getElementById(tableId);
            const sortCfg = state.sorts[tableId];
            if (!table || !sortCfg) return;

            const showIdx = !(sortCfg.key === 'rank' && sortCfg.dir === 'asc');
            let pos = 1;
            table.querySelectorAll('tbody tr.club-pot-row').forEach(function (row) {
                const idxBadge = row.querySelector('.pot-sort-idx');
                if (!idxBadge) return;
                if (!showIdx || row.style.display === 'none') {
                    idxBadge.classList.add('d-none');
                    idxBadge.textContent = '';
                } else {
                    idxBadge.classList.remove('d-none');
                    idxBadge.textContent = pos + 'º';
                    pos++;
                }
            });
        }

        function updateSortIndicators(tableId, key, dir) {
            const table = document.getElementById(tableId);
            if (!table) return;

            table.querySelectorAll('thead th.pot-sortable').forEach(function (th) {
                th.classList.remove('is-sorted-asc', 'is-sorted-desc');
                const icon = th.querySelector('.pot-sort-icon');
                if (icon) {
                    icon.className = 'fa-solid fa-sort pot-sort-icon';
                }
            });

            table.querySelectorAll('thead .pot-subsort-btn').forEach(function (btn) {
                btn.classList.toggle('is-active', btn.dataset.subsort === key);
            });

            const activeTh = table.querySelector('thead th[data-sort="' + key + '"]') ||
                (table.querySelector('thead .pot-subsort-btn[data-subsort="' + key + '"]')
                    ? table.querySelector('thead .pot-subsort-btn[data-subsort="' + key + '"]').closest('th')
                    : null);

            if (activeTh) {
                activeTh.classList.add(dir === 'asc' ? 'is-sorted-asc' : 'is-sorted-desc');
                const icon = activeTh.querySelector('.pot-sort-icon');
                if (icon) {
                    icon.className = 'fa-solid ' + (dir === 'asc' ? 'fa-sort-up' : 'fa-sort-down') + ' pot-sort-icon';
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

            const rows = Array.from(tbody.querySelectorAll('tr.club-pot-row'));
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
                    cmp = (parseFloat(a.dataset.rank) || 0) - (parseFloat(b.dataset.rank) || 0);
                    return cmp;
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

            table.querySelectorAll('thead th.pot-sortable').forEach(function (th) {
                th.addEventListener('click', function (ev) {
                    if (ev.target.closest('.pot-subsort-btn')) return;
                    const key = th.dataset.sort;
                    if (key) sortTable(tableId, key);
                });
            });

            table.querySelectorAll('thead .pot-subsort-btn').forEach(function (btn) {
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
            document.querySelectorAll('.pot-cmp-btn').forEach(function (btn) {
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
                chip.className = 'pot-compare-chip';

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
                hint.textContent = 'Selecciona un 2º club en la tabla para comparar';
                compareSlots.appendChild(hint);
            }

            compareActionWrap.innerHTML = '';
            if (state.compare.length === 2) {
                const link = document.createElement('a');
                link.className = 'pot-compare-launch';
                link.href = '/comparador?eq1=' + encodeURIComponent(state.compare[0].equipo) +
                    '&eq2=' + encodeURIComponent(state.compare[1].equipo);
                link.innerHTML = '<i class="fa-solid fa-scale-balanced"></i> Comparar cara a cara';
                compareActionWrap.appendChild(link);
            }

            const clearBtn = document.createElement('button');
            clearBtn.type = 'button';
            clearBtn.className = 'pot-tool-btn ms-2';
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

        function getActiveChartRows() {
            let sourceTableId = 'tableGlobalPot';
            if (state.view === 'DIV1') sourceTableId = 'tablePrimeraPot';
            if (state.view === 'DIV2') sourceTableId = 'tableSegundaPot';

            const table = document.getElementById(sourceTableId);
            if (!table) return [];
            return Array.from(table.querySelectorAll('tbody tr.club-pot-row'))
                .filter(function (row) { return row.style.display !== 'none'; });
        }

        function renderAnalyticsChart() {
            if (!analyticsPanel || analyticsPanel.classList.contains('d-none')) return;
            if (!chartCanvas || typeof Chart === 'undefined') return;

            const rows = getActiveChartRows();
            if (chartSubtitle) {
                const divLabel = state.view === 'DIV1' ? '1ª División'
                    : (state.view === 'DIV2' ? '2ª División' : 'Global Visual ESMS');
                chartSubtitle.textContent = divLabel + ' · ' + rows.length + ' clubes visibles';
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
                id: 'lfvScatterLabels',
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
                const top16Data = rows.map(function (r) {
                    return parseFloat(r.dataset.v2) || 0;
                });
                const fondoData = rows.map(function (r) {
                    const tot = parseFloat(r.dataset.total) || 0;
                    const v2 = parseFloat(r.dataset.v2) || 0;
                    return Math.max(0, Number((tot - v2).toFixed(2)));
                });

                const topColor = modo === 'v2' ? '#10b981' : '#0284c7';
                const fondoColor = modo === 'v2' ? '#94a3b8' : '#7dd3fc';

                activeChart = new Chart(chartCanvas.getContext('2d'), {
                    type: 'bar',
                    data: {
                        labels: labels,
                        datasets: [
                            {
                                label: 'Núcleo Top 16 (V2)',
                                data: top16Data,
                                backgroundColor: topColor,
                                borderRadius: 4
                            },
                            {
                                label: 'Fondo de Armario (Resto)',
                                data: fondoData,
                                backgroundColor: fondoColor,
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
                                        const idx = items[0].dataIndex;
                                        const r = rows[idx];
                                        if (!r) return '';
                                        return 'Total: ' + r.dataset.total + ' pts · Conc. V2: ' + r.dataset.conc + '% · Masa: ' + r.dataset.salario + ' M€';
                                    }
                                }
                            }
                        },
                        scales: {
                            x: {
                                stacked: true,
                                grid: { color: '#e2e8f0' },
                                title: { display: true, text: 'Puntos de Potencial Visual ESMS', font: { weight: '700' } }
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
                const useSalario = state.chartType === 'scatter-sal';
                const div1Pts = [];
                const div2Pts = [];

                rows.forEach(function (r) {
                    const pt = {
                        x: parseFloat(useSalario ? r.dataset.salario : r.dataset.edad) || 0,
                        y: parseFloat(r.dataset.main) || 0,
                        code: (r.dataset.equipo || '').toUpperCase(),
                        nombre: r.dataset.nombre || '',
                        edad: r.dataset.edad || '',
                        salario: r.dataset.salario || '',
                        efic: r.dataset.efic || '',
                        conc: r.dataset.conc || ''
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
                                backgroundColor: 'rgba(245, 158, 11, 0.85)',
                                borderColor: '#b45309',
                                borderWidth: 1.5,
                                pointRadius: 6,
                                pointHoverRadius: 8
                            },
                            {
                                label: '2ª División',
                                data: div2Pts,
                                backgroundColor: 'rgba(2, 132, 199, 0.85)',
                                borderColor: '#0369a1',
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
                                        return d.nombre + ' (' + d.code + '): ' + d.y + ' pts | Edad: ' + d.edad + ' | Masa: ' + d.salario + ' M€ (' + d.efic + ' pts/M€)';
                                    }
                                }
                            }
                        },
                        scales: {
                            x: {
                                title: {
                                    display: true,
                                    text: useSalario ? 'Masa Salarial (M€)' : 'Edad Media de Plantilla (años)',
                                    font: { weight: '700' }
                                },
                                grid: { color: '#e2e8f0' }
                            },
                            y: {
                                title: {
                                    display: true,
                                    text: modo === 'v2' ? 'Potencial Top 16 (V2)' : 'Potencial Total Plantilla',
                                    font: { weight: '700' }
                                },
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
                const p1 = Array.from(document.querySelectorAll('#tablePrimeraPot tbody tr.club-pot-row'))
                    .filter(function (r) { return r.style.display !== 'none'; });
                const p2 = Array.from(document.querySelectorAll('#tableSegundaPot tbody tr.club-pot-row'))
                    .filter(function (r) { return r.style.display !== 'none'; });
                exportRows = p1.concat(p2);
            } else {
                exportRows = getActiveChartRows();
            }

            const header = [
                'Pos_Ranking', 'Club', 'Codigo', 'Division', 'Rango_Liga', 'Rango_Copa',
                'Fichas_Corte', 'Edad_Media', 'Potencial_Principal', 'Top16_V2', 'Plantilla_Total',
                'Pct_Concentracion', 'Media_Jugador', 'Umbral_15', 'Salario_ME', 'Eficiencia_Pts_ME',
                'Pot_GK', 'Pot_DF', 'Pot_MF', 'Pot_FW', 'MVP', 'MVP_Pot'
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
                    r.dataset.corteLabel || r.dataset.fichas,
                    r.dataset.edad,
                    r.dataset.main,
                    r.dataset.v2,
                    r.dataset.total,
                    r.dataset.conc,
                    r.dataset.medio,
                    r.dataset.corte,
                    r.dataset.salario,
                    r.dataset.efic,
                    r.dataset.gk,
                    r.dataset.df,
                    r.dataset.mid,
                    r.dataset.fw,
                    r.dataset.mvpNombre,
                    r.dataset.mvp
                ].map(escapeCsv);
                lines.push(cols.join(','));
            });

            const csvContent = '\uFEFF' + lines.join('\r\n');
            const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            const safeJornada = (jornada || 'corte').replace(/[^a-zA-Z0-9_-]/g, '_');
            a.href = url;
            a.download = 'esms_potenciales_' + modo + '_' + safeJornada + '.csv';
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
        }

        // Eventos iniciales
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

        document.querySelectorAll('.pot-empty-reset').forEach(function (btn) {
            btn.addEventListener('click', resetAllFilters);
        });

        if (resetSortBtn) {
            resetSortBtn.addEventListener('click', function () {
                sortTable('tableGlobalPot', 'rank', 'asc');
                sortTable('tablePrimeraPot', 'rank', 'asc');
                sortTable('tableSegundaPot', 'rank', 'asc');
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
            const cmpBtn = ev.target.closest('.pot-cmp-btn');
            if (!cmpBtn) return;
            toggleCompareClub(cmpBtn.dataset.equipo, cmpBtn.dataset.nombre);
        });

        attachTableSorting('tableGlobalPot');
        attachTableSorting('tablePrimeraPot');
        attachTableSorting('tableSegundaPot');

        setActiveView(state.view, false);
        setActiveRango(state.rango, false);
        syncCompareUI();
    });
})();
