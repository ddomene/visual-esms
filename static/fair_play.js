/**
 * Control Financiero & Fair Play (ESMS 2.0)
 * Gestiona pestañas, deep-linking (?club= / ?tab=), filtros combinados,
 * ordenación de tablas, exportación CSV, auditoría asíncrona y simulador What-If.
 */
(function () {
    'use strict';

    const DEFAULT_CREST_SVG =
        'data:image/svg+xml;utf8,' +
        encodeURIComponent(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none">' +
                '<path d="M32 4L10 12v18c0 14.5 9.4 26.8 22 30 12.6-3.2 22-15.5 22-30V12L32 4z" fill="#e2e8f0" stroke="#94a3b8" stroke-width="3"/>' +
                '<path d="M32 13l-14 5v12c0 10.1 5.9 18.8 14 21.5 8.1-2.7 14-11.4 14-21.5V18l-14-5z" fill="#cbd5e1"/>' +
                '<circle cx="32" cy="30" r="7" fill="#94a3b8"/>' +
            '</svg>'
        );

    const RATING_BADGE_CLASSES = [
        'badge-aaa',
        'badge-aa',
        'badge-a',
        'badge-bbb',
        'badge-bb',
        'badge-b',
        'badge-d'
    ];

    const RATING_MAP = {
        AAA: 'badge-aaa',
        AA: 'badge-aa',
        A: 'badge-a',
        BBB: 'badge-bbb',
        BB: 'badge-bb',
        B: 'badge-b',
        D: 'badge-d'
    };

    /**
     * Escapa caracteres especiales HTML para evitar inyección XSS en innerHTML.
     * @param {*} value
     * @returns {string}
     */
    function escapeHtml(value) {
        if (value === null || value === undefined) return '';
        return String(value)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    /**
     * Formatea una cantidad monetaria en millones (M€) con signo opcional.
     * @param {number|string} amount
     * @param {boolean} [showPlus=false]
     * @returns {string}
     */
    function formatMillions(amount, showPlus) {
        const num = Number(amount) || 0;
        const absStr = Math.abs(num).toLocaleString('en-US', {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2
        });
        if (num < 0) return `-${absStr} M€`;
        if (showPlus && num > 0) return `+${absStr} M€`;
        return `${absStr} M€`;
    }

    /**
     * Aplica las clases surplus-tag / deficit-tag en función del saldo.
     * @param {HTMLElement|null} el
     * @param {number|string} value
     */
    function applyBalanceTone(el, value) {
        if (!el) return;
        const num = Number(value) || 0;
        el.classList.toggle('surplus-tag', num >= 0);
        el.classList.toggle('deficit-tag', num < 0);
    }

    /**
     * Actualiza un badge de rating financiero limpiando clases previas.
     * @param {HTMLElement|null} el
     * @param {string} rating
     * @param {string} [title]
     */
    function applyRatingBadge(el, rating, title) {
        if (!el) return;
        const normalized = String(rating || '').trim().toUpperCase();
        el.classList.remove.apply(el.classList, RATING_BADGE_CLASSES);
        el.classList.add(RATING_MAP[normalized] || 'badge-b');
        el.textContent = normalized || '—';
        if (title) {
            el.title = title;
        }
    }

    /**
     * Muestra una notificación temporal accesible dentro de #ffp-toast-container.
     * @param {string} message
     * @param {'info'|'success'|'error'} [variant='info']
     */
    function showToast(message, variant) {
        let container = document.getElementById('ffp-toast-container');
        if (!container) {
            container = document.createElement('div');
            container.id = 'ffp-toast-container';
            container.setAttribute('aria-live', 'polite');
            document.body.appendChild(container);
        }

        const toast = document.createElement('div');
        const tone = variant || 'info';
        toast.className = `ffp-toast is-${tone}`;

        let iconClass = 'fa-circle-info';
        if (tone === 'success') iconClass = 'fa-circle-check';
        if (tone === 'error') iconClass = 'fa-triangle-exclamation';

        toast.innerHTML =
            `<i class="fa-solid ${iconClass}" aria-hidden="true"></i>` +
            `<span>${escapeHtml(message)}</span>`;
        container.appendChild(toast);

        window.setTimeout(function () {
            toast.style.opacity = '0';
            toast.style.transition = 'opacity 0.25s ease';
            window.setTimeout(function () {
                if (toast.parentNode) toast.parentNode.removeChild(toast);
            }, 260);
        }, 3200);
    }

    /**
     * Activa el fallback SVG cuando falla la carga del escudo de un club.
     */
    function initCrestFallback() {
        document.addEventListener(
            'error',
            function (event) {
                const target = event.target;
                if (!target || target.tagName !== 'IMG') return;
                if (!target.closest('.ffp-workspace')) return;
                if (target.dataset.fallbackApplied === '1') return;
                target.dataset.fallbackApplied = '1';
                target.src = DEFAULT_CREST_SVG;
            },
            true
        );
    }

    /**
     * Exporta filas tabulares a CSV UTF-8 con BOM para compatibilidad directa con Excel.
     * @param {string} filename
     * @param {string[]} headers
     * @param {Array<Array<string|number>>} rows
     */
    function downloadCsv(filename, headers, rows) {
        function escapeCell(cell) {
            const str = String(cell === null || cell === undefined ? '' : cell)
                .replace(/\r?\n/g, ' ')
                .trim();
            if (/[",;\n]/.test(str)) {
                return `"${str.replace(/"/g, '""')}"`;
            }
            return str;
        }

        const lines = [headers.map(escapeCell).join(';')];
        rows.forEach(function (row) {
            lines.push(row.map(escapeCell).join(';'));
        });

        const csvContent = '\uFEFF' + lines.join('\r\n');
        const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        URL.revokeObjectURL(url);
    }

    /**
     * Extrae texto limpio de una celda o su atributo data-export-val.
     * @param {HTMLTableCellElement} cell
     * @returns {string}
     */
    function getExportCellValue(cell) {
        if (!cell) return '';
        if (cell.dataset.exportVal !== undefined) {
            return cell.dataset.exportVal;
        }
        return cell.textContent.replace(/\s+/g, ' ').trim();
    }

    /**
     * Adjunta ordenación cliente reutilizable a una tabla HTML.
     * @param {HTMLTableElement|null} tableEl
     */
    function attachTableSorter(tableEl) {
        if (!tableEl || !tableEl.tBodies || !tableEl.tBodies[0]) return;
        const tbody = tableEl.tBodies[0];
        const headers = Array.prototype.slice.call(
            tableEl.querySelectorAll('thead th.sortable')
        );
        if (!headers.length) return;

        function sortByHeader(th) {
            const colIndex = th.cellIndex;
            const sortType = th.dataset.sortType || 'text';
            const currentDir = th.dataset.sortDir;
            const defaultDir = th.dataset.defaultDir || 'asc';
            const nextDir = currentDir
                ? currentDir === 'asc'
                    ? 'desc'
                    : 'asc'
                : defaultDir;

            headers.forEach(function (sibling) {
                const isCurrent = sibling === th;
                sibling.classList.toggle('is-sorted', isCurrent);
                sibling.setAttribute(
                    'aria-sort',
                    isCurrent
                        ? nextDir === 'asc'
                            ? 'ascending'
                            : 'descending'
                        : 'none'
                );
                if (!isCurrent) {
                    sibling.removeAttribute('data-sort-dir');
                }
                const icon = sibling.querySelector('.sort-indicator');
                if (icon) {
                    icon.classList.remove('fa-sort', 'fa-sort-up', 'fa-sort-down');
                    if (!isCurrent) {
                        icon.classList.add('fa-sort');
                    } else {
                        icon.classList.add(nextDir === 'asc' ? 'fa-sort-up' : 'fa-sort-down');
                    }
                }
            });

            th.dataset.sortDir = nextDir;

            const rows = Array.prototype.slice.call(tbody.rows);
            rows.sort(function (rowA, rowB) {
                const cellA = rowA.cells[colIndex];
                const cellB = rowB.cells[colIndex];
                const rawA =
                    cellA && cellA.dataset.sortVal !== undefined
                        ? cellA.dataset.sortVal
                        : cellA
                          ? cellA.textContent.trim()
                          : '';
                const rawB =
                    cellB && cellB.dataset.sortVal !== undefined
                        ? cellB.dataset.sortVal
                        : cellB
                          ? cellB.textContent.trim()
                          : '';

                let cmp = 0;
                if (sortType === 'num') {
                    const numA = parseFloat(rawA);
                    const numB = parseFloat(rawB);
                    const validA = !Number.isNaN(numA);
                    const validB = !Number.isNaN(numB);
                    if (!validA && !validB) cmp = 0;
                    else if (!validA) return 1;
                    else if (!validB) return -1;
                    else cmp = numA - numB;
                } else {
                    cmp = rawA.localeCompare(rawB, 'es', { sensitivity: 'base' });
                }

                return nextDir === 'asc' ? cmp : -cmp;
            });

            const fragment = document.createDocumentFragment();
            rows.forEach(function (row) {
                fragment.appendChild(row);
            });
            tbody.appendChild(fragment);
        }

        headers.forEach(function (th) {
            if (!th.hasAttribute('tabindex')) th.setAttribute('tabindex', '0');
            if (!th.hasAttribute('aria-sort')) th.setAttribute('aria-sort', 'none');

            th.addEventListener('click', function () {
                sortByHeader(th);
            });
            th.addEventListener('keydown', function (event) {
                if (event.key === 'Enter' || event.key === ' ') {
                    event.preventDefault();
                    sortByHeader(th);
                }
            });
        });
    }

    document.addEventListener('DOMContentLoaded', function () {
        const workspace = document.querySelector('.ffp-workspace');
        if (!workspace) return;

        initCrestFallback();

        // ------------------------------------------------------------------
        // 1. GESTIÓN DE PESTAÑAS Y ACCESIBILIDAD
        // ------------------------------------------------------------------
        const tabButtons = Array.prototype.slice.call(
            workspace.querySelectorAll('.ffp-tab-btn[data-tab]')
        );
        const tabPanels = Array.prototype.slice.call(
            workspace.querySelectorAll('.tab-content')
        );

        function switchTab(targetTabId) {
            if (!targetTabId) return;
            tabButtons.forEach(function (btn) {
                const isActive = btn.dataset.tab === targetTabId;
                btn.classList.toggle('active', isActive);
                btn.setAttribute('aria-selected', isActive ? 'true' : 'false');
                btn.setAttribute('tabindex', isActive ? '0' : '-1');
            });

            tabPanels.forEach(function (panel) {
                const isActive = panel.id === targetTabId;
                panel.classList.toggle('active', isActive);
                panel.hidden = !isActive;
            });
        }

        tabButtons.forEach(function (btn, idx) {
            btn.addEventListener('click', function () {
                switchTab(btn.dataset.tab);
            });

            btn.addEventListener('keydown', function (event) {
                if (!['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(event.key)) return;
                event.preventDefault();
                let nextIdx = idx;
                if (event.key === 'ArrowRight') nextIdx = (idx + 1) % tabButtons.length;
                else if (event.key === 'ArrowLeft')
                    nextIdx = (idx - 1 + tabButtons.length) % tabButtons.length;
                else if (event.key === 'Home') nextIdx = 0;
                else if (event.key === 'End') nextIdx = tabButtons.length - 1;

                const targetBtn = tabButtons[nextIdx];
                if (targetBtn) {
                    switchTab(targetBtn.dataset.tab);
                    targetBtn.focus();
                }
            });
        });

        // ------------------------------------------------------------------
        // 2. TAB 1: MULTI-FILTRO (BÚSQUEDA + ESTADO + RATING) & EXPORTACIÓN
        // ------------------------------------------------------------------
        const generalTable = document.getElementById('tabla-fair-play-general');
        const generalTbody = generalTable && generalTable.tBodies[0];
        const searchInput = document.getElementById('filter-team-search');
        const statusChips = Array.prototype.slice.call(
            workspace.querySelectorAll('.status-chip[data-status]')
        );
        const ratingBtns = Array.prototype.slice.call(
            workspace.querySelectorAll('#rating-filter-ribbon .ffp-rating-filter-btn[data-rating]')
        );
        const visibleCountEl = document.getElementById('ffp-visible-count');
        const emptyStateEl = document.getElementById('ffp-empty-state');
        const resetFilterBtns = [
            document.getElementById('btn-ffp-reset-filters'),
            document.getElementById('btn-ffp-empty-reset')
        ].filter(Boolean);

        const filterState = {
            search: '',
            status: 'ALL',
            rating: 'ALL'
        };

        function syncFilterControlsUI() {
            if (searchInput && searchInput.value !== filterState.search) {
                searchInput.value = filterState.search;
            }
            statusChips.forEach(function (chip) {
                const active = chip.dataset.status === filterState.status;
                chip.classList.toggle('active', active);
                chip.setAttribute('aria-pressed', active ? 'true' : 'false');
            });
            ratingBtns.forEach(function (btn) {
                const active = btn.dataset.rating === filterState.rating;
                btn.classList.toggle('is-active', active);
                btn.setAttribute('aria-pressed', active ? 'true' : 'false');
            });
        }

        function applyFfpFilters() {
            if (!generalTbody) return;
            const rows = Array.prototype.slice.call(generalTbody.rows);
            const total = rows.length;
            const q = filterState.search.trim().toLowerCase();
            let visible = 0;

            rows.forEach(function (row) {
                const name = (row.dataset.name || '').toLowerCase();
                const id = (row.dataset.id || '').toLowerCase();
                const status = row.dataset.status || '';
                const rating = row.dataset.rating || '';

                const matchSearch = !q || name.includes(q) || id.includes(q);
                const matchStatus = filterState.status === 'ALL' || status === filterState.status;
                const matchRating = filterState.rating === 'ALL' || rating === filterState.rating;

                const isMatch = matchSearch && matchStatus && matchRating;
                row.hidden = !isMatch;
                if (isMatch) visible += 1;
            });

            if (visibleCountEl) {
                visibleCountEl.textContent =
                    visible === total ? `${total} clubes` : `${visible} de ${total} clubes`;
            }

            const hasResults = visible > 0;
            if (generalTable) {
                const tableWrap = generalTable.closest('.table-responsive');
                if (tableWrap) tableWrap.hidden = !hasResults;
            }
            if (emptyStateEl) {
                emptyStateEl.hidden = hasResults;
            }
        }

        function resetFfpFilters() {
            filterState.search = '';
            filterState.status = 'ALL';
            filterState.rating = 'ALL';
            syncFilterControlsUI();
            applyFfpFilters();
        }

        if (searchInput) {
            searchInput.addEventListener('input', function (event) {
                filterState.search = event.target.value || '';
                applyFfpFilters();
            });
        }

        statusChips.forEach(function (chip) {
            chip.addEventListener('click', function () {
                filterState.status = chip.dataset.status || 'ALL';
                syncFilterControlsUI();
                applyFfpFilters();
            });
        });

        ratingBtns.forEach(function (btn) {
            btn.addEventListener('click', function () {
                const clicked = btn.dataset.rating || 'ALL';
                filterState.rating =
                    clicked !== 'ALL' && filterState.rating === clicked ? 'ALL' : clicked;
                syncFilterControlsUI();
                applyFfpFilters();
            });
        });

        resetFilterBtns.forEach(function (btn) {
            btn.addEventListener('click', resetFfpFilters);
        });

        applyFfpFilters();

        attachTableSorter(generalTable);
        attachTableSorter(document.getElementById('tabla-moneyball'));

        const btnExportFfp = document.getElementById('btn-ffp-export-csv');
        if (btnExportFfp && generalTable && generalTbody) {
            btnExportFfp.addEventListener('click', function () {
                const headers = [
                    'Rank',
                    'Club',
                    'División',
                    'Tesorería',
                    'Ingresos Dep.',
                    'Masa Anual',
                    'Cierre Est.',
                    'Ratio FFP (%)',
                    'Rating'
                ];
                const visibleRows = Array.prototype.slice
                    .call(generalTbody.rows)
                    .filter(function (row) {
                        return !row.hidden;
                    });

                const csvRows = visibleRows.map(function (row) {
                    const cells = row.cells;
                    return [
                        getExportCellValue(cells[0]),
                        row.dataset.clubNombre || getExportCellValue(cells[1]),
                        getExportCellValue(cells[2]),
                        getExportCellValue(cells[3]),
                        getExportCellValue(cells[4]),
                        getExportCellValue(cells[5]),
                        getExportCellValue(cells[6]),
                        getExportCellValue(cells[7]),
                        getExportCellValue(cells[8])
                    ];
                });

                downloadCsv('control_financiero_ffp.csv', headers, csvRows);
                showToast(`Exportados ${csvRows.length} clubes a control_financiero_ffp.csv`, 'success');
            });
        }

        const btnExportMoneyball = document.getElementById('btn-moneyball-export-csv');
        const moneyballTable = document.getElementById('tabla-moneyball');
        if (btnExportMoneyball && moneyballTable && moneyballTable.tBodies[0]) {
            btnExportMoneyball.addEventListener('click', function () {
                const headers = [
                    'Rank',
                    'Club',
                    'División',
                    'Masa Anual',
                    'Puntos Liga',
                    'Coste por Punto',
                    'Diagnóstico'
                ];
                const csvRows = Array.prototype.slice
                    .call(moneyballTable.tBodies[0].rows)
                    .map(function (row) {
                        const cells = row.cells;
                        return [
                            getExportCellValue(cells[0]),
                            row.dataset.clubNombre || getExportCellValue(cells[1]),
                            getExportCellValue(cells[2]),
                            getExportCellValue(cells[3]),
                            getExportCellValue(cells[4]),
                            getExportCellValue(cells[5]),
                            getExportCellValue(cells[6])
                        ];
                    });

                downloadCsv('ranking_eficiencia_moneyball.csv', headers, csvRows);
                showToast(`Exportados ${csvRows.length} clubes a ranking_eficiencia_moneyball.csv`, 'success');
            });
        }

        // ------------------------------------------------------------------
        // 3. TAB 2: AUDITORÍA INDIVIDUAL & SIMULADOR WHAT-IF
        // ------------------------------------------------------------------
        const selectAuditClub = document.getElementById('select-audit-club');
        const dossierCard = document.getElementById('card-dossier-real');
        const simPosInput = document.getElementById('input-sim-pos');
        const simPosLabel = document.getElementById('label-sim-pos');
        const simFichasInput = document.getElementById('input-sim-fichas');
        const simFichasLabel = document.getElementById('label-sim-fichas');
        const formWhatIf = document.getElementById('form-what-if');
        const btnSimulate = document.getElementById('btn-ejecutar-simulacion');

        function updatePosLabel(val) {
            if (simPosLabel) simPosLabel.textContent = `${val}ª`;
        }

        function updateFichasLabel(val) {
            if (!simFichasLabel) return;
            const num = Number(val) || 0;
            if (num === 0) {
                simFichasLabel.textContent = '0.0 M€ (Sin cambios)';
                return;
            }
            const sign = num > 0 ? '+' : '-';
            simFichasLabel.textContent = `${sign}${Math.abs(num).toFixed(1)} M€`;
        }

        if (simPosInput) {
            simPosInput.addEventListener('input', function (event) {
                updatePosLabel(event.target.value);
            });
        }

        if (simFichasInput) {
            simFichasInput.addEventListener('input', function (event) {
                updateFichasLabel(event.target.value);
            });
        }

        function renderTopEarners(top3) {
            const container = document.getElementById('dossier-top3-list');
            if (!container) return;
            if (!Array.isArray(top3) || !top3.length) {
                container.innerHTML =
                    '<div class="mov-empty">Sin jugadores con ficha registrada en la plantilla.</div>';
                return;
            }
            container.innerHTML = top3
                .map(function (player) {
                    const pct = Number(player.pct_masa || 0).toFixed(1);
                    return (
                        '<div class="earner-row">' +
                            `<span class="earner-name">${escapeHtml(player.nombre)} <small>(${escapeHtml(player.edad)} años)</small></span>` +
                            `<span class="earner-pct">${pct}% masa</span>` +
                            `<span class="earner-val">${escapeHtml(formatMillions(player.sueldo_anual))}</span>` +
                        '</div>'
                    );
                })
                .join('');
        }

        function renderMovements(movimientos) {
            const container = document.getElementById('dossier-movimientos-list');
            if (!container) return;
            if (!Array.isArray(movimientos) || !movimientos.length) {
                container.innerHTML =
                    '<div class="mov-empty">Sin movimientos recientes registrados esta temporada.</div>';
                return;
            }
            container.innerHTML = movimientos
                .map(function (mov) {
                    const amount = Number(mov.cantidad) || 0;
                    const cls = amount >= 0 ? 'is-pos' : 'is-neg';
                    return (
                        '<div class="mov-row">' +
                            `<span class="mov-concept">${escapeHtml(mov.concepto)}</span>` +
                            `<span class="mov-amount ${cls}">${escapeHtml(formatMillions(amount, true))}</span>` +
                        '</div>'
                    );
                })
                .join('');
        }

        function cargarAuditoriaClub(clubId) {
            if (!clubId) return;
            if (dossierCard) dossierCard.classList.add('is-loading');

            fetch(`/api/fair-play/club/${encodeURIComponent(clubId)}`)
                .then(function (response) {
                    if (!response.ok) {
                        throw new Error(`HTTP ${response.status}`);
                    }
                    return response.json();
                })
                .then(function (data) {
                    if (data.status !== 'ok' || !data.club) {
                        throw new Error(data.message || 'Respuesta financiera inválida');
                    }
                    const c = data.club;

                    const crestEl = document.getElementById('dossier-crest');
                    if (crestEl) {
                        delete crestEl.dataset.fallbackApplied;
                        crestEl.src = c.escudo || DEFAULT_CREST_SVG;
                        crestEl.alt = `Escudo de ${c.nombre || clubId}`;
                    }

                    const nameEl = document.getElementById('dossier-nombre');
                    if (nameEl) nameEl.textContent = c.nombre || clubId;

                    const metaEl = document.getElementById('dossier-meta');
                    if (metaEl) {
                        metaEl.textContent = `${c.division_str || ''} · Pos. ${c.posicion_actual || '-'}ª (${c.puntos_liga || 0} pts)`;
                    }

                    const linkEquipo = document.getElementById('dossier-link-equipo');
                    if (linkEquipo) linkEquipo.href = `/equipo/${encodeURIComponent(c.club_id)}`;

                    const linkPresu = document.getElementById('dossier-link-presupuesto');
                    if (linkPresu) linkPresu.href = `/presupuesto/${encodeURIComponent(c.club_id)}`;

                    applyRatingBadge(
                        document.getElementById('dossier-rating-badge'),
                        c.rating,
                        c.etiqueta_rating
                    );

                    const dictamenBox = document.getElementById('dossier-dictamen-box');
                    if (dictamenBox) {
                        dictamenBox.style.setProperty('--dictamen-color', c.color_rating || '#0284c7');
                    }

                    const dictamenText = document.getElementById('dossier-dictamen-text');
                    if (dictamenText) dictamenText.textContent = c.dictamen || '';

                    const saldoActualEl = document.getElementById('dossier-saldo-actual');
                    if (saldoActualEl) saldoActualEl.textContent = formatMillions(c.saldo_actual);

                    const ingresosEl = document.getElementById('dossier-ingresos');
                    if (ingresosEl) ingresosEl.textContent = formatMillions(c.ingresos_deportivos);

                    const ingSubEl = document.getElementById('dossier-ing-sub');
                    if (ingSubEl) {
                        const copas = (Number(c.ingreso_copa) || 0) + (Number(c.ingreso_fede) || 0);
                        ingSubEl.textContent = `Liga: ${formatMillions(c.ingreso_liga)} · Copas: ${formatMillions(copas)}`;
                    }

                    const masaEl = document.getElementById('dossier-masa');
                    if (masaEl) masaEl.textContent = formatMillions(c.masa_anual);

                    const masaSubEl = document.getElementById('dossier-masa-sub');
                    if (masaSubEl) {
                        masaSubEl.textContent = `${c.num_jugadores || 0} fichas · Media: ${formatMillions(c.salario_medio)}`;
                    }

                    const cierreEl = document.getElementById('dossier-saldo-cierre');
                    if (cierreEl) {
                        cierreEl.textContent = formatMillions(c.saldo_proyectado_anual, true);
                        applyBalanceTone(cierreEl, c.saldo_proyectado_anual);
                    }

                    const ratioEl = document.getElementById('dossier-ratio');
                    if (ratioEl) ratioEl.textContent = `${Number(c.ratio_ffp || 0).toFixed(1)}%`;

                    const copaNameLabel = document.getElementById('label-copa-nombre');
                    if (copaNameLabel) copaNameLabel.textContent = c.nombre_copa || 'Copa Nacional';

                    renderTopEarners(c.top_3);
                    renderMovements(c.ultimos_movimientos);

                    if (simPosInput) {
                        simPosInput.value = c.posicion_actual || 10;
                        updatePosLabel(simPosInput.value);
                    }
                    const copaSelect = document.getElementById('input-sim-copa');
                    if (copaSelect && c.ronda_copa) copaSelect.value = c.ronda_copa;

                    const fedeSelect = document.getElementById('input-sim-fede');
                    if (fedeSelect && c.ronda_fede) fedeSelect.value = c.ronda_fede;

                    if (simFichasInput) {
                        simFichasInput.value = 0;
                        updateFichasLabel(0);
                    }

                    const compRealSaldo = document.getElementById('comp-real-saldo');
                    if (compRealSaldo) {
                        compRealSaldo.textContent = formatMillions(c.saldo_proyectado_anual, true);
                        applyBalanceTone(compRealSaldo, c.saldo_proyectado_anual);
                    }
                    const compRealRatio = document.getElementById('comp-real-ratio');
                    if (compRealRatio) {
                        compRealRatio.innerHTML =
                            `Ratio FFP: <b>${Number(c.ratio_ffp || 0).toFixed(1)}%</b>`;
                    }
                    applyRatingBadge(
                        document.getElementById('comp-real-rating'),
                        c.rating,
                        c.etiqueta_rating
                    );

                    const compSimSaldo = document.getElementById('comp-sim-saldo');
                    if (compSimSaldo) {
                        compSimSaldo.textContent = formatMillions(c.saldo_proyectado_anual, true);
                        applyBalanceTone(compSimSaldo, c.saldo_proyectado_anual);
                    }
                    const compSimRatio = document.getElementById('comp-sim-ratio');
                    if (compSimRatio) {
                        compSimRatio.innerHTML =
                            `Ratio FFP: <b>${Number(c.ratio_ffp || 0).toFixed(1)}%</b>`;
                    }
                    applyRatingBadge(
                        document.getElementById('comp-sim-rating'),
                        c.rating,
                        c.etiqueta_rating
                    );

                    const deltaTag = document.getElementById('comp-delta-tag');
                    if (deltaTag) {
                        deltaTag.classList.remove('delta-up', 'delta-down');
                        deltaTag.textContent = 'Ajusta los parámetros y pulsa Simular';
                    }
                })
                .catch(function (err) {
                    console.error('Error cargando auditoría:', err);
                    showToast('No se pudo cargar el expediente financiero del club.', 'error');
                })
                .finally(function () {
                    if (dossierCard) dossierCard.classList.remove('is-loading');
                });
        }

        if (selectAuditClub) {
            selectAuditClub.addEventListener('change', function (event) {
                cargarAuditoriaClub(event.target.value);
            });
        }

        function abrirAuditoriaClub(clubId) {
            if (!clubId) return;
            switchTab('tab-dossier');
            if (selectAuditClub) {
                selectAuditClub.value = clubId;
            }
            cargarAuditoriaClub(clubId);
            const dossierSection = document.getElementById('tab-dossier');
            if (dossierSection && typeof dossierSection.scrollIntoView === 'function') {
                dossierSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
            }
        }

        workspace.addEventListener('click', function (event) {
            const trigger = event.target.closest('[data-audit-club]');
            if (!trigger) return;
            abrirAuditoriaClub(trigger.dataset.auditClub);
        });

        if (formWhatIf) {
            formWhatIf.addEventListener('submit', function (event) {
                event.preventDefault();
                if (!selectAuditClub || !selectAuditClub.value) return;

                const payload = {
                    club_id: selectAuditClub.value,
                    posicion: simPosInput ? Number(simPosInput.value) : 10,
                    ronda_copa: document.getElementById('input-sim-copa')
                        ? document.getElementById('input-sim-copa').value
                        : '',
                    ronda_fede: document.getElementById('input-sim-fede')
                        ? document.getElementById('input-sim-fede').value
                        : '',
                    ajuste_fichas: simFichasInput ? Number(simFichasInput.value) : 0
                };

                const originalHtml = btnSimulate ? btnSimulate.innerHTML : '';
                if (btnSimulate) {
                    btnSimulate.disabled = true;
                    btnSimulate.innerHTML =
                        '<i class="fa-solid fa-spinner fa-spin" aria-hidden="true"></i> Calculando escenario...';
                }

                fetch('/api/fair-play/simular', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(payload)
                })
                    .then(function (response) {
                        if (!response.ok) {
                            throw new Error(`HTTP ${response.status}`);
                        }
                        return response.json();
                    })
                    .then(function (data) {
                        if (data.status !== 'ok' || !data.simulado) {
                            throw new Error(data.message || 'No se pudo completar la simulación');
                        }
                        const sim = data.simulado;
                        const deltaSaldo = Number(data.delta_saldo) || 0;
                        const deltaRatio = Number(data.delta_ratio) || 0;

                        const compSimSaldo = document.getElementById('comp-sim-saldo');
                        if (compSimSaldo) {
                            compSimSaldo.textContent = formatMillions(sim.saldo_proyectado_anual, true);
                            applyBalanceTone(compSimSaldo, sim.saldo_proyectado_anual);
                        }

                        const compSimRatio = document.getElementById('comp-sim-ratio');
                        if (compSimRatio) {
                            compSimRatio.innerHTML =
                                `Ratio FFP: <b>${Number(sim.ratio_ffp || 0).toFixed(1)}%</b>`;
                        }

                        applyRatingBadge(
                            document.getElementById('comp-sim-rating'),
                            sim.rating,
                            sim.etiqueta_rating
                        );

                        const deltaTag = document.getElementById('comp-delta-tag');
                        if (deltaTag) {
                            deltaTag.classList.remove('delta-up', 'delta-down');
                            deltaTag.classList.add(deltaSaldo >= 0 ? 'delta-up' : 'delta-down');
                            const ratioSign = deltaRatio > 0 ? '+' : '';
                            deltaTag.textContent =
                                `Impacto neto: ${formatMillions(deltaSaldo, true)} (${ratioSign}${deltaRatio.toFixed(1)}% ratio)`;
                        }
                    })
                    .catch(function (err) {
                        console.error('Error en simulación What-If:', err);
                        showToast('Error al calcular la simulación What-If.', 'error');
                    })
                    .finally(function () {
                        if (btnSimulate) {
                            btnSimulate.disabled = false;
                            btnSimulate.innerHTML = originalHtml;
                        }
                    });
            });
        }

        // ------------------------------------------------------------------
        // 4. DEEP-LINKING DESDE ?club= O ?tab=
        // ------------------------------------------------------------------
        const params = new URLSearchParams(window.location.search);
        const paramClub = params.get('club');
        const paramTab = params.get('tab');

        if (paramClub) {
            switchTab('tab-dossier');
            if (selectAuditClub) {
                const hasOption = Array.prototype.some.call(selectAuditClub.options, function (opt) {
                    return opt.value === paramClub;
                });
                if (hasOption && selectAuditClub.value !== paramClub) {
                    selectAuditClub.value = paramClub;
                    cargarAuditoriaClub(paramClub);
                }
            }
        } else if (paramTab === 'dossier') {
            switchTab('tab-dossier');
        } else if (paramTab === 'moneyball') {
            switchTab('tab-moneyball');
        }
    });
})();
