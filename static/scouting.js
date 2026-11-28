/* ==========================================================================
   Visual ESMS — TRANSFERLAB SCOUTING INTELLIGENCE (static/scouting.js)
   Modularizado, sin fugas de 404 en avatares, mapeo completo de iconos
   FontAwesome, hidratación ligera H2H desde bootstrap JSON, ordenación
   Wonderkids, exportación CSV y accesibilidad completa.
   ========================================================================== */
(function () {
    'use strict';

    // SVG inline para evitar peticiones 404 a /static/img/default_avatar.png
    const FALLBACK_AVATAR_URI = 'data:image/svg+xml;utf8,' + encodeURIComponent(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">' +
        '<rect width="64" height="64" rx="32" fill="#e2e8f0"/>' +
        '<circle cx="32" cy="24" r="11" fill="#94a3b8"/>' +
        '<path d="M12 56c3.5-11 11.5-16 20-16s16.5 5 20 16" fill="#94a3b8"/>' +
        '</svg>'
    );
    const FALLBACK_CREST_URI = '/static/escudos/default.png';
    const VALID_TABS = [
        'tab-lookalike',
        'tab-scatter',
        'tab-wonderkids',
        'tab-pro-search',
        'tab-h2h-comparator',
    ];

    const ICON_MAP = {
        'bi-copy': 'fa-copy',
        'bi-piggy-bank': 'fa-piggy-bank',
        'bi-stars': 'fa-wand-magic-sparkles',
        'bi-shuffle': 'fa-shuffle',
        'fa-sparkles': 'fa-wand-magic-sparkles',
        'fa-chart-radar': 'fa-crosshairs',
        'fa-chart-scatter': 'fa-diagram-project',
    };

    let targetPlayer = null;
    let TODOS_LOS_JUGADORES = [];
    const CLUBES_CATALOGO = {};
    const clonesByUid = new Map();

    let radarChartInstance = null;
    let scatterChartInstance = null;
    let h2hRadarChartInstance = null;
    let scatterLoaded = false;
    let proSearchHasRun = false;
    let proSearchTimer = null;
    let lastProSearchResults = [];
    let h2hHasRun = false;
    let activeAutocompleteIndex = -1;
    let modalActivePlayerUid = null;
    let lastFocusedBeforeModal = null;
    let wkSortState = { key: null, dir: 'desc' };

    // ------------------------------------------------------------------
    // HELPERS SEGUROS DE DOM, ICONOS, IMÁGENES Y NOTIFICACIONES
    // ------------------------------------------------------------------
    function escapeHtml(val) {
        if (val === null || val === undefined) return '';
        return String(val)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    function safeAvatarSrc(src) {
        if (!src || String(src).includes('default_avatar.png')) {
            return FALLBACK_AVATAR_URI;
        }
        return src;
    }

    function safeCrestSrc(src) {
        return src || FALLBACK_CREST_URI;
    }

    function mapScoutIcon(iconClass) {
        const raw = String(iconClass || '').trim();
        if (!raw) return 'fa-tag';
        if (ICON_MAP[raw]) return ICON_MAP[raw];
        if (raw.startsWith('bi-')) return 'fa-tag';
        if (raw.startsWith('fa-')) return raw;
        return 'fa-tag';
    }

    function showToast(message, type = 'info') {
        const container = document.getElementById('scout-toast-container');
        if (!container) return;

        const icon = type === 'success'
            ? 'fa-circle-check'
            : type === 'error'
                ? 'fa-circle-exclamation'
                : 'fa-circle-info';

        const toast = document.createElement('div');
        toast.className = `scout-toast scout-toast--${type}`;
        toast.setAttribute('role', 'status');
        toast.innerHTML = `<i class="fa-solid ${icon}"></i><span>${escapeHtml(message)}</span>`;
        container.appendChild(toast);

        window.setTimeout(() => {
            if (toast.parentNode) toast.parentNode.removeChild(toast);
        }, 3200);
    }

    function installImageErrorFallback() {
        document.addEventListener('error', (event) => {
            const img = event.target;
            if (!img || img.tagName !== 'IMG') return;
            if (img.dataset.fallbackApplied === '1') return;

            const kind = img.getAttribute('data-fallback');
            const isCrest = kind === 'crest' || img.classList.contains('club-crest') || img.classList.contains('autocomplete-crest');
            img.dataset.fallbackApplied = '1';
            img.src = isCrest ? FALLBACK_CREST_URI : FALLBACK_AVATAR_URI;
        }, true);
    }

    function readBootstrapData() {
        const el = document.getElementById('scout-bootstrap-data');
        if (!el) return;
        try {
            const payload = JSON.parse(el.textContent || '{}');
            targetPlayer = payload.targetPlayer || null;
            TODOS_LOS_JUGADORES = Array.isArray(payload.todosLosJugadores) ? payload.todosLosJugadores : [];
            if (Array.isArray(payload.initialClones)) {
                payload.initialClones.forEach(c => {
                    if (c && c.uid) clonesByUid.set(c.uid, c);
                });
            }
        } catch (err) {
            console.error('Error parsing scout bootstrap JSON:', err);
        }

        TODOS_LOS_JUGADORES.forEach(p => {
            if (p.equipo_id && !CLUBES_CATALOGO[p.equipo_id]) {
                CLUBES_CATALOGO[p.equipo_id] = {
                    id: p.equipo_id,
                    nombre: p.equipo,
                    division: p.division,
                };
            }
        });
    }

    // ------------------------------------------------------------------
    // NAVEGACIÓN DE PESTAÑAS + SINCRONIZACIÓN URL (?tab= & ?target=)
    // ------------------------------------------------------------------
    function syncUrlState(tabId, targetUid) {
        if (!window.history || !window.history.replaceState) return;
        try {
            const url = new URL(window.location.href);
            if (tabId) {
                url.searchParams.set('tab', tabId);
            }
            if (targetUid) {
                url.searchParams.set('target', targetUid);
            }
            window.history.replaceState({}, '', url.toString());
        } catch (_) {
            // Ignorar entornos sin soporte completo de URL (e.g. file://)
        }
    }

    function cambiarPestana(tabId, btnEl) {
        const targetTab = VALID_TABS.includes(tabId) ? tabId : 'tab-lookalike';

        document.querySelectorAll('.tab-btn').forEach(btn => {
            const isActive = (btn === btnEl) || (btn.getAttribute('data-tab') === targetTab);
            btn.classList.toggle('active', isActive);
            btn.setAttribute('aria-selected', isActive ? 'true' : 'false');
            btn.setAttribute('tabindex', isActive ? '0' : '-1');
        });

        document.querySelectorAll('.tab-pane').forEach(pane => {
            const isMatch = pane.id === targetTab;
            pane.classList.toggle('active', isMatch);
            pane.hidden = !isMatch;
        });

        syncUrlState(targetTab, null);

        if (targetTab === 'tab-scatter') {
            if (!scatterLoaded) {
                cargarScatterPlot();
            } else if (scatterChartInstance) {
                scatterChartInstance.resize();
            }
        } else if (targetTab === 'tab-pro-search' && !proSearchHasRun) {
            ejecutarBusquedaParametrica();
        } else if (targetTab === 'tab-h2h-comparator' && !h2hHasRun) {
            ejecutarComparacionH2H();
        }
    }

    // ------------------------------------------------------------------
    // SELECTOR DUAL DE OBJETIVO (AUTOCOMPLETE vs CASCADA)
    // ------------------------------------------------------------------
    function cambiarModoSeleccion(modo) {
        const btnSearch = document.getElementById('btn-mode-search');
        const btnCascade = document.getElementById('btn-mode-cascade');
        const panelSearch = document.getElementById('panel-mode-search');
        const panelCascade = document.getElementById('panel-mode-cascade');

        if (!btnSearch || !btnCascade || !panelSearch || !panelCascade) return;

        const isSearch = modo === 'search';
        btnSearch.classList.toggle('is-active', isSearch);
        btnSearch.setAttribute('aria-pressed', isSearch ? 'true' : 'false');
        btnCascade.classList.toggle('is-active', !isSearch);
        btnCascade.setAttribute('aria-pressed', !isSearch ? 'true' : 'false');

        panelSearch.classList.toggle('is-hidden', !isSearch);
        panelCascade.classList.toggle('is-hidden', isSearch);

        if (isSearch) {
            const input = document.getElementById('input-search-player');
            if (input) input.focus();
        }
    }

    function actualizarItemActivoAutocomplete(items) {
        items.forEach((item, idx) => {
            const active = idx === activeAutocompleteIndex;
            item.classList.toggle('active-item', active);
            if (active && typeof item.scrollIntoView === 'function') {
                item.scrollIntoView({ block: 'nearest' });
            }
        });
    }

    function closeAutocomplete() {
        const resultsBox = document.getElementById('search-autocomplete-results');
        if (resultsBox) {
            resultsBox.classList.remove('is-open');
            resultsBox.style.display = 'none';
        }
    }

    function openAutocomplete() {
        const resultsBox = document.getElementById('search-autocomplete-results');
        if (resultsBox) {
            resultsBox.classList.add('is-open');
            resultsBox.style.display = 'block';
        }
    }

    function inicializarBuscadorTexto() {
        const input = document.getElementById('input-search-player');
        const resultsBox = document.getElementById('search-autocomplete-results');
        const btnClear = document.getElementById('btn-clear-search');
        if (!input || !resultsBox) return;

        if (targetPlayer && targetPlayer.name_clean) {
            input.value = targetPlayer.name_clean;
            if (btnClear) btnClear.classList.add('is-visible');
        }

        input.addEventListener('input', () => {
            const q = input.value.trim().toLowerCase();
            if (btnClear) {
                btnClear.classList.toggle('is-visible', q.length > 0);
            }
            activeAutocompleteIndex = -1;

            if (q.length < 2) {
                closeAutocomplete();
                return;
            }

            const matches = TODOS_LOS_JUGADORES.filter(p => {
                const nom = (p.name || '').toLowerCase();
                const eq = (p.equipo || '').toLowerCase();
                const pos = (p.pos || '').toLowerCase();
                return nom.includes(q) || eq.includes(q) || pos === q;
            });

            matches.sort((a, b) => {
                const aStarts = (a.name || '').toLowerCase().startsWith(q);
                const bStarts = (b.name || '').toLowerCase().startsWith(q);
                if (aStarts && !bStarts) return -1;
                if (!aStarts && bStarts) return 1;
                return (b.ovr || 0) - (a.ovr || 0);
            });

            const topMatches = matches.slice(0, 10);
            if (topMatches.length === 0) {
                resultsBox.innerHTML = `
                    <div class="autocomplete-empty">
                        <i class="fa-solid fa-triangle-exclamation"></i>
                        No se encontró ningún jugador con <strong>"${escapeHtml(input.value)}"</strong>
                    </div>
                `;
                openAutocomplete();
                return;
            }

            resultsBox.innerHTML = topMatches.map((p, idx) => `
                <div class="autocomplete-item" role="option" data-index="${idx}" data-uid="${escapeHtml(p.uid)}">
                    <div class="autocomplete-item-left">
                        <img src="${safeAvatarSrc(p.foto)}" data-fallback="avatar" class="autocomplete-avatar" alt="${escapeHtml(p.name)}">
                        <div>
                            <div class="autocomplete-name">${escapeHtml(p.name)}</div>
                            <div class="autocomplete-meta">
                                <img src="${safeCrestSrc(p.escudo)}" data-fallback="crest" class="autocomplete-crest" alt="${escapeHtml(p.equipo)}">
                                <span>${escapeHtml(p.equipo)}</span> • <span class="autocomplete-pos">${escapeHtml(p.pos)}</span> • <span>${p.division}ª Div</span>
                            </div>
                        </div>
                    </div>
                    <div class="autocomplete-badges">
                        <span class="autocomplete-val"><i class="fa-solid fa-coins"></i> ${p.valor_mercado || '--'} M€</span>
                        <span class="autocomplete-salary">${p.salario_anual} M€</span>
                        <span class="autocomplete-ovr">OVR ${p.ovr}</span>
                    </div>
                </div>
            `).join('');

            openAutocomplete();
        });

        resultsBox.addEventListener('click', (e) => {
            const item = e.target.closest('.autocomplete-item[data-uid]');
            if (item) {
                seleccionarJugadorDesdeBuscador(item.getAttribute('data-uid'));
            }
        });

        input.addEventListener('keydown', (e) => {
            const items = resultsBox.querySelectorAll('.autocomplete-item');
            if (!resultsBox.classList.contains('is-open') || items.length === 0) return;

            if (e.key === 'ArrowDown') {
                e.preventDefault();
                activeAutocompleteIndex = Math.min(activeAutocompleteIndex + 1, items.length - 1);
                actualizarItemActivoAutocomplete(items);
            } else if (e.key === 'ArrowUp') {
                e.preventDefault();
                activeAutocompleteIndex = Math.max(activeAutocompleteIndex - 1, 0);
                actualizarItemActivoAutocomplete(items);
            } else if (e.key === 'Enter') {
                e.preventDefault();
                const targetItem = items[activeAutocompleteIndex >= 0 ? activeAutocompleteIndex : 0];
                if (targetItem) {
                    seleccionarJugadorDesdeBuscador(targetItem.getAttribute('data-uid'));
                }
            } else if (e.key === 'Escape') {
                closeAutocomplete();
            }
        });

        document.addEventListener('click', (e) => {
            if (!input.contains(e.target) && !resultsBox.contains(e.target)) {
                closeAutocomplete();
            }
        });
    }

    function seleccionarJugadorDesdeBuscador(uid) {
        const p = TODOS_LOS_JUGADORES.find(j => j.uid === uid);
        const input = document.getElementById('input-search-player');
        const btnClear = document.getElementById('btn-clear-search');

        if (input && p) input.value = p.name;
        closeAutocomplete();
        if (btnClear) btnClear.classList.add('is-visible');

        cambiarJugadorObjetivo(uid);
    }

    function limpiarBusquedaJugador() {
        const input = document.getElementById('input-search-player');
        const btnClear = document.getElementById('btn-clear-search');
        if (input) {
            input.value = '';
            input.focus();
        }
        closeAutocomplete();
        if (btnClear) btnClear.classList.remove('is-visible');
    }

    function poblarClubesScouting(divisionVal, clubIdDeseado) {
        const selClub = document.getElementById('select-scout-club');
        if (!selClub) return;

        const divNum = parseInt(divisionVal, 10);
        const clubes = Object.values(CLUBES_CATALOGO)
            .filter(c => divisionVal === 'todas' || c.division === divNum)
            .sort((a, b) => a.nombre.localeCompare(b.nombre));

        selClub.innerHTML = '';
        clubes.forEach(c => {
            const opt = document.createElement('option');
            opt.value = c.id;
            opt.textContent = `${c.nombre} (${c.division}ª Div)`;
            selClub.appendChild(opt);
        });

        if (clubIdDeseado && clubes.some(c => c.id === clubIdDeseado)) {
            selClub.value = clubIdDeseado;
        } else if (clubes.length > 0) {
            selClub.value = clubes[0].id;
        }
    }

    function poblarJugadoresScouting(clubId, playerUidDeseado) {
        const selPlayer = document.getElementById('select-scout-player');
        if (!selPlayer) return;

        const jugadores = TODOS_LOS_JUGADORES
            .filter(p => p.equipo_id === clubId)
            .sort((a, b) => (b.ovr - a.ovr) || a.name.localeCompare(b.name));

        selPlayer.innerHTML = '';
        if (jugadores.length === 0) {
            const opt = document.createElement('option');
            opt.value = '';
            opt.textContent = 'Sin jugadores registrados en este club';
            selPlayer.appendChild(opt);
            return;
        }

        jugadores.forEach(p => {
            const opt = document.createElement('option');
            opt.value = p.uid;
            opt.textContent = `${p.name} (${p.pos}) - OVR: ${p.ovr} | ${p.salario_anual} M€/año`;
            selPlayer.appendChild(opt);
        });

        if (playerUidDeseado && jugadores.some(p => p.uid === playerUidDeseado)) {
            selPlayer.value = playerUidDeseado;
        } else if (jugadores.length > 0) {
            selPlayer.value = jugadores[0].uid;
        }
    }

    function inicializarEventosSelectsCascada() {
        const selDiv = document.getElementById('select-scout-div');
        const selClub = document.getElementById('select-scout-club');
        const selPlayer = document.getElementById('select-scout-player');

        if (selDiv) {
            selDiv.addEventListener('change', () => {
                poblarClubesScouting(selDiv.value);
                if (selClub) {
                    poblarJugadoresScouting(selClub.value);
                    if (selPlayer && selPlayer.value) {
                        cambiarJugadorObjetivo(selPlayer.value);
                    }
                }
            });
        }

        if (selClub) {
            selClub.addEventListener('change', () => {
                poblarJugadoresScouting(selClub.value);
                if (selPlayer && selPlayer.value) {
                    cambiarJugadorObjetivo(selPlayer.value);
                }
            });
        }

        if (selPlayer) {
            selPlayer.addEventListener('change', () => {
                if (selPlayer.value) {
                    cambiarJugadorObjetivo(selPlayer.value);
                }
            });
        }
    }

    function sincronizarControlesConJugador(uid) {
        const p = TODOS_LOS_JUGADORES.find(j => j.uid === uid);
        if (!p) return;

        const inputSearch = document.getElementById('input-search-player');
        const btnClear = document.getElementById('btn-clear-search');
        if (inputSearch) {
            inputSearch.value = p.name;
            if (btnClear) btnClear.classList.add('is-visible');
        }

        const selDiv = document.getElementById('select-scout-div');
        if (selDiv && p.division && selDiv.value !== 'todas') {
            selDiv.value = String(p.division);
        }
        poblarClubesScouting(selDiv ? selDiv.value : 'todas', p.equipo_id);
        poblarJugadoresScouting(p.equipo_id, p.uid);
    }

    // ------------------------------------------------------------------
    // LOOKALIKE FINDER: RADAR + TARGET CARD + CLONES LIST
    // ------------------------------------------------------------------
    function inicializarRadar() {
        if (!targetPlayer || typeof Chart === 'undefined') return;
        const canvas = document.getElementById('radarChart');
        if (!canvas) return;

        const dataValues = [
            targetPlayer.radar.remate,
            targetPlayer.radar.pase,
            targetPlayer.radar.defensa,
            targetPlayer.radar.porteria,
            targetPlayer.radar.potencial,
            targetPlayer.radar.fisico,
        ];

        if (radarChartInstance) {
            radarChartInstance.destroy();
        }

        radarChartInstance = new Chart(canvas, {
            type: 'radar',
            data: {
                labels: ['Remate', 'Pase', 'Defensa', 'Portería', 'Potencial', 'Físico'],
                datasets: [{
                    label: targetPlayer.name_clean,
                    data: dataValues,
                    fill: true,
                    backgroundColor: 'rgba(79, 70, 229, 0.22)',
                    borderColor: '#4f46e5',
                    pointBackgroundColor: '#4f46e5',
                    pointBorderColor: '#fff',
                    pointHoverBackgroundColor: '#fff',
                    pointHoverBorderColor: '#4f46e5',
                    borderWidth: 2,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    r: {
                        min: 0,
                        max: 100,
                        ticks: { display: false, stepSize: 20 },
                        angleLines: { color: 'rgba(15, 23, 42, 0.08)' },
                        grid: { color: 'rgba(15, 23, 42, 0.07)' },
                        pointLabels: {
                            font: { size: 10, weight: '700', family: 'Inter' },
                            color: '#475569',
                        },
                    },
                },
                plugins: {
                    legend: {
                        position: 'bottom',
                        labels: {
                            boxWidth: 12,
                            font: { size: 11, weight: '700' },
                        },
                    },
                },
            },
        });
    }

    function compararEnRadar(cloneOrUid) {
        const cloneData = typeof cloneOrUid === 'string'
            ? clonesByUid.get(cloneOrUid)
            : cloneOrUid;

        if (!cloneData || !radarChartInstance) return;

        const cloneVals = [
            cloneData.radar.remate,
            cloneData.radar.pase,
            cloneData.radar.defensa,
            cloneData.radar.porteria,
            cloneData.radar.potencial,
            cloneData.radar.fisico,
        ];

        const dataset = {
            label: `${cloneData.name_clean} (${cloneData.similitud}%)`,
            data: cloneVals,
            fill: true,
            backgroundColor: 'rgba(16, 185, 129, 0.24)',
            borderColor: '#10b981',
            pointBackgroundColor: '#10b981',
            pointBorderColor: '#fff',
            borderWidth: 2,
        };

        if (radarChartInstance.data.datasets.length > 1) {
            radarChartInstance.data.datasets[1] = dataset;
        } else {
            radarChartInstance.data.datasets.push(dataset);
        }

        radarChartInstance.update();
        showToast(`${cloneData.name_clean} superpuesto en el radar`, 'info');
        const targetCard = document.querySelector('.target-card');
        if (targetCard && typeof targetCard.scrollIntoView === 'function') {
            targetCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }
    }

    function renderTargetPlayerCard(p) {
        const setTxt = (id, txt) => {
            const el = document.getElementById(id);
            if (el) el.textContent = txt;
        };

        setTxt('target-ovr', p.ovr);
        const fotoEl = document.getElementById('target-foto');
        if (fotoEl) {
            delete fotoEl.dataset.fallbackApplied;
            fotoEl.src = safeAvatarSrc(p.foto);
        }
        setTxt('target-nombre', p.name_clean);

        const metaEl = document.getElementById('target-meta');
        if (metaEl) {
            metaEl.innerHTML = `
                <img src="${safeCrestSrc(p.escudo)}" data-fallback="crest" class="club-crest" alt="Escudo ${escapeHtml(p.equipo)}">
                <strong>${escapeHtml(p.equipo)}</strong> • ${escapeHtml(p.pos)} • ${p.age} años ${escapeHtml(p.flag || '')}
            `;
        }

        const quadEl = document.getElementById('target-badge-cuadrante');
        if (quadEl) {
            const col = escapeHtml(p.cuadrante_color || '#4f46e5');
            quadEl.innerHTML = `
                <span class="badge-tag" style="background: ${col}20; color: ${col}; border: 1px solid ${col}50;">
                    ${escapeHtml(p.cuadrante_titulo || '')}
                </span>
            `;
        }

        setTxt('target-st', p.st);
        setTxt('target-tk', p.tk);
        setTxt('target-ps', p.ps);
        setTxt('target-sh', p.sh);
        setTxt('target-valor-mercado', `${p.valor_mercado || '-'} M€`);
        setTxt('target-salario', `${p.salario_anual} M€/año`);
        setTxt('target-potencial', p.potencial);
        setTxt('target-ratio', `${p.ratio_calidad_precio} pts/M€`);

        const elOport = document.getElementById('target-badge-oportunidad');
        if (elOport) {
            elOport.style.color = p.oportunidad_color || '#10b981';
            elOport.innerHTML = `<i class="fa-solid ${mapScoutIcon(p.oportunidad_icono || 'fa-gem')}"></i> ${escapeHtml(p.oportunidad_titulo || 'Ganga de Mercado')}`;
        }

        const proyBox = document.getElementById('target-proyeccion-box');
        const proyBtn = document.getElementById('btn-target-proyeccion');
        if (proyBtn) {
            proyBtn.setAttribute('data-uid', p.uid);
        }

        if (proyBox) {
            if (p.proyeccion && p.proyeccion.es_elegible) {
                proyBox.classList.remove('is-hidden');
                setTxt('target-proy-arquetipo', p.proyeccion.arquetipo || 'Joven Promesa');
                setTxt('target-proy-ovr-curr', p.ovr);
                setTxt('target-proy-ovr-techo', p.proyeccion.ovr_techo);
                setTxt('target-proy-delta', `+${p.proyeccion.delta_ovr_techo}`);
                const pct = p.proyeccion.ovr_techo > 0 ? Math.min(100, (p.ovr / p.proyeccion.ovr_techo) * 100) : 100;
                const bar = document.getElementById('target-proy-bar');
                if (bar) bar.style.width = `${pct.toFixed(1)}%`;
                setTxt('target-proy-plusvalia', `+${p.proyeccion.plusvalia_estimada} M€`);
            } else {
                proyBox.classList.add('is-hidden');
            }
        }
    }

    function cambiarJugadorObjetivo(uid) {
        if (!uid) return;
        cambiarPestana('tab-lookalike');
        syncUrlState('tab-lookalike', uid);

        fetch(`/api/scouting/jugador/${encodeURIComponent(uid)}`)
            .then(r => r.json())
            .then(data => {
                if (data.status === 'ok' && data.jugador) {
                    targetPlayer = data.jugador;
                    renderTargetPlayerCard(targetPlayer);
                    inicializarRadar();
                    actualizarClonesAjax();
                    sincronizarControlesConJugador(uid);
                    showToast(`Objetivo actualizado: ${targetPlayer.name_clean}`, 'success');
                }
            })
            .catch(err => {
                console.error('Error cargando jugador:', err);
                showToast('No se pudo cargar la ficha del jugador', 'error');
            });
    }

    function actualizarClonesAjax() {
        if (!targetPlayer) return;
        const chkBaratos = document.getElementById('chk-solo-baratos');
        const chkJovenes = document.getElementById('chk-solo-jovenes');
        const selDiv = document.getElementById('filtro-division-clones');

        const soloBaratos = chkBaratos && chkBaratos.checked ? 1 : 0;
        const soloJovenes = chkJovenes && chkJovenes.checked ? 1 : 0;
        const divFiltro = selDiv ? selDiv.value : 'todas';

        const url = `/api/scouting/clones/${encodeURIComponent(targetPlayer.uid)}?solo_mas_baratos=${soloBaratos}&solo_mas_jovenes=${soloJovenes}&division=${encodeURIComponent(divFiltro)}&limite=8`;

        fetch(url)
            .then(r => r.json())
            .then(data => {
                if (data.status === 'ok') {
                    renderClonesList(data.clones || []);
                }
            })
            .catch(err => {
                console.error('Error al actualizar clones:', err);
                showToast('Error al recalcular clones tácticos', 'error');
            });
    }

    function renderClonesList(clones) {
        const container = document.getElementById('clones-list');
        const countBadge = document.getElementById('clones-count-badge');
        if (countBadge) countBadge.textContent = `${clones.length} alternativas encontradas`;
        if (!container) return;

        clonesByUid.clear();

        if (!clones || clones.length === 0) {
            container.innerHTML = `
                <div class="empty-state-box">
                    <i class="fa-solid fa-user-slash"></i>
                    <h3>No se encontraron clones con los filtros actuales</h3>
                    <p>Prueba desactivando "Solo Más Baratos" o ampliando el rango de división.</p>
                </div>
            `;
            return;
        }

        container.innerHTML = clones.map(c => {
            clonesByUid.set(c.uid, c);

            let badgeAhorro = '<span class="badge-tag badge-tag--neutral">Mismo salario</span>';
            if (c.ahorro_salario > 0) {
                badgeAhorro = `<span class="badge-tag badge-ahorro"><i class="fa-solid fa-piggy-bank"></i> Ahorro: +${c.ahorro_salario} M€/año</span>`;
            } else if (c.ahorro_salario < 0) {
                badgeAhorro = `<span class="badge-tag badge-coste"><i class="fa-solid fa-arrow-up"></i> Sobrecoste: ${(c.ahorro_salario * -1).toFixed(2)} M€/año</span>`;
            }

            const badgeEdad = c.diferencia_edad > 0
                ? `<span class="badge-tag badge-edad"><i class="fa-solid fa-clock-rotate-left"></i> ${c.diferencia_edad} años más joven</span>`
                : '';

            const badgeProyeccion = (c.proyeccion && c.proyeccion.es_elegible && c.proyeccion.delta_ovr_techo > 0)
                ? `<span class="badge-tag badge-tag--proy" data-action="modal-proy" data-uid="${escapeHtml(c.uid)}" title="Ver proyección de techo Sub-23: Techo ${c.proyeccion.ovr_techo} (+${c.proyeccion.delta_ovr_techo} OVR)">
                        <i class="fa-solid fa-wand-magic-sparkles"></i> Techo ${c.proyeccion.ovr_techo} (+${c.proyeccion.delta_ovr_techo})
                   </span>`
                : '';

            const tagCol = escapeHtml(c.color_etiqueta || '#3b82f6');
            const tagIcon = mapScoutIcon(c.icono_etiqueta);

            return `
                <article class="clone-card" data-uid="${escapeHtml(c.uid)}">
                    <div>
                        <img src="${safeAvatarSrc(c.foto)}" data-fallback="avatar" class="clone-avatar" alt="${escapeHtml(c.name_clean)}">
                    </div>
                    <div>
                        <div class="clone-title-row">
                            <h3 class="clone-name">${escapeHtml(c.name_clean)}</h3>
                            <img src="${safeCrestSrc(c.escudo)}" data-fallback="crest" class="club-crest" alt="Escudo ${escapeHtml(c.equipo)}">
                            <span class="clone-club">${escapeHtml(c.equipo)}</span>
                            <span class="clone-pos-age">(${escapeHtml(c.pos)} • ${c.age} años)</span>
                        </div>
                        <div class="clone-badges">
                            <span class="badge-tag" style="background: ${tagCol}18; color: ${tagCol}; border: 1px solid ${tagCol}45;">
                                <i class="fa-solid ${tagIcon}"></i> ${escapeHtml(c.etiqueta)}
                            </span>
                            <span class="badge-tag badge-tag--value">
                                <i class="fa-solid fa-coins"></i> ${c.valor_mercado || '--'} M€
                            </span>
                            ${badgeAhorro}
                            ${badgeEdad}
                            ${badgeProyeccion}
                        </div>
                        <div class="clone-metrics-row">
                            <div class="clone-affinity-wrap">
                                <strong>${c.similitud}%</strong> de afinidad
                                <div class="clone-match-bar-wrap">
                                    <div class="clone-match-bar" style="width: ${c.similitud}%;"></div>
                                </div>
                            </div>
                            <div class="clone-stats-strip">
                                ST: <b>${c.st}</b> | TK: <b>${c.tk}</b> | PS: <b>${c.ps}</b> | SH: <b>${c.sh}</b>
                            </div>
                            <div class="clone-salary">${c.salario_anual} M€</div>
                        </div>
                    </div>
                    <div class="clone-actions-col">
                        <div class="ovr-badge ovr-badge--clone">${c.ovr}</div>
                        <div class="clone-mini-btns">
                            <button type="button" class="btn btn-ghost-indigo btn-sm" data-action="h2h" data-uid="${escapeHtml(c.uid)}" title="Careo Cara a Cara contra el Jugador Objetivo">
                                <i class="fa-solid fa-scale-balanced"></i> H2H
                            </button>
                            <button type="button" class="btn btn-outline btn-sm" data-action="radar" data-uid="${escapeHtml(c.uid)}" title="Superponer polígono en el radar">
                                <i class="fa-solid fa-crosshairs"></i>
                            </button>
                        </div>
                        <button type="button" class="btn btn-primary btn-sm" data-action="select-target" data-uid="${escapeHtml(c.uid)}" title="Convertir a este jugador en el objetivo">
                            <i class="fa-solid fa-crosshairs"></i> Seleccionar
                        </button>
                    </div>
                </article>
            `;
        }).join('');
    }

    // ------------------------------------------------------------------
    // TAB 2: SCATTER PLOT (Chart.js)
    // ------------------------------------------------------------------
    function cargarScatterPlot() {
        const divEl = document.getElementById('scatter-div-filter');
        const posEl = document.getElementById('scatter-pos-filter');
        const divFiltro = divEl ? divEl.value : 'todas';
        const posFiltro = posEl ? posEl.value : 'todas';

        fetch(`/api/scouting/scatter?div=${encodeURIComponent(divFiltro)}&pos=${encodeURIComponent(posFiltro)}`)
            .then(r => r.json())
            .then(res => {
                if (res.status === 'ok') {
                    scatterLoaded = true;
                    renderScatterChart(res.puntos || []);
                }
            })
            .catch(err => console.error('Error cargando scatter plot:', err));
    }

    function renderScatterChart(puntos) {
        if (typeof Chart === 'undefined') return;
        const ctx = document.getElementById('scatterChart');
        if (!ctx) return;

        const grupos = {
            ganga: { label: 'Gangas / Chollos (Oro)', data: [], color: '#eab308' },
            crack: { label: 'Cracks Consolidados (Azul)', data: [], color: '#3b82f6' },
            sobrepagado: { label: 'Riesgo Salarial (Rojo)', data: [], color: '#ef4444' },
            rotacion: { label: 'Fondo de Armario (Gris)', data: [], color: '#94a3b8' },
        };

        puntos.forEach(p => {
            if (grupos[p.cuadrante]) {
                grupos[p.cuadrante].data.push({
                    x: p.salario_anual,
                    y: p.ovr,
                    player: p,
                });
            }
        });

        const datasets = Object.values(grupos).map(g => ({
            label: g.label,
            data: g.data,
            backgroundColor: `${g.color}bb`,
            borderColor: g.color,
            pointRadius: 5,
            pointHoverRadius: 9,
        }));

        if (scatterChartInstance) {
            scatterChartInstance.destroy();
        }

        scatterChartInstance = new Chart(ctx, {
            type: 'scatter',
            data: { datasets },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                onClick: (_evt, activeEls) => {
                    if (activeEls && activeEls.length > 0) {
                        const el = activeEls[0];
                        const pt = datasets[el.datasetIndex].data[el.index];
                        if (pt && pt.player) {
                            cambiarJugadorObjetivo(pt.player.uid);
                        }
                    }
                },
                scales: {
                    x: {
                        title: {
                            display: true,
                            text: 'Salario Anual (M€)',
                            font: { weight: '700', size: 12, family: 'Inter' },
                            color: '#475569',
                        },
                        grid: { color: 'rgba(15, 23, 42, 0.06)' },
                        suggestedMin: 0,
                        suggestedMax: 10,
                    },
                    y: {
                        title: {
                            display: true,
                            text: 'Valoración Global (OVR)',
                            font: { weight: '700', size: 12, family: 'Inter' },
                            color: '#475569',
                        },
                        grid: { color: 'rgba(15, 23, 42, 0.06)' },
                        suggestedMin: 45,
                        suggestedMax: 100,
                    },
                },
                plugins: {
                    tooltip: {
                        backgroundColor: '#0f172a',
                        titleFont: { size: 13, weight: '800' },
                        bodyFont: { size: 12 },
                        padding: 12,
                        cornerRadius: 8,
                        callbacks: {
                            title: (items) => {
                                const p = items[0].raw.player;
                                return `${p.name} (${p.pos}) - ${p.equipo}`;
                            },
                            label: (item) => {
                                const p = item.raw.player;
                                return [
                                    `OVR: ${p.ovr} | Salario: ${p.salario_anual} M€/año`,
                                    `Ratio Calidad/Precio: ${p.ratio} pts/M€`,
                                    'Haz clic para abrir en Lookalike Finder',
                                ];
                            },
                        },
                    },
                    legend: {
                        position: 'top',
                        labels: {
                            usePointStyle: true,
                            padding: 16,
                            font: { weight: '700', size: 11 },
                        },
                    },
                },
            },
        });
    }

    // ------------------------------------------------------------------
    // TAB 3: RADAR WONDERKIDS SUB-23 (FILTRO, ORDENACIÓN Y CSV)
    // ------------------------------------------------------------------
    function filtrarTablaWonderkids() {
        const inputTxt = document.getElementById('filtro-texto-wk');
        const selPos = document.getElementById('filtro-pos-wk');
        const texto = inputTxt ? inputTxt.value.toLowerCase().trim() : '';
        const pos = selPos ? selPos.value : 'todas';
        const filas = document.querySelectorAll('.fila-wk');

        let visibleCount = 0;
        filas.forEach(f => {
            const nombre = f.getAttribute('data-nombre') || '';
            const equipo = f.getAttribute('data-equipo') || '';
            const pPos = f.getAttribute('data-pos') || '';

            const matchTexto = !texto || nombre.includes(texto) || equipo.includes(texto);
            let matchPos = true;
            if (pos !== 'todas') {
                if (pos === 'DF') matchPos = (pPos === 'DF' || pPos === 'DM');
                else if (pos === 'MF') matchPos = (pPos === 'MF' || pPos === 'AM');
                else matchPos = (pPos === pos);
            }

            const visible = matchTexto && matchPos;
            f.style.display = visible ? '' : 'none';
            if (visible) visibleCount++;
        });

        const countBadge = document.getElementById('wk-count-badge');
        if (countBadge) {
            countBadge.textContent = `${visibleCount} de ${filas.length} perlas`;
        }

        const emptyRow = document.getElementById('wk-empty-row');
        if (emptyRow) {
            emptyRow.style.display = visibleCount === 0 ? '' : 'none';
        }
    }

    function ordenarTablaWonderkids(sortKey) {
        const tbody = document.querySelector('#tabla-wonderkids tbody');
        if (!tbody || !sortKey) return;

        if (wkSortState.key === sortKey) {
            wkSortState.dir = wkSortState.dir === 'desc' ? 'asc' : 'desc';
        } else {
            wkSortState.key = sortKey;
            wkSortState.dir = (sortKey === 'age' || sortKey === 'sal') ? 'asc' : 'desc';
        }

        const rows = Array.from(tbody.querySelectorAll('tr.fila-wk'));
        const emptyRow = document.getElementById('wk-empty-row');
        const attrName = `data-${sortKey}`;

        rows.sort((a, b) => {
            const va = parseFloat(a.getAttribute(attrName) || '0');
            const vb = parseFloat(b.getAttribute(attrName) || '0');
            return wkSortState.dir === 'asc' ? (va - vb) : (vb - va);
        });

        rows.forEach(r => tbody.appendChild(r));
        if (emptyRow) tbody.appendChild(emptyRow);

        document.querySelectorAll('#tabla-wonderkids th.sortable-wk').forEach(th => {
            const key = th.getAttribute('data-sort');
            const isCurrent = key === sortKey;
            th.classList.toggle('is-sorted', isCurrent);
            th.setAttribute('aria-sort', isCurrent ? (wkSortState.dir === 'asc' ? 'ascending' : 'descending') : 'none');
            const icon = th.querySelector('.wk-sort-icon');
            if (icon) {
                icon.className = `fa-solid wk-sort-icon ${isCurrent ? (wkSortState.dir === 'asc' ? 'fa-sort-up' : 'fa-sort-down') : 'fa-sort'}`;
            }
        });
    }

    function downloadCsv(filename, headers, rows) {
        const escapeCell = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`;
        const lines = [headers.map(escapeCell).join(',')];
        rows.forEach(r => lines.push(r.map(escapeCell).join(',')));
        const csvContent = `\uFEFF${lines.join('\r\n')}`;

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

    function exportarWonderkidsCsv() {
        const visibleRows = Array.from(document.querySelectorAll('#tabla-wonderkids tr.fila-wk'))
            .filter(r => r.style.display !== 'none');

        if (visibleRows.length === 0) {
            showToast('No hay wonderkids visibles para exportar', 'info');
            return;
        }

        const headers = ['Jugador', 'Club', 'Posición', 'Edad', 'OVR', 'Potencial', 'Techo OVR', 'Delta Techo', 'Plusvalía (M€)', 'Valor Mercado (M€)', 'Salario (M€)'];
        const dataRows = visibleRows.map(r => [
            r.getAttribute('data-display-name') || r.getAttribute('data-nombre') || '',
            r.getAttribute('data-display-team') || r.getAttribute('data-equipo') || '',
            r.getAttribute('data-pos') || '',
            r.getAttribute('data-age') || '',
            r.getAttribute('data-ovr') || '',
            r.getAttribute('data-pot') || '',
            r.getAttribute('data-techo') || '',
            r.getAttribute('data-delta') || '',
            r.getAttribute('data-plusvalia') || '',
            r.getAttribute('data-val') || '',
            r.getAttribute('data-sal') || '',
        ]);

        downloadCsv('wonderkids_sub23_esms.csv', headers, dataRows);
        showToast(`Exportadas ${dataRows.length} perlas Sub-23 a CSV`, 'success');
    }

    // ------------------------------------------------------------------
    // TAB 4: BUSCADOR PARAMÉTRICO PRO
    // ------------------------------------------------------------------
    function actualizarSliderDisplay(statKey, val) {
        const badge = document.getElementById(`val-slider-${statKey}`);
        if (badge) badge.textContent = val;

        if (proSearchTimer) window.clearTimeout(proSearchTimer);
        proSearchTimer = window.setTimeout(() => {
            ejecutarBusquedaParametrica();
        }, 120);
    }

    function aplicarPresetScout(preset, clickedBtn) {
        resetFiltrosPro(false);
        document.querySelectorAll('.pro-preset-btn').forEach(b => {
            const match = clickedBtn ? b === clickedBtn : b.getAttribute('data-preset') === preset;
            b.classList.toggle('active', match);
        });

        const setEl = (id, val) => {
            const el = document.getElementById(id);
            if (el) el.value = val;
        };
        const setSlider = (k, val) => {
            setEl(`slider-${k}`, val);
            const bg = document.getElementById(`val-slider-${k}`);
            if (bg) bg.textContent = String(val);
        };

        if (preset === 'gangas_sub23') {
            setEl('pro-filter-edad', '23');
            setEl('pro-filter-salario', '3.5');
            setEl('pro-filter-cuad', 'ganga');
        } else if (preset === 'centrales_muro') {
            setSlider('tk', 8);
            setEl('pro-filter-pos', 'DEF');
            setEl('pro-filter-edad', '29');
        } else if (preset === 'francotiradores') {
            setSlider('sh', 8);
            setEl('pro-filter-pos', 'FW');
        } else if (preset === 'cerebros_pase') {
            setSlider('ps', 8);
            setEl('pro-filter-pos', 'MED');
        } else if (preset === 'porteros_muro') {
            setSlider('st', 8);
            setEl('pro-filter-pos', 'GK');
        }

        ejecutarBusquedaParametrica();
    }

    function resetFiltrosPro(autoRun = true) {
        ['st', 'tk', 'ps', 'sh'].forEach(k => {
            const sl = document.getElementById(`slider-${k}`);
            if (sl) sl.value = 1;
            const bg = document.getElementById(`val-slider-${k}`);
            if (bg) bg.textContent = '1';
        });

        const defaults = {
            'pro-filter-pos': '',
            'pro-filter-div': '',
            'pro-filter-edad': '45',
            'pro-filter-salario': '',
            'pro-filter-cuad': '',
            'pro-filter-order': 'ovr',
        };
        Object.entries(defaults).forEach(([id, val]) => {
            const el = document.getElementById(id);
            if (el) el.value = val;
        });

        document.querySelectorAll('.pro-preset-btn').forEach(b => b.classList.remove('active'));
        if (autoRun) ejecutarBusquedaParametrica();
    }

    function ejecutarBusquedaParametrica() {
        const val = (id, fb = '') => {
            const el = document.getElementById(id);
            return el ? el.value : fb;
        };

        const orden = val('pro-filter-order', 'ovr');
        const ordenDir = (orden === 'salario' || orden === 'age') ? 'asc' : 'desc';

        const params = new URLSearchParams({
            min_st: val('slider-st', '1'),
            min_tk: val('slider-tk', '1'),
            min_ps: val('slider-ps', '1'),
            min_sh: val('slider-sh', '1'),
            pos: val('pro-filter-pos', ''),
            div: val('pro-filter-div', ''),
            max_edad: val('pro-filter-edad', '45'),
            max_salario: val('pro-filter-salario', ''),
            cuadrante: val('pro-filter-cuad', ''),
            orden_por: orden,
            orden_dir: ordenDir,
            limite: 60,
        });

        const countBadge = document.getElementById('pro-search-count-badge');
        if (countBadge) {
            countBadge.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Filtrando...';
        }

        fetch(`/api/scouting/search?${params.toString()}`)
            .then(r => r.json())
            .then(data => {
                proSearchHasRun = true;
                if (data.status === 'ok') {
                    lastProSearchResults = data.jugadores || [];
                    renderTablaProSearch(lastProSearchResults, data.total || 0);
                }
            })
            .catch(err => {
                console.error('Error en búsqueda paramétrica:', err);
                if (countBadge) countBadge.textContent = 'Error de búsqueda';
            });
    }

    function renderTablaProSearch(jugadores, totalCount) {
        const tbody = document.getElementById('tabla-pro-search-body');
        const countBadge = document.getElementById('pro-search-count-badge');
        if (countBadge) {
            countBadge.innerHTML = `<i class="fa-solid fa-check"></i> ${totalCount} futbolistas cumplen el perfil`;
        }
        if (!tbody) return;

        if (!jugadores || jugadores.length === 0) {
            tbody.innerHTML = `
                <tr>
                    <td colspan="11">
                        <div class="empty-state-box">
                            <i class="fa-solid fa-filter-circle-xmark"></i>
                            <h3>Ningún futbolista cumple todos los filtros seleccionados</h3>
                            <p>Prueba reduciendo los valores mínimos de los sliders o flexibilizando el salario tope.</p>
                        </div>
                    </td>
                </tr>
            `;
            return;
        }

        tbody.innerHTML = jugadores.map((p, idx) => {
            const oportCol = escapeHtml(p.oportunidad_color || '#10b981');
            const oportIco = mapScoutIcon(p.oportunidad_icono || 'fa-gem');
            const hasProy = p.proyeccion && p.proyeccion.es_elegible;

            return `
                <tr>
                    <td class="num-mono">${idx + 1}</td>
                    <td>
                        <div class="tbl-player-cell">
                            <img src="${safeAvatarSrc(p.foto)}" data-fallback="avatar" class="tbl-avatar-md" alt="${escapeHtml(p.name_clean)}">
                            <div>
                                <strong>${escapeHtml(p.name_clean)}</strong> ${escapeHtml(p.flag || '')}
                                <div class="tbl-player-sub">
                                    <img src="${safeCrestSrc(p.escudo)}" data-fallback="crest" class="club-crest" alt="">
                                    <span>${escapeHtml(p.equipo)}</span> • <span>${p.division}ª Div</span>
                                </div>
                            </div>
                        </div>
                    </td>
                    <td><span class="tbl-pos-badge">${escapeHtml(p.pos)}</span></td>
                    <td class="num-mono">${p.age}a</td>
                    <td class="num-mono"><b>${p.st}</b> - <b>${p.tk}</b> - <b>${p.ps}</b> - <b>${p.sh}</b></td>
                    <td>
                        <span class="ovr-badge ovr-badge--sm">${p.ovr}</span>
                        ${hasProy && p.proyeccion.delta_ovr_techo > 0 ? `
                            <div>
                                <button type="button" class="pro-techo-link" data-action="modal-proy" data-uid="${escapeHtml(p.uid)}" title="Ver proyección de techo Sub-23">
                                    <i class="fa-solid fa-wand-magic-sparkles"></i> Techo ${p.proyeccion.ovr_techo}
                                </button>
                            </div>
                        ` : ''}
                    </td>
                    <td class="num-mono" style="color: #7c3aed; font-weight: 700;">${p.potencial}</td>
                    <td class="num-mono" style="color: #4f46e5; font-weight: 700;">${p.valor_mercado || '--'} M€</td>
                    <td class="num-mono"><strong>${p.salario_anual} M€</strong></td>
                    <td>
                        <span class="badge-tag" style="background: ${oportCol}15; color: ${oportCol}; border: 1px solid ${oportCol}40;">
                            <i class="fa-solid ${oportIco}"></i> ${escapeHtml(p.oportunidad_titulo || 'Ganga')}
                        </span>
                    </td>
                    <td style="text-align: right;">
                        <div style="display: inline-flex; gap: 5px; justify-content: flex-end;">
                            <button type="button" class="btn btn-ghost-indigo btn-sm" data-action="h2h-pro" data-uid="${escapeHtml(p.uid)}" title="Comparar Cara a Cara">
                                <i class="fa-solid fa-scale-balanced"></i>
                            </button>
                            ${hasProy ? `
                                <button type="button" class="btn btn-ghost-violet btn-sm" data-action="modal-proy" data-uid="${escapeHtml(p.uid)}" title="Ver proyección de techo">
                                    <i class="fa-solid fa-wand-magic-sparkles"></i>
                                </button>
                            ` : ''}
                            <button type="button" class="btn btn-outline btn-sm" data-action="select-target" data-uid="${escapeHtml(p.uid)}" title="Analizar y buscar sustitutos">
                                <i class="fa-solid fa-crosshairs"></i> Clonar
                            </button>
                        </div>
                    </td>
                </tr>
            `;
        }).join('');
    }

    function exportarProSearchCsv() {
        if (!lastProSearchResults || lastProSearchResults.length === 0) {
            showToast('Ejecuta primero una búsqueda con resultados para exportar', 'info');
            return;
        }

        const headers = ['Rank', 'Jugador', 'Equipo', 'División', 'Posición', 'Edad', 'ST', 'TK', 'PS', 'SH', 'OVR', 'Potencial', 'Valor Mercado (M€)', 'Salario Anual (M€)', 'Oportunidad'];
        const rows = lastProSearchResults.map((p, idx) => [
            idx + 1,
            p.name_clean,
            p.equipo,
            p.division,
            p.pos,
            p.age,
            p.st,
            p.tk,
            p.ps,
            p.sh,
            p.ovr,
            p.potencial,
            p.valor_mercado ?? '',
            p.salario_anual,
            p.oportunidad_titulo || '',
        ]);

        downloadCsv('scouting_parametrico_esms.csv', headers, rows);
        showToast(`Exportados ${rows.length} perfiles de Scouting PRO`, 'success');
    }

    function seleccionarYClonarJugador(uid) {
        cambiarJugadorObjetivo(uid);
        const grid = document.querySelector('.lookalike-grid');
        if (grid && typeof grid.scrollIntoView === 'function') {
            grid.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
    }

    // ------------------------------------------------------------------
    // FASE 4: MODAL PROYECTOR DE TECHO SUB-23
    // ------------------------------------------------------------------
    function abrirModalProyeccion(uid) {
        if (!uid) return;
        modalActivePlayerUid = uid;

        const modal = document.getElementById('modal-proyeccion-sub23');
        if (!modal) return;

        lastFocusedBeforeModal = document.activeElement;
        modal.classList.add('is-open');
        modal.style.display = 'flex';
        modal.setAttribute('aria-hidden', 'false');
        document.body.style.overflow = 'hidden';

        const closeBtn = modal.querySelector('.modal-close-btn');
        if (closeBtn) closeBtn.focus();

        fetch(`/api/scouting/proyeccion/${encodeURIComponent(uid)}`)
            .then(r => r.json())
            .then(data => {
                if (data.status === 'ok') {
                    renderModalProyeccion(data.jugador, data.proyeccion);
                } else {
                    showToast('No se pudo cargar la proyección Sub-23', 'error');
                }
            })
            .catch(err => {
                console.error('Error cargando proyección:', err);
                showToast('Error al cargar proyección Sub-23', 'error');
            });
    }

    function cerrarModalProyeccion(e) {
        if (e && e.target && e.target.closest && e.target.closest('.modal-card')) return;
        const modal = document.getElementById('modal-proyeccion-sub23');
        if (!modal) return;

        modal.classList.remove('is-open');
        modal.style.display = 'none';
        modal.setAttribute('aria-hidden', 'true');
        document.body.style.overflow = '';

        if (lastFocusedBeforeModal && typeof lastFocusedBeforeModal.focus === 'function') {
            lastFocusedBeforeModal.focus();
            lastFocusedBeforeModal = null;
        }
    }

    function renderModalProyeccion(j, p) {
        const setTxt = (id, val) => {
            const el = document.getElementById(id);
            if (el) el.textContent = val;
        };

        const fotoEl = document.getElementById('m-proy-foto');
        if (fotoEl) {
            delete fotoEl.dataset.fallbackApplied;
            fotoEl.src = safeAvatarSrc(j.foto);
        }
        const escEl = document.getElementById('m-proy-escudo');
        if (escEl) {
            delete escEl.dataset.fallbackApplied;
            escEl.src = safeCrestSrc(j.escudo);
        }

        setTxt('m-proy-nombre', j.name_clean);
        setTxt('m-proy-flag', j.flag || '');
        setTxt('m-proy-equipo', j.equipo);
        setTxt('m-proy-pos', j.pos);
        setTxt('m-proy-edad', `${j.age} años`);

        const arqBadge = document.getElementById('m-proy-arquetipo');
        if (arqBadge) {
            const col = p.arquetipo_color || '#8b5cf6';
            arqBadge.textContent = p.arquetipo || 'Joven Promesa';
            arqBadge.style.background = `${col}20`;
            arqBadge.style.color = col;
            arqBadge.style.border = `1px solid ${col}50`;
        }

        setTxt('m-proy-ovr-curr', p.ovr_actual);
        setTxt('m-proy-ovr-2t', p.ovr_2t);
        setTxt('m-proy-edad-prime', `${p.edad_prime}a`);
        setTxt('m-proy-ovr-techo', p.ovr_techo);

        const pctBar = p.ovr_techo > 0 ? Math.min(100, (p.ovr_actual / p.ovr_techo) * 100) : 100;
        const barEl = document.getElementById('m-proy-bar');
        if (barEl) barEl.style.width = `${pctBar.toFixed(1)}%`;

        setTxt('m-proy-delta-txt', `+${p.delta_ovr_techo} OVR (${p.ovr_actual} → ${p.ovr_techo})`);
        setTxt('m-proy-certeza', `${p.certeza_scouting} (${p.certeza_pct}%)`);

        setTxt('m-stat-st-curr', p.stats_actual.st);
        setTxt('m-stat-st-techo', p.stats_techo.st);
        setTxt('m-stat-tk-curr', p.stats_actual.tk);
        setTxt('m-stat-tk-techo', p.stats_techo.tk);
        setTxt('m-stat-ps-curr', p.stats_actual.ps);
        setTxt('m-stat-ps-techo', p.stats_techo.ps);
        setTxt('m-stat-sh-curr', p.stats_actual.sh);
        setTxt('m-stat-sh-techo', p.stats_techo.sh);

        setTxt('m-proy-val-curr', `${p.valor_mercado_actual} M€`);
        setTxt('m-proy-val-techo', `${p.valor_mercado_techo} M€`);
        setTxt('m-proy-plusvalia', `+${p.plusvalia_estimada} M€`);
        setTxt('m-proy-roi-mult', `x${p.roi_multiplicador} ROI`);
    }

    function clonarDesdeModalProyeccion() {
        if (modalActivePlayerUid) {
            cerrarModalProyeccion();
            seleccionarYClonarJugador(modalActivePlayerUid);
        }
    }

    // ------------------------------------------------------------------
    // TAB 5: COMPARADOR CARA A CARA (HEAD-TO-HEAD)
    // ------------------------------------------------------------------
    function fillH2HSelectOptions(selectEl, query, selectedUid) {
        if (!selectEl) return;
        const q = String(query || '').trim().toLowerCase();

        const filtered = q
            ? TODOS_LOS_JUGADORES.filter(p =>
                (p.name || '').toLowerCase().includes(q) ||
                (p.equipo || '').toLowerCase().includes(q) ||
                (p.pos || '').toLowerCase().includes(q)
            )
            : TODOS_LOS_JUGADORES;

        const frag = document.createDocumentFragment();
        if (filtered.length === 0) {
            const emptyOpt = document.createElement('option');
            emptyOpt.value = selectedUid || '';
            emptyOpt.textContent = 'Sin coincidencias para este filtro';
            frag.appendChild(emptyOpt);
        } else {
            filtered.forEach(p => {
                const opt = document.createElement('option');
                opt.value = p.uid;
                opt.textContent = `${p.name} (${p.pos}) — ${p.equipo} [OVR ${p.ovr}]`;
                frag.appendChild(opt);
            });
        }

        selectEl.innerHTML = '';
        selectEl.appendChild(frag);

        if (selectedUid && filtered.some(p => p.uid === selectedUid)) {
            selectEl.value = selectedUid;
        } else if (filtered.length > 0) {
            selectEl.value = filtered[0].uid;
        }
    }

    function poblarSelectoresH2H() {
        const selA = document.getElementById('h2h-select-a');
        const selB = document.getElementById('h2h-select-b');
        if (!selA || !selB || TODOS_LOS_JUGADORES.length === 0) return;

        const defaultA = (targetPlayer && targetPlayer.uid) || TODOS_LOS_JUGADORES[0].uid;
        const secondDifferent = TODOS_LOS_JUGADORES.find(p => p.uid !== defaultA);
        const defaultB = (secondDifferent && secondDifferent.uid) || defaultA;

        fillH2HSelectOptions(selA, '', defaultA);
        fillH2HSelectOptions(selB, '', defaultB);

        const searchA = document.getElementById('h2h-search-a');
        const searchB = document.getElementById('h2h-search-b');
        if (searchA) {
            searchA.addEventListener('input', () => {
                const prev = selA.value;
                fillH2HSelectOptions(selA, searchA.value, prev);
                if (selA.value && selA.value !== prev) ejecutarComparacionH2H();
            });
        }
        if (searchB) {
            searchB.addEventListener('input', () => {
                const prev = selB.value;
                fillH2HSelectOptions(selB, searchB.value, prev);
                if (selB.value && selB.value !== prev) ejecutarComparacionH2H();
            });
        }
    }

    function iniciarComparacionH2H(uidA, uidB) {
        const selA = document.getElementById('h2h-select-a');
        const selB = document.getElementById('h2h-select-b');
        const searchA = document.getElementById('h2h-search-a');
        const searchB = document.getElementById('h2h-search-b');

        if (searchA) searchA.value = '';
        if (searchB) searchB.value = '';
        if (selA && uidA) fillH2HSelectOptions(selA, '', uidA);
        if (selB && uidB) fillH2HSelectOptions(selB, '', uidB);

        cambiarPestana('tab-h2h-comparator');
        ejecutarComparacionH2H();
        window.scrollTo({ top: 120, behavior: 'smooth' });
    }

    function intercambiarJugadoresH2H() {
        const selA = document.getElementById('h2h-select-a');
        const selB = document.getElementById('h2h-select-b');
        if (!selA || !selB) return;

        const uidA = selA.value;
        const uidB = selB.value;
        const searchA = document.getElementById('h2h-search-a');
        const searchB = document.getElementById('h2h-search-b');
        if (searchA) searchA.value = '';
        if (searchB) searchB.value = '';

        fillH2HSelectOptions(selA, '', uidB);
        fillH2HSelectOptions(selB, '', uidA);
        ejecutarComparacionH2H();
    }

    function ejecutarComparacionH2H() {
        const selA = document.getElementById('h2h-select-a');
        const selB = document.getElementById('h2h-select-b');
        if (!selA || !selB || !selA.value || !selB.value) return;

        fetch(`/api/scouting/comparar?uid_a=${encodeURIComponent(selA.value)}&uid_b=${encodeURIComponent(selB.value)}`)
            .then(r => r.json())
            .then(data => {
                if (data.status === 'ok') {
                    h2hHasRun = true;
                    renderComparadorH2H(data);
                }
            })
            .catch(err => console.error('Error en comparador H2H:', err));
    }

    function renderComparadorH2H(data) {
        const a = data.jugador_a;
        const b = data.jugador_b;
        const d = data.deltas;
        const v = data.veredicto;

        const setTxt = (id, val) => {
            const el = document.getElementById(id);
            if (el) el.textContent = val;
        };

        setTxt('th-h2h-name-a', a.name_clean);
        setTxt('th-h2h-name-b', b.name_clean);
        setTxt('h2h-legend-a', a.name_clean);
        setTxt('h2h-legend-b', b.name_clean);

        const populateCorner = (prefix, p) => {
            setTxt(`h2h-${prefix}-ovr`, p.ovr);
            const foto = document.getElementById(`h2h-${prefix}-foto`);
            if (foto) {
                delete foto.dataset.fallbackApplied;
                foto.src = safeAvatarSrc(p.foto);
            }
            setTxt(`h2h-${prefix}-nombre`, p.name_clean);
            const meta = document.getElementById(`h2h-${prefix}-meta`);
            if (meta) {
                meta.innerHTML = `
                    <img src="${safeCrestSrc(p.escudo)}" data-fallback="crest" class="club-crest" alt="">
                    <strong>${escapeHtml(p.equipo)}</strong> • ${escapeHtml(p.pos)} • ${p.age} años ${escapeHtml(p.flag || '')}
                `;
            }
            setTxt(`h2h-${prefix}-st`, p.st);
            setTxt(`h2h-${prefix}-tk`, p.tk);
            setTxt(`h2h-${prefix}-ps`, p.ps);
            setTxt(`h2h-${prefix}-sh`, p.sh);
            setTxt(`h2h-${prefix}-val`, `${p.valor_mercado || '--'} M€`);
            setTxt(`h2h-${prefix}-sal`, `${p.salario_anual} M€`);
            setTxt(`h2h-${prefix}-roi`, `${p.ratio_calidad_precio} pts/M€`);
            setTxt(`h2h-${prefix}-pot`, p.potencial);

            const cloneBtn = document.getElementById(`h2h-btn-clonar-${prefix}`);
            if (cloneBtn) {
                cloneBtn.onclick = () => seleccionarYClonarJugador(p.uid);
            }
        };

        populateCorner('a', a);
        populateCorner('b', b);

        setTxt('h2h-ver-dep-nom', v.ganador_deportivo);
        setTxt('h2h-ver-dep-desc', v.desc_deportivo);
        setTxt('h2h-ver-eco-nom', v.ganador_financiero);
        setTxt('h2h-ver-eco-desc', v.desc_financiero);
        setTxt('h2h-ver-gen-nom', v.ganador_generacional);
        setTxt('h2h-ver-gen-desc', v.desc_generacional);
        setTxt('h2h-ver-dictamen', v.dictamen_scout);

        renderH2HRadarChart(a, b);
        renderH2HTablaDiferencial(a, b, d);
    }

    function renderH2HRadarChart(a, b) {
        if (typeof Chart === 'undefined') return;
        const canvas = document.getElementById('h2hRadarChart');
        if (!canvas) return;

        const labels = ['Remate', 'Pase', 'Defensa', 'Portería', 'Potencial', 'Físico'];
        const valsA = [a.radar.remate, a.radar.pase, a.radar.defensa, a.radar.porteria, a.radar.potencial, a.radar.fisico];
        const valsB = [b.radar.remate, b.radar.pase, b.radar.defensa, b.radar.porteria, b.radar.potencial, b.radar.fisico];

        if (h2hRadarChartInstance) {
            h2hRadarChartInstance.data.datasets[0].label = a.name_clean;
            h2hRadarChartInstance.data.datasets[0].data = valsA;
            h2hRadarChartInstance.data.datasets[1].label = b.name_clean;
            h2hRadarChartInstance.data.datasets[1].data = valsB;
            h2hRadarChartInstance.update();
            return;
        }

        h2hRadarChartInstance = new Chart(canvas, {
            type: 'radar',
            data: {
                labels,
                datasets: [
                    {
                        label: a.name_clean,
                        data: valsA,
                        fill: true,
                        backgroundColor: 'rgba(79, 70, 229, 0.22)',
                        borderColor: '#4f46e5',
                        pointBackgroundColor: '#4f46e5',
                        pointBorderColor: '#fff',
                        borderWidth: 2.5,
                    },
                    {
                        label: b.name_clean,
                        data: valsB,
                        fill: true,
                        backgroundColor: 'rgba(5, 150, 105, 0.22)',
                        borderColor: '#059669',
                        pointBackgroundColor: '#059669',
                        pointBorderColor: '#fff',
                        borderWidth: 2.5,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    r: {
                        min: 0,
                        max: 100,
                        ticks: { display: false, stepSize: 20 },
                        grid: { color: '#e2e8f0' },
                        pointLabels: { font: { size: 10, weight: '700' }, color: '#475569' },
                    },
                },
                plugins: {
                    legend: { display: false },
                },
            },
        });
    }

    function renderH2HTablaDiferencial(a, b, d) {
        const tbody = document.getElementById('tbody-h2h-diff');
        if (!tbody) return;

        function formatRow(label, valA, valB, delta, higherIsBetter = true, unit = '') {
            const dVal = higherIsBetter ? delta : -delta;
            let clsA = '';
            let clsB = '';
            let badgeDelta = '<span class="h2h-tie-pill">Empate</span>';

            if (dVal > 0) {
                clsA = 'h2h-cell-win-a';
                badgeDelta = `<span class="h2h-winner-pill h2h-winner-pill--a">+${Math.abs(delta)}${unit} (A)</span>`;
            } else if (dVal < 0) {
                clsB = 'h2h-cell-win-b';
                badgeDelta = `<span class="h2h-winner-pill h2h-winner-pill--b">+${Math.abs(delta)}${unit} (B)</span>`;
            }

            return `
                <tr>
                    <td><strong>${escapeHtml(label)}</strong></td>
                    <td class="${clsA} num-mono">${escapeHtml(valA)}${escapeHtml(unit)}</td>
                    <td style="text-align: center;">${badgeDelta}</td>
                    <td class="${clsB} num-mono">${escapeHtml(valB)}${escapeHtml(unit)}</td>
                </tr>
            `;
        }

        let rows = '';
        rows += formatRow('Media General (OVR)', a.ovr, b.ovr, d.ovr, true);
        rows += formatRow('Portería (ST)', a.st, b.st, d.st, true);
        rows += formatRow('Entrada / Defensa (TK)', a.tk, b.tk, d.tk, true);
        rows += formatRow('Pase / Distribución (PS)', a.ps, b.ps, d.ps, true);
        rows += formatRow('Remate / Gol (SH)', a.sh, b.sh, d.sh, true);
        rows += formatRow('Valor de Mercado', a.valor_mercado || '--', b.valor_mercado || '--', d.valor_mercado, true, ' M€');
        rows += formatRow('Salario Anual (Menor coste)', a.salario_anual, b.salario_anual, d.salario, false, ' M€');
        rows += formatRow('Eficiencia Inversión (ROI)', a.ratio_calidad_precio, b.ratio_calidad_precio, d.ratio_roi, true, ' pts/M€');
        rows += formatRow('Juventud (Menor edad)', a.age, b.age, d.age, false, ' años');
        rows += formatRow('Potencial Intrínseco', a.potencial, b.potencial, d.potencial, true);

        const proyA = a.proyeccion;
        const proyB = b.proyeccion;
        if ((proyA && proyA.es_elegible) || (proyB && proyB.es_elegible)) {
            const techoA = (proyA && proyA.es_elegible) ? proyA.ovr_techo : a.ovr;
            const techoB = (proyB && proyB.es_elegible) ? proyB.ovr_techo : b.ovr;
            rows += formatRow('Techo Proyectado Sub-23', techoA, techoB, techoA - techoB, true, ' OVR');
        }

        tbody.innerHTML = rows;
    }

    // ------------------------------------------------------------------
    // DELEGACIÓN DE EVENTOS E INICIALIZACIÓN DOM
    // ------------------------------------------------------------------
    function bindAllEvents() {
        // Navegación por pestañas + teclado (ArrowLeft/ArrowRight)
        const tabBar = document.querySelector('.tab-bar[role="tablist"]');
        if (tabBar) {
            tabBar.addEventListener('click', (e) => {
                const btn = e.target.closest('.tab-btn[data-tab]');
                if (btn) {
                    cambiarPestana(btn.getAttribute('data-tab'), btn);
                }
            });

            tabBar.addEventListener('keydown', (e) => {
                if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
                const btns = Array.from(tabBar.querySelectorAll('.tab-btn'));
                const currentIdx = btns.indexOf(document.activeElement);
                if (currentIdx === -1) return;

                e.preventDefault();
                const dir = e.key === 'ArrowRight' ? 1 : -1;
                const nextIdx = (currentIdx + dir + btns.length) % btns.length;
                const nextBtn = btns[nextIdx];
                nextBtn.focus();
                cambiarPestana(nextBtn.getAttribute('data-tab'), nextBtn);
            });
        }

        // Atajos en el Hero Oscuro
        document.querySelectorAll('[data-jump-tab]').forEach(btn => {
            btn.addEventListener('click', () => {
                cambiarPestana(btn.getAttribute('data-jump-tab'));
            });
        });

        // Delegación para acciones en clones y tabla pro search
        document.addEventListener('click', (e) => {
            const actionEl = e.target.closest('[data-action]');
            if (!actionEl) return;

            const action = actionEl.getAttribute('data-action');
            const uid = actionEl.getAttribute('data-uid');

            if (action === 'h2h') {
                iniciarComparacionH2H(targetPlayer ? targetPlayer.uid : uid, uid);
            } else if (action === 'h2h-pro') {
                iniciarComparacionH2H(targetPlayer ? targetPlayer.uid : uid, uid);
            } else if (action === 'radar') {
                compararEnRadar(uid);
            } else if (action === 'select-target') {
                seleccionarYClonarJugador(uid);
            } else if (action === 'modal-proy') {
                e.stopPropagation();
                abrirModalProyeccion(uid);
            }
        });

        // Botón proyección en tarjeta objetivo
        const targetProyBtn = document.getElementById('btn-target-proyeccion');
        if (targetProyBtn) {
            targetProyBtn.addEventListener('click', () => {
                const uid = targetProyBtn.getAttribute('data-uid') || (targetPlayer && targetPlayer.uid);
                abrirModalProyeccion(uid);
            });
        }

        // Wonderkids sort headers & CSV export
        document.querySelectorAll('#tabla-wonderkids th.sortable-wk[data-sort]').forEach(th => {
            th.addEventListener('click', () => {
                ordenarTablaWonderkids(th.getAttribute('data-sort'));
            });
        });

        const btnExportWk = document.getElementById('btn-export-wk-csv');
        if (btnExportWk) btnExportWk.addEventListener('click', exportarWonderkidsCsv);

        const btnExportPro = document.getElementById('btn-export-pro-csv');
        if (btnExportPro) btnExportPro.addEventListener('click', exportarProSearchCsv);

        // Pro Search presets
        document.querySelectorAll('.pro-preset-btn[data-preset]').forEach(btn => {
            btn.addEventListener('click', () => {
                aplicarPresetScout(btn.getAttribute('data-preset'), btn);
            });
        });

        // Escape cierra modal Sub-23
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape') {
                const modal = document.getElementById('modal-proyeccion-sub23');
                if (modal && modal.classList.contains('is-open')) {
                    cerrarModalProyeccion();
                }
            }
        });
    }

    function inicializarScouting() {
        installImageErrorFallback();
        readBootstrapData();
        inicializarBuscadorTexto();
        inicializarEventosSelectsCascada();
        poblarSelectoresH2H();
        bindAllEvents();

        if (targetPlayer && targetPlayer.uid) {
            sincronizarControlesConJugador(targetPlayer.uid);
        } else {
            const selDiv = document.getElementById('select-scout-div');
            const selClub = document.getElementById('select-scout-club');
            poblarClubesScouting(selDiv ? selDiv.value : '1');
            if (selClub) poblarJugadoresScouting(selClub.value);
        }

        cambiarModoSeleccion('search');

        if (targetPlayer) {
            inicializarRadar();
        }

        filtrarTablaWonderkids();

        try {
            const urlTab = new URL(window.location.href).searchParams.get('tab');
            if (urlTab && VALID_TABS.includes(urlTab)) {
                cambiarPestana(urlTab);
            }
        } catch (_) {
            // Ignorar
        }
    }

    document.addEventListener('DOMContentLoaded', inicializarScouting);

    // Exponer API global compatible con llamadas inline o depuración
    window.cambiarPestana = cambiarPestana;
    window.cambiarModoSeleccion = cambiarModoSeleccion;
    window.seleccionarJugadorDesdeBuscador = seleccionarJugadorDesdeBuscador;
    window.limpiarBusquedaJugador = limpiarBusquedaJugador;
    window.compararEnRadar = compararEnRadar;
    window.cambiarJugadorObjetivo = cambiarJugadorObjetivo;
    window.actualizarClonesAjax = actualizarClonesAjax;
    window.cargarScatterPlot = cargarScatterPlot;
    window.filtrarTablaWonderkids = filtrarTablaWonderkids;
    window.ordenarTablaWonderkids = ordenarTablaWonderkids;
    window.exportarWonderkidsCsv = exportarWonderkidsCsv;
    window.actualizarSliderDisplay = actualizarSliderDisplay;
    window.aplicarPresetScout = aplicarPresetScout;
    window.resetFiltrosPro = resetFiltrosPro;
    window.ejecutarBusquedaParametrica = ejecutarBusquedaParametrica;
    window.exportarProSearchCsv = exportarProSearchCsv;
    window.seleccionarYClonarJugador = seleccionarYClonarJugador;
    window.abrirModalProyeccion = abrirModalProyeccion;
    window.cerrarModalProyeccion = cerrarModalProyeccion;
    window.clonarDesdeModalProyeccion = clonarDesdeModalProyeccion;
    window.iniciarComparacionH2H = iniciarComparacionH2H;
    window.intercambiarJugadoresH2H = intercambiarJugadoresH2H;
    window.ejecutarComparacionH2H = ejecutarComparacionH2H;
    window.__LFV_SCOUTING__ = {
        mapScoutIcon,
        safeAvatarSrc,
        safeCrestSrc,
        FALLBACK_AVATAR_URI,
        FALLBACK_CREST_URI,
    };
})();
