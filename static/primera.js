/* ==========================================================================
   Visual ESMS — CONTROLADOR INTERACTIVO DE PRIMERA DIVISIÓN (static/primera.js)
   Sin dependencias externas. Gestiona fallback SVG local de imágenes,
   pestañas principales con sincronización URL, tabla General/Casa/Visitante,
   buscador de clubes, navegación de jornadas y mini-panel de líderes.
   ========================================================================== */
(function () {
    'use strict';

    const SHIELD_FALLBACK_URI =
        "data:image/svg+xml;utf8," +
        encodeURIComponent(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">' +
            '<path d="M16 2.5L5 7v8.2c0 6.8 4.7 12.6 11 14.3 6.3-1.7 11-7.5 11-14.3V7L16 2.5z" fill="#0f172a" stroke="#d97706" stroke-width="2"/>' +
            '<path d="M16 6.5v19c4.2-1.4 7-5.6 7-10.3V9.5l-7-3z" fill="#1e293b"/>' +
            '</svg>'
        );

    const TROPHY_FALLBACK_URI =
        "data:image/svg+xml;utf8," +
        encodeURIComponent(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 72">' +
            '<path d="M18 10h28v16c0 9-6.2 16-14 16s-14-7-14-16V10z" fill="#d97706" stroke="#fde68a" stroke-width="2.5"/>' +
            '<path d="M18 15h-7c0 9 3.5 14 8.5 14M46 15h7c0 9-3.5 14-8.5 14" fill="none" stroke="#fbbf24" stroke-width="2.5" stroke-linecap="round"/>' +
            '<rect x="28" y="42" width="8" height="12" fill="#fbbf24"/>' +
            '<rect x="20" y="54" width="24" height="7" rx="2.5" fill="#92400e" stroke="#fde68a" stroke-width="1.5"/>' +
            '</svg>'
        );

    function normalizeText(value) {
        return String(value || '')
            .normalize('NFD')
            .replace(/[\u0300-\u036f]/g, '')
            .toLowerCase()
            .trim();
    }

    function applyImageFallback(img) {
        if (!img || img.dataset.primFallbackApplied === '1') return;
        img.dataset.primFallbackApplied = '1';
        img.src = img.dataset.fallback === 'trophy' ? TROPHY_FALLBACK_URI : SHIELD_FALLBACK_URI;
    }

    function initImageFallbacks(workspace) {
        workspace.addEventListener(
            'error',
            (ev) => {
                const target = ev.target;
                if (target && target.tagName === 'IMG') {
                    applyImageFallback(target);
                }
            },
            true
        );

        workspace.querySelectorAll('img').forEach((img) => {
            if (img.complete && img.naturalWidth === 0) {
                applyImageFallback(img);
            }
        });
    }

    function initAdminZipButtons(workspace) {
        workspace.querySelectorAll('[data-open-zip]').forEach((btn) => {
            btn.addEventListener('click', () => {
                if (typeof window.abrirModalImportarZip === 'function') {
                    window.abrirModalImportarZip(
                        btn.dataset.zipComp || 'Primera',
                        btn.dataset.zipRound || ''
                    );
                }
            });
        });
    }

    document.addEventListener('DOMContentLoaded', () => {
        const workspace = document.querySelector('.prim-workspace');
        if (!workspace) return;

        initImageFallbacks(workspace);
        initAdminZipButtons(workspace);

        const defaultRound = parseInt(workspace.dataset.ultimaJornada || '1', 10) || 1;
        const tabMap = {
            clasificacion: 'seccion-clasificacion',
            playout: 'seccion-playout',
            jornadas: 'seccion-jornadas',
        };
        const idToTab = {
            'seccion-clasificacion': 'clasificacion',
            'seccion-playout': 'playout',
            'seccion-jornadas': 'jornadas',
        };

        const phaseTabs = Array.from(workspace.querySelectorAll('.prim-tab-btn'));
        const phasePanels = Array.from(workspace.querySelectorAll('.phase-content-panel'));
        let activeTabKey = 'clasificacion';
        let activeRound = defaultRound;

        function syncUrl(replace) {
            if (!window.history || !window.history.replaceState) return;
            const url = new URL(window.location.href);
            if (activeTabKey === 'clasificacion') {
                url.searchParams.delete('tab');
                url.searchParams.delete('j');
            } else if (activeTabKey === 'playout') {
                url.searchParams.set('tab', 'playout');
                url.searchParams.delete('j');
            } else {
                url.searchParams.set('tab', 'jornadas');
                url.searchParams.set('j', String(activeRound));
            }
            if (replace) {
                window.history.replaceState(null, '', url.toString());
            }
        }

        function activateTab(tabKey, options) {
            const opts = options || {};
            const targetId = tabMap[tabKey] || tabMap.clasificacion;
            activeTabKey = idToTab[targetId] || 'clasificacion';

            phaseTabs.forEach((btn) => {
                const isSelected = btn.dataset.tab === activeTabKey;
                btn.classList.toggle('active', isSelected);
                btn.setAttribute('aria-selected', isSelected ? 'true' : 'false');
            });

            phasePanels.forEach((panel) => {
                const isTarget = panel.id === targetId;
                panel.classList.toggle('is-hidden', !isTarget);
                panel.hidden = !isTarget;
            });

            if (opts.updateUrl !== false) {
                syncUrl(true);
            }
            if (opts.scroll) {
                const targetEl = document.getElementById(targetId);
                if (targetEl) {
                    targetEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
                }
            }
        }

        phaseTabs.forEach((tab) => {
            tab.addEventListener('click', () => {
                activateTab(tab.dataset.tab || 'clasificacion');
            });
        });

        workspace.querySelectorAll('[data-goto-tab]').forEach((btn) => {
            btn.addEventListener('click', () => {
                activateTab(btn.dataset.gotoTab || 'clasificacion', { scroll: true });
            });
        });

        /* =====================================================
           CLASIFICACIÓN: MODO GENERAL / EN CASA / VISITANTE + BÚSQUEDA
           ===================================================== */
        const filterBtns = Array.from(workspace.querySelectorAll('#standings-filter-bar .prim-mode-btn'));
        const standingsTable = document.getElementById('tabla-clasificacion-pro');
        const tableBody = standingsTable ? standingsTable.querySelector('tbody') : null;
        const modeNoteEl = document.getElementById('prim-standings-mode-note');
        const searchInput = document.getElementById('prim-table-search');
        const searchClear = document.getElementById('prim-table-search-clear');
        const emptyBox = document.getElementById('prim-table-empty');
        const emptyResetBtn = document.getElementById('prim-table-empty-reset');
        const tableScrollWrap = standingsTable ? standingsTable.closest('.prim-table-scroll') : null;

        let currentMode = 'total';

        function applyStandingsMode(mode) {
            if (!standingsTable || !tableBody) return;
            currentMode = mode;

            filterBtns.forEach((btn) => {
                const active = btn.dataset.mode === mode;
                btn.classList.toggle('active', active);
                btn.setAttribute('aria-selected', active ? 'true' : 'false');
            });

            const rows = Array.from(tableBody.querySelectorAll('tr.standings-row'));
            const cutoffRows = Array.from(tableBody.querySelectorAll('tr.js-cutoff-row'));
            const searchQuery = normalizeText(searchInput ? searchInput.value : '');
            const showZones = mode === 'total' && !searchQuery;

            standingsTable.classList.toggle('is-partial-mode', mode !== 'total');

            if (modeNoteEl) {
                if (mode === 'casa') {
                    modeNoteEl.textContent = 'Rendimiento exclusivo como Local (zonas oficiales ocultas)';
                    modeNoteEl.classList.remove('is-hidden');
                } else if (mode === 'fuera') {
                    modeNoteEl.textContent = 'Rendimiento exclusivo como Visitante (zonas oficiales ocultas)';
                    modeNoteEl.classList.remove('is-hidden');
                } else {
                    modeNoteEl.textContent = '';
                    modeNoteEl.classList.add('is-hidden');
                }
            }

            let maxPts = 1;
            const parsedRows = rows.map((row) => {
                const pj = parseInt(row.getAttribute(`data-${mode}-pj`) || '0', 10);
                const pg = parseInt(row.getAttribute(`data-${mode}-pg`) || '0', 10);
                const pe = parseInt(row.getAttribute(`data-${mode}-pe`) || '0', 10);
                const pp = parseInt(row.getAttribute(`data-${mode}-pp`) || '0', 10);
                const gf = parseInt(row.getAttribute(`data-${mode}-gf`) || '0', 10);
                const gc = parseInt(row.getAttribute(`data-${mode}-gc`) || '0', 10);
                const dif = parseInt(row.getAttribute(`data-${mode}-dif`) || '0', 10);
                const pts = parseInt(row.getAttribute(`data-${mode}-pts`) || '0', 10);
                const origPos = parseInt(row.getAttribute('data-orig-pos') || '99', 10);
                if (pts > maxPts) maxPts = pts;
                return { row, pj, pg, pe, pp, gf, gc, dif, pts, origPos };
            });

            if (mode === 'total') {
                parsedRows.sort((a, b) => a.origPos - b.origPos);
            } else {
                parsedRows.sort((a, b) => {
                    if (b.pts !== a.pts) return b.pts - a.pts;
                    if (b.dif !== a.dif) return b.dif - a.dif;
                    if (b.gf !== a.gf) return b.gf - a.gf;
                    return a.origPos - b.origPos;
                });
            }

            cutoffRows.forEach((cr) => {
                cr.classList.toggle('is-hidden', !showZones);
            });

            let visibleCount = 0;
            parsedRows.forEach((item, idx) => {
                const pos = idx + 1;
                const r = item.row;
                r.querySelector('.js-pos').textContent = pos;
                r.querySelector('.js-pj').textContent = item.pj;
                r.querySelector('.js-pg').textContent = item.pg;
                r.querySelector('.js-pe').textContent = item.pe;
                r.querySelector('.js-pp').textContent = item.pp;
                r.querySelector('.js-gf').textContent = item.gf;
                r.querySelector('.js-gc').textContent = item.gc;

                const difEl = r.querySelector('.js-dif');
                difEl.textContent = item.dif > 0 ? `+${item.dif}` : `${item.dif}`;
                difEl.className = 'dif-pill js-dif ' + (item.dif > 0 ? 'dif-pos' : item.dif < 0 ? 'dif-neg' : 'dif-zero');

                const rend = item.pj > 0 ? ((item.pts / (item.pj * 3)) * 100).toFixed(1) : '0.0';
                r.querySelector('.js-rend').textContent = `${rend}%`;
                r.querySelector('.js-pts').textContent = item.pts;

                const pct = Math.max(0, Math.min(100, Math.round((item.pts / maxPts) * 100)));
                const barEl = r.querySelector('.js-pts-bar');
                if (barEl) {
                    barEl.value = pct;
                    barEl.setAttribute('aria-label', `${pct}% respecto al líder`);
                }

                const clubSearchText = normalizeText(r.dataset.teamName || '');
                const matchesSearch = !searchQuery || clubSearchText.includes(searchQuery);
                r.classList.toggle('is-hidden', !matchesSearch);
                if (matchesSearch) visibleCount += 1;

                tableBody.appendChild(r);
                if (showZones) {
                    if (pos === 1 && cutoffRows[0]) tableBody.appendChild(cutoffRows[0]);
                    if (pos === 12 && cutoffRows[1]) tableBody.appendChild(cutoffRows[1]);
                    if (pos === 14 && cutoffRows[2]) tableBody.appendChild(cutoffRows[2]);
                }
            });

            if (emptyBox && tableScrollWrap) {
                const noResults = visibleCount === 0;
                emptyBox.classList.toggle('is-hidden', !noResults);
                tableScrollWrap.classList.toggle('is-hidden', noResults);
            }
            if (searchClear) {
                searchClear.classList.toggle('is-hidden', !searchQuery);
            }
        }

        filterBtns.forEach((btn) => {
            btn.addEventListener('click', () => {
                applyStandingsMode(btn.dataset.mode || 'total');
            });
        });

        if (searchInput) {
            searchInput.addEventListener('input', () => applyStandingsMode(currentMode));
        }
        if (searchClear) {
            searchClear.addEventListener('click', () => {
                if (searchInput) {
                    searchInput.value = '';
                    searchInput.focus();
                }
                applyStandingsMode(currentMode);
            });
        }
        if (emptyResetBtn) {
            emptyResetBtn.addEventListener('click', () => {
                if (searchInput) searchInput.value = '';
                applyStandingsMode('total');
            });
        }

        /* =====================================================
           JORNADAS (1ª/2ª VUELTA, STEPPER, FILTRO CLUB)
           ===================================================== */
        const btnV1 = document.getElementById('btn-vuelta-1');
        const btnV2 = document.getElementById('btn-vuelta-2');
        const barV1 = document.getElementById('bar-vuelta-1');
        const barV2 = document.getElementById('bar-vuelta-2');
        const jBtns = Array.from(workspace.querySelectorAll('.j-btn'));
        const jPanels = Array.from(workspace.querySelectorAll('.j-content-panel'));
        const prevBtn = document.getElementById('prim-prev-round');
        const nextBtn = document.getElementById('prim-next-round');
        const latestBtn = document.getElementById('prim-latest-round');
        const stepperLabel = document.getElementById('prim-stepper-label');
        const clubSelect = document.getElementById('prim-jornada-club-filter');

        const roundNumbers = jBtns
            .map((btn) => parseInt(btn.dataset.jornada || '0', 10))
            .filter((n) => n > 0)
            .sort((a, b) => a - b);
        const minRound = roundNumbers.length ? roundNumbers[0] : 1;
        const maxRound = roundNumbers.length ? roundNumbers[roundNumbers.length - 1] : 30;

        function setVueltaUI(vueltaNum) {
            if (!btnV1 || !btnV2 || !barV1 || !barV2) return;
            const isSecond = vueltaNum === 2;
            btnV1.classList.toggle('active', !isSecond);
            btnV2.classList.toggle('active', isSecond);
            btnV1.setAttribute('aria-pressed', isSecond ? 'false' : 'true');
            btnV2.setAttribute('aria-pressed', isSecond ? 'true' : 'false');
            barV1.classList.toggle('is-hidden', isSecond);
            barV2.classList.toggle('is-hidden', !isSecond);
        }

        function applyRoundClubFilter() {
            if (!clubSelect) return;
            const selectedClub = clubSelect.value || 'all';
            jPanels.forEach((panel) => {
                const rows = Array.from(panel.querySelectorAll('.match-row'));
                const countBadge = panel.querySelector('.js-round-count');
                const total = rows.length;
                if (!total) return;

                let visible = 0;
                rows.forEach((row) => {
                    const homeId = row.dataset.homeId || '';
                    const awayId = row.dataset.awayId || '';
                    const match = selectedClub === 'all' || homeId === selectedClub || awayId === selectedClub;
                    row.classList.toggle('is-hidden', !match);
                    if (match) visible += 1;
                });

                if (countBadge) {
                    countBadge.textContent =
                        selectedClub === 'all' ? `${total} Partidos` : `${visible} / ${total} Partidos`;
                }
            });
        }

        function selectJornada(roundNum, options) {
            const opts = options || {};
            const safeRound = Math.max(minRound, Math.min(maxRound, parseInt(roundNum, 10) || defaultRound));
            activeRound = safeRound;

            setVueltaUI(safeRound > 15 ? 2 : 1);

            jBtns.forEach((btn) => {
                const isTarget = parseInt(btn.dataset.jornada || '0', 10) === safeRound;
                btn.classList.toggle('active', isTarget);
                btn.setAttribute('aria-current', isTarget ? 'true' : 'false');
            });

            jPanels.forEach((panel) => {
                const isTarget = panel.id === `jornada-content-${safeRound}`;
                panel.classList.toggle('is-hidden', !isTarget);
                panel.hidden = !isTarget;
            });

            if (stepperLabel) {
                const activeBtn = jBtns.find((b) => parseInt(b.dataset.jornada || '0', 10) === safeRound);
                const played = activeBtn ? activeBtn.classList.contains('is-played') : false;
                stepperLabel.textContent = `Jornada ${safeRound} / ${maxRound} · ${played ? 'Disputada' : 'Programada'}`;
            }
            if (prevBtn) prevBtn.disabled = safeRound <= minRound;
            if (nextBtn) nextBtn.disabled = safeRound >= maxRound;

            if (opts.updateUrl !== false && activeTabKey === 'jornadas') {
                syncUrl(true);
            }
        }

        if (btnV1 && btnV2) {
            btnV1.addEventListener('click', () => {
                setVueltaUI(1);
                if (activeRound > 15) {
                    selectJornada(1);
                }
            });
            btnV2.addEventListener('click', () => {
                setVueltaUI(2);
                if (activeRound <= 15) {
                    selectJornada(16);
                }
            });
        }

        jBtns.forEach((btn) => {
            btn.addEventListener('click', () => {
                selectJornada(parseInt(btn.dataset.jornada || '1', 10));
            });
        });

        if (prevBtn) {
            prevBtn.addEventListener('click', () => selectJornada(activeRound - 1));
        }
        if (nextBtn) {
            nextBtn.addEventListener('click', () => selectJornada(activeRound + 1));
        }
        if (latestBtn) {
            latestBtn.addEventListener('click', () => selectJornada(defaultRound));
        }
        if (clubSelect) {
            clubSelect.addEventListener('change', applyRoundClubFilter);
        }

        /* =====================================================
           SIDEBAR: MINI-TABS DE LÍDERES ESTADÍSTICOS
           ===================================================== */
        const statTabs = Array.from(workspace.querySelectorAll('.mini-stat-tab'));
        const statPanels = Array.from(workspace.querySelectorAll('.stat-mini-panel'));

        statTabs.forEach((btn) => {
            btn.addEventListener('click', () => {
                const targetId = btn.dataset.statPanel;
                statTabs.forEach((b) => {
                    const isActive = b === btn;
                    b.classList.toggle('active', isActive);
                    b.setAttribute('aria-selected', isActive ? 'true' : 'false');
                });
                statPanels.forEach((panel) => {
                    const isTarget = panel.id === targetId;
                    panel.classList.toggle('is-hidden', !isTarget);
                    panel.hidden = !isTarget;
                });
            });
        });

        /* =====================================================
           INICIALIZACIÓN DESDE QUERY / HASH DE URL
           ===================================================== */
        const params = new URLSearchParams(window.location.search);
        const paramTab = (params.get('tab') || '').toLowerCase();
        const paramJ = parseInt(params.get('j') || '0', 10);
        const hash = (window.location.hash || '').replace('#', '');

        let initialTab = 'clasificacion';
        if (paramTab && tabMap[paramTab]) {
            initialTab = paramTab;
        } else if (idToTab[hash]) {
            initialTab = idToTab[hash];
        } else if (paramJ > 0) {
            initialTab = 'jornadas';
        }

        const initialRound = paramJ >= minRound && paramJ <= maxRound ? paramJ : defaultRound;
        selectJornada(initialRound, { updateUrl: false });
        activateTab(initialTab, { updateUrl: false });
        applyStandingsMode('total');
        applyRoundClubFilter();
    });
})();
