/* ==========================================================================
   Visual ESMS — AUDITORÍA DE RETIRADAS Y BAJADAS (static/retiradas.js)
   Controla navegación rápida, fallback SVG de escudos, filtrado de clubes,
   renderizado paginado desde JSON, semáforo de viabilidad, exportación CSV,
   simulador interactivo de minutos y resaltado normativo.
   ========================================================================== */

(() => {
    'use strict';

    const DEFAULT_CREST_SVG = 'data:image/svg+xml,' + encodeURIComponent(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none">' +
        '<path d="M32 6L52 14V31C52 44.2 43.3 54.4 32 58C20.7 54.4 12 44.2 12 31V14L32 6Z" fill="#f1f5f9" stroke="#cbd5e1" stroke-width="3"/>' +
        '<path d="M32 14L44 19V31C44 39.8 38.7 46.8 32 49.6C25.3 46.8 20 39.8 20 31V19L32 14Z" fill="#e2e8f0"/>' +
        '<circle cx="32" cy="30" r="6" fill="#94a3b8"/>' +
        '</svg>'
    );

    const escapeHtml = (value) => String(value ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');

    const formatInt = (num) => {
        const n = Math.round(Number(num || 0));
        return n.toString().replace(/\B(?=(\d{3})+(?!\d))/g, '.');
    };

    function applyCrestFallback(imgEl) {
        if (!imgEl || imgEl.dataset.fallbackApplied === '1') return;
        imgEl.dataset.fallbackApplied = '1';
        imgEl.src = DEFAULT_CREST_SVG;
    }

    function installGlobalImageFallback() {
        window.addEventListener('error', (event) => {
            const target = event.target;
            if (!target || target.tagName !== 'IMG') return;
            if (!target.closest('.ret-workspace')) return;
            applyCrestFallback(target);
        }, true);
    }

    function showToast(message) {
        const container = document.getElementById('ret-toast-container');
        if (!container) return;
        const toast = document.createElement('div');
        toast.className = 'ret-toast';
        toast.innerHTML = `<i class="fa-solid fa-circle-check"></i><span>${escapeHtml(message)}</span>`;
        container.appendChild(toast);
        setTimeout(() => {
            toast.style.opacity = '0';
            toast.style.transform = 'translateY(8px)';
            setTimeout(() => toast.remove(), 220);
        }, 2800);
    }

    function downloadCsv(filename, headers, rows) {
        const escapeCell = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`;
        const lines = [headers.map(escapeCell).join(',')];
        rows.forEach((row) => lines.push(row.map(escapeCell).join(',')));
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

    function loadBootstrapData() {
        const scriptEl = document.getElementById('retiradas-bootstrap-data');
        if (!scriptEl) return { jugadores: [], ingresosMap: {}, temporada: '' };
        try {
            const parsed = JSON.parse(scriptEl.textContent || '{}');
            const rawPlayers = Array.isArray(parsed.jugadores) ? parsed.jugadores : [];
            const jugadores = rawPlayers.map((j, idx) => ({
                ...j,
                _idx: idx,
                _searchText: `${j.nombre || ''} ${j.equipo || ''}`.toLocaleLowerCase('es')
            }));
            return {
                jugadores,
                ingresosMap: parsed.ingresos_map || {},
                temporada: parsed.temporada || ''
            };
        } catch (err) {
            console.error('Error parsing retiradas bootstrap JSON:', err);
            return { jugadores: [], ingresosMap: {}, temporada: '' };
        }
    }

    function initSeasonForm() {
        const form = document.getElementById('retiradas-season-form');
        const select = document.getElementById('season-select');
        if (form && select) {
            select.addEventListener('change', () => form.submit());
        }
    }

    function initQuickNavigation() {
        const navPills = Array.from(document.querySelectorAll('.ret-nav-pill[href^="#"]'));
        if (!navPills.length) return;

        navPills.forEach((pill) => {
            pill.addEventListener('click', (event) => {
                const targetId = pill.getAttribute('href').slice(1);
                const targetEl = document.getElementById(targetId);
                if (!targetEl) return;
                event.preventDefault();
                navPills.forEach((p) => p.classList.remove('is-active'));
                pill.classList.add('is-active');
                targetEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
            });
        });

        const sections = navPills
            .map((pill) => ({ pill, el: document.getElementById(pill.getAttribute('href').slice(1)) }))
            .filter((entry) => entry.el);

        if ('IntersectionObserver' in window && sections.length) {
            const observer = new IntersectionObserver((entries) => {
                const visible = entries.find((entry) => entry.isIntersecting);
                if (!visible) return;
                const match = sections.find((item) => item.el === visible.target);
                if (!match) return;
                navPills.forEach((p) => p.classList.remove('is-active'));
                match.pill.classList.add('is-active');
            }, { rootMargin: '-20% 0px -65% 0px', threshold: 0.01 });

            sections.forEach((s) => observer.observe(s.el));
        }
    }

    function renderViabilityIcon(tono) {
        if (tono === 'ok') return '<i class="fa-solid fa-circle-check"></i>';
        if (tono === 'salvable' || tono === 'parcial') return '<i class="fa-solid fa-life-ring"></i>';
        if (tono === 'amber') return '<i class="fa-solid fa-shield-halved"></i>';
        if (tono === 'critical') return '<i class="fa-solid fa-circle-xmark"></i>';
        return '<i class="fa-solid fa-minus"></i>';
    }

    function renderRowHtml(j, activeSimIdx) {
        const isSeniorAlert = (j.posicion === 'GK' && j.edad >= 38) || (j.posicion !== 'GK' && j.edad >= 36);
        const crestUrl = `/static/escudos/${encodeURIComponent(j.equipo_id || '')}.png`;
        const playerUrl = `/jugador/${encodeURIComponent(j.nombre_raw || '')}`;
        const clubUrl = `/equipo/${encodeURIComponent(j.equipo_id || '')}`;
        const divLabel = j.division === 1 ? '1.ª División' : '2.ª División';
        const hasReq = j.minutos_requeridos !== null && j.minutos_requeridos !== undefined;
        const pct = Number(j.porcentaje_cumplido || 0);
        const fillTone = pct < 75 ? 'critical' : (pct < 100 ? 'low' : '');

        const skillPills = ['ST', 'TK', 'PS', 'SH'].map((sk) => {
            const val = Number(j[sk.toLowerCase()] ?? 0);
            const cls = j.habilidad === sk ? 'skill-mini-pill is-primary' : 'skill-mini-pill';
            return `<span class="${cls}">${sk} ${val}</span>`;
        }).join('');

        let minutesColHtml = '';
        if (hasReq) {
            const cupHtml = j.minutos_copas > 0
                ? `<span class="comp-min-badge cup" title="${Number(j.pj_copas || 0)} partidos en Copas"><i class="fa-solid fa-trophy"></i> Copas: ${Number(j.minutos_copas)}' (${Number(j.pj_copas || 0)}PJ)</span>`
                : '';
            const deficitHtml = j.minutos_pendientes > 0
                ? `<div class="club-sub-link sub-note-orange">Faltan ${formatInt(j.minutos_pendientes)}m (${Number(j.partidos_90_para_100 || 0)} PJ a 90')</div>`
                : '';
            const prorrateoHtml = j.mercado_prorrateado
                ? `<div class="club-sub-link sub-note-sky">Prorrateado desde J${Number(j.ronda_mercado || 0)}</div>`
                : '';
            minutesColHtml = `
                <strong class="mono-strong">${formatInt(j.minutos_jugados)}</strong>
                <span class="mono-muted">/ ${formatInt(j.minutos_requeridos)} min</span>
                <div class="minutes-comp-split">
                    <span class="comp-min-badge" title="${Number(j.pj_liga || 0)} partidos en Liga"><i class="fa-regular fa-futbol"></i> Liga: ${Number(j.minutos_liga || 0)}' (${Number(j.pj_liga || 0)}PJ)</span>
                    ${cupHtml}
                </div>
                ${deficitHtml}
                ${prorrateoHtml}
            `;
        } else {
            const cupExHtml = j.minutos_copas > 0
                ? `<span class="comp-min-badge cup"><i class="fa-solid fa-trophy"></i> Copas: ${Number(j.minutos_copas)}'</span>`
                : '';
            minutesColHtml = `
                <strong class="mono-strong">${formatInt(j.minutos_jugados)} min</strong>
                <div class="minutes-comp-split">
                    <span class="comp-min-badge"><i class="fa-regular fa-futbol"></i> Liga: ${Number(j.minutos_liga || 0)}'</span>
                    ${cupExHtml}
                </div>
                <div class="club-sub-link">Exento de mínimo</div>
            `;
        }

        let complianceColHtml = '<span class="tag tag-neutral">No aplica</span>';
        if (hasReq) {
            let rescueHtml = '';
            if (j.pierde_media && j.minutos_para_salvar_media > 0) {
                rescueHtml = `<div class="club-sub-link sub-note-amber"><i class="fa-solid fa-crosshairs"></i> Salva el ${Number(j.media_actual)} ${escapeHtml(j.habilidad)} en ${Number(j.umbral_salvar_media)}m (+${Number(j.minutos_para_salvar_media)}m)</div>`;
            } else if (pct < 75 && j.minutos_para_75 > 0) {
                rescueHtml = `<div class="club-sub-link sub-note-muted-gap">A ${Number(j.minutos_para_75)}m (${Number(j.partidos_90_para_75)} PJ) del 75%</div>`;
            }
            complianceColHtml = `
                <div class="progress-label">
                    <span>${pct}%</span>
                    <span title="Umbral del 75% donde empieza la reducción proporcional">75%: ${Number(j.umbral_75 || 0)}m</span>
                </div>
                <div class="progress-track" title="La marca vertical señala el corte del 75% (${Number(j.umbral_75 || 0)} min)">
                    <span class="progress-marker-75"></span>
                    <div class="progress-fill ${fillTone}" style="width:${Math.min(pct, 100)}%"></div>
                </div>
                ${rescueHtml}
            `;
        }

        let impactTagHtml = `<span class="club-sub-link">Exp: ${Number(j.progreso_actual || 0)} pts Ab intactos</span>`;
        if (j.pierde_media) {
            impactTagHtml = `<span class="skill-impact-tag loses"><i class="fa-solid fa-triangle-exclamation"></i> Pierde -${Number(j.caida_media)} ${escapeHtml(j.habilidad)} (${Number(j.progreso_actual)}&rarr;${Number(j.progreso_proyectado)} Ab)</span>`;
        } else if (j.bajada_puntos > 0) {
            impactTagHtml = `<span class="skill-impact-tag keeps"><i class="fa-solid fa-shield"></i> Mantiene ${Number(j.media_actual)} ${escapeHtml(j.habilidad)} (${Number(j.progreso_actual)}&rarr;${Number(j.progreso_proyectado)} Ab)</span>`;
        }

        const penaltyColHtml = j.bajada_puntos
            ? `<strong class="ab-penalty-strong">-${Number(j.bajada_puntos)} pts</strong><div class="club-sub-link">Base máx: -${Number(j.bajada_base || 0)} pts</div>`
            : '<span class="ab-penalty-zero">0 pts</span>';

        let estadoColHtml = '<span class="tag tag-ok"><i class="fa-solid fa-check"></i> Al día</span>';
        if (j.estado === 'jubilacion') {
            estadoColHtml = `
                <span class="tag tag-retire"><i class="fa-solid fa-person-cane"></i> Jubilación</span>
                <div class="club-sub-link sub-note-crimson">
                    ${escapeHtml(j.motivo_jubilacion)}
                    ${j.jubilacion_evitable ? '<strong>(Evitable)</strong>' : ''}
                </div>
            `;
        } else if (j.estado === 'bajada') {
            estadoColHtml = `<span class="tag tag-drop"><i class="fa-solid fa-arrow-trend-down"></i> ${j.pierde_media ? 'Pierde Media' : 'Bajada Ab'}</span>`;
        } else if (j.estado === 'minimo_pendiente') {
            estadoColHtml = `<span class="tag tag-neutral">Mínimo pendiente</span><div class="club-sub-link">Sin penalización a esta edad</div>`;
        } else if (j.estado === 'sin_normativa') {
            estadoColHtml = `<span class="tag tag-neutral">Exento (2.ª Div)</span>`;
        }

        let payoutColHtml = '<span class="muted-dash">—</span>';
        if (j.estado === 'jubilacion') {
            const lossHtml = j.perdida_ingreso_jubilacion > 0
                ? `<div><span class="money-loss-tag" title="Sin la caída de media recibiría ${Number(j.ingreso_sin_bajada || 0).toFixed(1)} M€"><i class="fa-solid fa-arrow-trend-down"></i> -${Number(j.perdida_ingreso_jubilacion).toFixed(1)} M€ por bajada</span></div>`
                : '';
            payoutColHtml = `<span class="money-pill"><i class="fa-solid fa-coins"></i> +${Number(j.ingreso_millones || 0).toFixed(1)} M€</span>${lossHtml}`;
        }

        const simClass = j._idx === activeSimIdx ? 'is-simulating' : '';

        return `
            <tr class="${simClass}" data-player-idx="${j._idx}">
                <td>
                    <div class="player-cell">
                        <img class="player-club-crest" src="${crestUrl}" alt="" loading="lazy">
                        <div>
                            <a href="${playerUrl}" class="player-name-link">${escapeHtml(j.nombre)}</a>
                            <a href="${clubUrl}" class="club-sub-link">${escapeHtml(j.equipo)} · ${divLabel}</a>
                        </div>
                    </div>
                </td>
                <td>
                    <span class="age-pill ${isSeniorAlert ? 'senior-alert' : ''}">${Number(j.edad)} años</span>
                </td>
                <td>
                    <div>
                        <span class="pos-badge pos-${escapeHtml(j.posicion)}">${escapeHtml(j.posicion)}</span>
                    </div>
                    <div class="skills-quad-strip" title="Medias actuales ST / TK / PS / SH (resaltada la habilidad principal)">
                        ${skillPills}
                    </div>
                </td>
                <td>${minutesColHtml}</td>
                <td class="progress-cell">${complianceColHtml}</td>
                <td>
                    <span class="viability-pill ${escapeHtml(j.viabilidad_tono)}">
                        ${renderViabilityIcon(j.viabilidad_tono)}
                        ${escapeHtml(j.viabilidad_label)}
                    </span>
                    <div class="club-sub-link">${escapeHtml(j.viabilidad_sub)}</div>
                    <button type="button" class="btn-sim-row" data-sim-idx="${j._idx}" title="Cargar a ${escapeHtml(j.nombre)} en el Simulador Interactivo de Minutos">
                        <i class="fa-solid fa-sliders"></i> Simular minutos
                    </button>
                </td>
                <td>
                    <div class="skill-transition-box ${j.pierde_media ? 'loses-point' : ''}">
                        <span>${Number(j.media_actual)} ${escapeHtml(j.habilidad)}</span>
                        <i class="fa-solid fa-arrow-right"></i>
                        <strong>${Number(j.media_proyectada)} ${escapeHtml(j.habilidad)}</strong>
                    </div>
                    <div>${impactTagHtml}</div>
                </td>
                <td>${penaltyColHtml}</td>
                <td>${estadoColHtml}</td>
                <td>${payoutColHtml}</td>
            </tr>
        `;
    }

    document.addEventListener('DOMContentLoaded', () => {
        installGlobalImageFallback();
        initSeasonForm();
        initQuickNavigation();

        const { jugadores, ingresosMap, temporada } = loadBootstrapData();
        const totalVeteranos = jugadores.length;

        const tbody = document.getElementById('filasJugadores');
        const busqueda = document.getElementById('busqueda');
        const filtroClub = document.getElementById('filtroClub');
        const filtroEstado = document.getElementById('filtroEstado');
        const filtroDivision = document.getElementById('filtroDivision');
        const ordenarPor = document.getElementById('ordenarPor');
        const pageSizeSelect = document.getElementById('page-size-select');
        const btnResetFilters = document.getElementById('ret-reset-filters');
        const btnExportCsv = document.getElementById('ret-export-csv');
        const quickTabButtons = Array.from(document.querySelectorAll('#player-quick-tabs .pill-tab'));
        const sortableHeaders = Array.from(document.querySelectorAll('th.sortable[data-sort-key]'));
        const visibleCountBadge = document.getElementById('visible-players-count');
        const clubCards = Array.from(document.querySelectorAll('#clubs-impact-grid .club-impact-card'));
        const clubFilterTabs = Array.from(document.querySelectorAll('#club-impact-tabs [data-club-filter]'));
        const clubsEmptyState = document.getElementById('clubs-empty-state');
        const btnClubsReset = document.getElementById('btn-clubs-reset');
        const viabilityCards = Array.from(document.querySelectorAll('#viability-semaphore-ribbon .viability-card'));
        const activeClubBanner = document.getElementById('active-club-filter-banner');
        const activeClubNameEl = document.getElementById('active-club-filter-name');
        const btnClearClub = document.getElementById('btn-clear-club-filter');
        const tableEmptyState = document.getElementById('table-empty-state');
        const btnTableEmptyReset = document.getElementById('btn-table-empty-reset');
        const paginationBar = document.getElementById('table-pagination-bar');
        const paginationInfo = document.getElementById('pagination-info');
        const paginationControls = document.getElementById('pagination-controls');

        let currentQuickTab = 'all';
        let currentPage = 1;
        let itemsPerPage = 10;
        let lastFilteredPlayers = jugadores.slice();

        // Elementos del simulador
        const simPlayerSelect = document.getElementById('simPlayerSelect');
        const simPlayerCrest = document.getElementById('simPlayerCrest');
        const simPlayerTitle = document.getElementById('simPlayerTitle');
        const simPlayerMeta = document.getElementById('simPlayerMeta');
        const simPlayerSkills = document.getElementById('simPlayerSkills');
        const simExtraMinutesRange = document.getElementById('simExtraMinutesRange');
        const simExtraMinutesLabel = document.getElementById('simExtraMinutesLabel');
        const simExtraMatchesLabel = document.getElementById('simExtraMatchesLabel');
        const simMinutesComparison = document.getElementById('simMinutesComparison');
        const simProgressBar = document.getElementById('simProgressBar');
        const simMinutesSub = document.getElementById('simMinutesSub');
        const simDropComparison = document.getElementById('simDropComparison');
        const simDropSub = document.getElementById('simDropSub');
        const simMediaComparison = document.getElementById('simMediaComparison');
        const simMediaSub = document.getElementById('simMediaSub');
        const simPayoutComparison = document.getElementById('simPayoutComparison');
        const simPayoutSub = document.getElementById('simPayoutSub');
        const simVerdictBanner = document.getElementById('simVerdictBanner');
        const simVerdictText = document.getElementById('simVerdictText');
        const simPresetButtons = Array.from(document.querySelectorAll('#simPresetsContainer .sim-preset-btn'));
        const btnPreset75 = document.getElementById('btnPreset75');
        const btnPresetSaveMedia = document.getElementById('btnPresetSaveMedia');
        const btnPreset100 = document.getElementById('btnPreset100');
        const btnPresetMaxLiga = document.getElementById('btnPresetMaxLiga');

        function getActiveSimIdx() {
            if (!simPlayerSelect || !jugadores.length) return -1;
            const val = parseInt(simPlayerSelect.value || '0', 10);
            return Number.isNaN(val) ? -1 : val;
        }

        function syncTableSimHighlight() {
            if (!tbody) return;
            const activeSimIdx = getActiveSimIdx();
            tbody.querySelectorAll('tr[data-player-idx]').forEach((tr) => {
                const idx = parseInt(tr.getAttribute('data-player-idx') || '-1', 10);
                tr.classList.toggle('is-simulating', idx === activeSimIdx);
            });
        }

        function hydrateSimPlayerSelect() {
            if (!simPlayerSelect) return;
            simPlayerSelect.innerHTML = '';
            if (!jugadores.length) {
                const emptyOpt = document.createElement('option');
                emptyOpt.value = '';
                emptyOpt.textContent = 'Sin veteranos disponibles';
                simPlayerSelect.appendChild(emptyOpt);
                simPlayerSelect.disabled = true;
                if (simExtraMinutesRange) simExtraMinutesRange.disabled = true;
                return;
            }
            const frag = document.createDocumentFragment();
            jugadores.forEach((j, idx) => {
                const opt = document.createElement('option');
                opt.value = String(idx);
                opt.textContent = `${j.nombre} (${j.equipo} · ${j.edad} años · ${j.posicion} ${j.media_actual} ${j.habilidad}) — ${j.minutos_jugados}/${j.minutos_requeridos || 0} min`;
                frag.appendChild(opt);
            });
            simPlayerSelect.appendChild(frag);
            const firstInterestingIdx = jugadores.findIndex((j) => j.pierde_media || j.bajada_puntos > 0);
            if (firstInterestingIdx >= 0) {
                simPlayerSelect.value = String(firstInterestingIdx);
            }
        }

        function coincideQuickTab(j) {
            if (!currentQuickTab || currentQuickTab === 'all') return true;
            const viab = j.viabilidad_codigo || '';
            if (currentQuickTab === 'pierde_media') return Boolean(j.pierde_media);
            if (currentQuickTab === 'salvables') return viab === 'salvable_100' || viab === 'salvable_parcial';
            if (currentQuickTab === 'jubilacion') return j.estado === 'jubilacion';
            if (currentQuickTab === 'gk') return j.posicion === 'GK';
            if (currentQuickTab === 'field') return j.posicion !== 'GK';
            return true;
        }

        function coincideEstado(j, estadoVal) {
            if (!estadoVal) return true;
            const viab = j.viabilidad_codigo || '';
            if (estadoVal === 'pierde_media') return Boolean(j.pierde_media);
            if (estadoVal === 'salvables') return viab === 'salvable_100' || viab === 'salvable_parcial';
            if (estadoVal === 'zona_75') return viab === 'zona_75';
            if (estadoVal === 'inevitables') return viab === 'inevitable';
            if (estadoVal === 'al_dia') return j.estado === 'al_dia' || j.estado === 'sin_normativa';
            return j.estado === estadoVal;
        }

        function comparePlayers(criterio) {
            return (a, b) => {
                if (criterio === 'deficit_desc') {
                    return ((b.minutos_pendientes || 0) - (a.minutos_pendientes || 0)) || (a._idx - b._idx);
                }
                if (criterio === 'bajada_desc') {
                    return ((b.bajada_puntos || 0) - (a.bajada_puntos || 0)) || (a._idx - b._idx);
                }
                if (criterio === 'caida_desc') {
                    return ((b.caida_media || 0) - (a.caida_media || 0)) ||
                        ((b.bajada_puntos || 0) - (a.bajada_puntos || 0)) || (a._idx - b._idx);
                }
                if (criterio === 'cumplimiento_asc') {
                    return ((a.porcentaje_cumplido || 0) - (b.porcentaje_cumplido || 0)) || (a._idx - b._idx);
                }
                if (criterio === 'minutos_desc') {
                    return ((b.minutos_jugados || 0) - (a.minutos_jugados || 0)) || (a._idx - b._idx);
                }
                if (criterio === 'edad_desc') {
                    return ((b.edad || 0) - (a.edad || 0)) || (a._idx - b._idx);
                }
                if (criterio === 'ingreso_desc') {
                    return ((b.ingreso_millones || 0) - (a.ingreso_millones || 0)) || (a._idx - b._idx);
                }
                return a._idx - b._idx;
            };
        }

        function actualizarBannerYSemaforo(visibles, startIdx, endIdx) {
            const clubId = filtroClub ? filtroClub.value : '';
            const estadoVal = filtroEstado ? filtroEstado.value : '';

            clubCards.forEach((c) => {
                c.classList.toggle('is-selected', c.getAttribute('data-club-id') === clubId && clubId !== '');
            });
            viabilityCards.forEach((vc) => {
                const isActive = vc.getAttribute('data-viability-filter') === estadoVal && estadoVal !== '';
                vc.classList.toggle('is-active', isActive);
                vc.setAttribute('aria-pressed', isActive ? 'true' : 'false');
            });

            if (activeClubBanner && activeClubNameEl) {
                if (clubId) {
                    const selectedOption = filtroClub.options[filtroClub.selectedIndex];
                    activeClubNameEl.textContent = selectedOption ? selectedOption.textContent : clubId.toUpperCase();
                    activeClubBanner.classList.add('is-visible');
                } else {
                    activeClubBanner.classList.remove('is-visible');
                }
            }

            if (visibleCountBadge) {
                if (visibles === 0) {
                    visibleCountBadge.innerHTML = `Mostrando <strong>0</strong> de ${totalVeteranos} veteranos`;
                } else {
                    visibleCountBadge.innerHTML = `Mostrando <strong>${startIdx}–${endIdx}</strong> de <strong>${visibles}</strong> veteranos`;
                }
            }
        }

        function renderizarControlesPaginacion(totalCoincidentes, totalPaginas, perPage) {
            if (!paginationBar || !paginationInfo || !paginationControls) return;
            if (totalCoincidentes === 0) {
                paginationInfo.innerHTML = 'Sin resultados que coincidan con los filtros seleccionados';
                paginationControls.innerHTML = '';
                return;
            }
            const startItem = (currentPage - 1) * perPage + 1;
            const endItem = Math.min(totalCoincidentes, currentPage * perPage);
            paginationInfo.innerHTML = `Mostrando <strong>${startItem}–${endItem}</strong> de <strong>${totalCoincidentes}</strong> veteranos · Página <strong>${currentPage}</strong> de <strong>${totalPaginas}</strong>`;

            if (totalPaginas <= 1) {
                paginationControls.innerHTML = '';
                return;
            }

            let html = `<button type="button" class="page-btn" data-page="${currentPage - 1}" ${currentPage === 1 ? 'disabled' : ''}><i class="fa-solid fa-chevron-left"></i> Anterior</button>`;
            const pages = [];
            for (let p = 1; p <= totalPaginas; p++) {
                if (p === 1 || p === totalPaginas || (p >= currentPage - 1 && p <= currentPage + 1)) {
                    pages.push(p);
                } else if (pages[pages.length - 1] !== '...') {
                    pages.push('...');
                }
            }

            pages.forEach((p) => {
                if (p === '...') {
                    html += '<span class="page-ellipsis">…</span>';
                } else {
                    html += `<button type="button" class="page-btn ${p === currentPage ? 'active' : ''}" data-page="${p}">${p}</button>`;
                }
            });

            html += `<button type="button" class="page-btn" data-page="${currentPage + 1}" ${currentPage === totalPaginas ? 'disabled' : ''}>Siguiente <i class="fa-solid fa-chevron-right"></i></button>`;
            paginationControls.innerHTML = html;
        }

        function aplicarPaginacionYOrden(resetPage = true) {
            if (resetPage) currentPage = 1;

            const texto = (busqueda ? busqueda.value : '').trim().toLocaleLowerCase('es');
            const clubVal = filtroClub ? filtroClub.value : '';
            const estadoVal = filtroEstado ? filtroEstado.value : '';
            const divVal = filtroDivision ? filtroDivision.value : '';
            const criterio = (ordenarPor ? ordenarPor.value : 'urgencia') || 'urgencia';

            sortableHeaders.forEach((th) => {
                const key = th.getAttribute('data-sort-key');
                const isMatch = key === criterio;
                th.classList.toggle('is-sorted', isMatch);
                th.setAttribute('aria-sort', isMatch ? (key === 'cumplimiento_asc' ? 'ascending' : 'descending') : 'none');
            });

            const coincidentes = jugadores.filter((j) => {
                if (texto && !j._searchText.includes(texto)) return false;
                if (clubVal && j.equipo_id !== clubVal) return false;
                if (divVal && String(j.division) !== divVal) return false;
                if (!coincideEstado(j, estadoVal)) return false;
                if (!coincideQuickTab(j)) return false;
                return true;
            });

            coincidentes.sort(comparePlayers(criterio));
            lastFilteredPlayers = coincidentes;

            const totalCoincidentes = coincidentes.length;
            const effectivePerPage = itemsPerPage <= 0 ? Math.max(1, totalCoincidentes) : itemsPerPage;
            const totalPaginas = Math.max(1, Math.ceil(totalCoincidentes / effectivePerPage));
            if (currentPage > totalPaginas) currentPage = totalPaginas;

            const startOffset = (currentPage - 1) * effectivePerPage;
            const endOffset = startOffset + effectivePerPage;
            const pageItems = coincidentes.slice(startOffset, endOffset);

            if (tbody) {
                const activeSimIdx = getActiveSimIdx();
                tbody.innerHTML = pageItems.map((j) => renderRowHtml(j, activeSimIdx)).join('');
            }
            if (tableEmptyState) {
                tableEmptyState.hidden = totalCoincidentes > 0;
            }

            const startHuman = totalCoincidentes > 0 ? startOffset + 1 : 0;
            const endHuman = Math.min(totalCoincidentes, endOffset);
            actualizarBannerYSemaforo(totalCoincidentes, startHuman, endHuman);
            renderizarControlesPaginacion(totalCoincidentes, totalPaginas, effectivePerPage);
        }

        function filtrarFilas() {
            aplicarPaginacionYOrden(true);
        }

        function resetAllTableFilters(announce = true) {
            if (busqueda) busqueda.value = '';
            if (filtroClub) filtroClub.value = '';
            if (filtroEstado) filtroEstado.value = '';
            if (filtroDivision) filtroDivision.value = '';
            if (ordenarPor) ordenarPor.value = 'urgencia';
            currentQuickTab = 'all';
            quickTabButtons.forEach((b) => {
                const isAll = b.getAttribute('data-quick-tab') === 'all';
                b.classList.toggle('active', isAll);
                b.setAttribute('aria-pressed', isAll ? 'true' : 'false');
            });
            aplicarPaginacionYOrden(true);
            if (announce) showToast('Filtros de la tabla restablecidos');
        }

        function filterClubsByTab(targetTab) {
            clubFilterTabs.forEach((btn) => {
                const active = btn.getAttribute('data-club-filter') === targetTab;
                btn.classList.toggle('active', active);
                btn.setAttribute('aria-pressed', active ? 'true' : 'false');
            });
            let visibleCount = 0;
            clubCards.forEach((card) => {
                const div = card.getAttribute('data-division');
                const hasInc = card.getAttribute('data-has-income') === '1';
                const hasLoss = card.getAttribute('data-has-loss') === '1';
                let show = true;
                if (targetTab === 'income') show = hasInc;
                else if (targetTab === 'loss') show = hasLoss;
                else if (targetTab === 'div1') show = div === '1';
                else if (targetTab === 'div2') show = div === '2';
                card.classList.toggle('is-hidden', !show);
                if (show) visibleCount += 1;
            });
            if (clubsEmptyState) {
                clubsEmptyState.hidden = visibleCount > 0;
            }
        }

        // Eventos tabla & filtros
        if (busqueda) busqueda.addEventListener('input', filtrarFilas);
        if (filtroClub) filtroClub.addEventListener('change', filtrarFilas);
        if (filtroEstado) filtroEstado.addEventListener('change', filtrarFilas);
        if (filtroDivision) filtroDivision.addEventListener('change', filtrarFilas);
        if (ordenarPor) ordenarPor.addEventListener('change', () => aplicarPaginacionYOrden(true));

        if (pageSizeSelect) {
            pageSizeSelect.addEventListener('change', () => {
                const val = pageSizeSelect.value;
                itemsPerPage = val === 'all' ? 0 : (parseInt(val, 10) || 10);
                aplicarPaginacionYOrden(true);
            });
        }

        if (btnResetFilters) btnResetFilters.addEventListener('click', () => resetAllTableFilters(true));
        if (btnTableEmptyReset) btnTableEmptyReset.addEventListener('click', () => resetAllTableFilters(false));

        if (btnExportCsv) {
            btnExportCsv.addEventListener('click', () => {
                if (!lastFilteredPlayers.length) {
                    showToast('No hay veteranos filtrados para exportar');
                    return;
                }
                const headers = [
                    'Jugador', 'Club', 'Division', 'Edad', 'Posicion', 'HabPrincipal',
                    'ST', 'TK', 'PS', 'SH', 'MinutosJugados', 'MinutosLiga', 'MinutosCopas',
                    'MinutosRequeridos', 'CumplimientoPct', 'Viabilidad', 'MediaActual',
                    'MediaProyectada', 'PenalizacionAb', 'BaseMaxAb', 'Estado', 'IndemnizacionMEUR'
                ];
                const rows = lastFilteredPlayers.map((j) => [
                    j.nombre,
                    j.equipo,
                    j.division,
                    j.edad,
                    j.posicion,
                    j.habilidad,
                    j.st,
                    j.tk,
                    j.ps,
                    j.sh,
                    j.minutos_jugados,
                    j.minutos_liga,
                    j.minutos_copas,
                    j.minutos_requeridos ?? '',
                    j.porcentaje_cumplido ?? '',
                    j.viabilidad_label,
                    j.media_actual,
                    j.media_proyectada,
                    j.bajada_puntos,
                    j.bajada_base,
                    j.estado,
                    j.estado === 'jubilacion' ? Number(j.ingreso_millones || 0).toFixed(1) : '0.0'
                ]);
                const safeSlug = String(temporada || 'actual').replace(/[^a-zA-Z0-9_-]/g, '_');
                downloadCsv(`retiradas_veteranos_${safeSlug}.csv`, headers, rows);
                showToast(`CSV exportado (${rows.length} veteranos)`);
            });
        }

        if (paginationControls) {
            paginationControls.addEventListener('click', (event) => {
                const btn = event.target.closest('.page-btn[data-page]');
                if (!btn || btn.disabled) return;
                const targetPage = parseInt(btn.getAttribute('data-page') || '1', 10);
                if (targetPage >= 1 && targetPage !== currentPage) {
                    currentPage = targetPage;
                    aplicarPaginacionYOrden(false);
                }
            });
        }

        quickTabButtons.forEach((btn) => {
            btn.addEventListener('click', () => {
                quickTabButtons.forEach((b) => {
                    b.classList.remove('active');
                    b.setAttribute('aria-pressed', 'false');
                });
                btn.classList.add('active');
                btn.setAttribute('aria-pressed', 'true');
                currentQuickTab = btn.getAttribute('data-quick-tab') || 'all';
                filtrarFilas();
            });
        });

        sortableHeaders.forEach((th) => {
            th.addEventListener('click', () => {
                if (!ordenarPor) return;
                const key = th.getAttribute('data-sort-key') || 'urgencia';
                ordenarPor.value = (ordenarPor.value === key) ? 'urgencia' : key;
                aplicarPaginacionYOrden(true);
            });
        });

        viabilityCards.forEach((vc) => {
            vc.addEventListener('click', () => {
                if (!filtroEstado) return;
                const targetVal = vc.getAttribute('data-viability-filter') || '';
                filtroEstado.value = (filtroEstado.value === targetVal) ? '' : targetVal;
                filtrarFilas();
            });
        });

        if (btnClearClub && filtroClub) {
            btnClearClub.addEventListener('click', () => {
                filtroClub.value = '';
                filtrarFilas();
            });
        }

        // Club grid delegation
        const clubsGrid = document.getElementById('clubs-impact-grid');
        if (clubsGrid && filtroClub) {
            clubsGrid.addEventListener('click', (event) => {
                if (event.target.closest('.club-card-roster-link')) return;
                const card = event.target.closest('.club-impact-card[data-club-id]');
                if (!card) return;
                const cId = card.getAttribute('data-club-id') || '';
                filtroClub.value = (filtroClub.value === cId) ? '' : cId;
                filtrarFilas();
                const tablePanel = document.getElementById('veterans-table-panel');
                if (tablePanel && filtroClub.value) {
                    tablePanel.scrollIntoView({ behavior: 'smooth', block: 'start' });
                }
            });
        }

        clubFilterTabs.forEach((btn) => {
            btn.addEventListener('click', () => {
                filterClubsByTab(btn.getAttribute('data-club-filter') || 'all');
            });
        });
        if (btnClubsReset) {
            btnClubsReset.addEventListener('click', () => filterClubsByTab('all'));
        }

        // =========================================================================
        // SIMULADOR INTERACTIVO DE MINUTOS Y CUADRO NORMATIVO OFICIAL
        // =========================================================================
        function calcularEscenario(j, extraMin) {
            const minTotales = j.minutos_jugados + extraMin;
            const req = j.minutos_requeridos;
            const bajBase = j.bajada_base || 0;
            const pct = req ? Math.min(100.0, (minTotales / req) * 100.0) : 100.0;
            let bajadaSim = 0;
            if (req && bajBase && minTotales < req) {
                const deficit = 1.0 - (minTotales / req);
                const prop = pct < 75.0 ? 1.0 : deficit;
                bajadaSim = Math.floor(bajBase * prop + 0.5);
            }
            let mediaSim = j.media_actual;
            let progSim = j.progreso_actual - bajadaSim;
            while (progSim < 0 && mediaSim > 1) {
                mediaSim -= 1;
                progSim += 1000;
            }
            progSim = Math.max(0, progSim);

            const edadJub = j.edad_jubilacion || (j.posicion === 'GK' ? 38 : 36);
            const jubEdad = j.edad >= edadJub;
            const jubMedia = mediaSim <= 5;
            const jubiladoSim = jubEdad || jubMedia;
            const tarifaKey = String(Math.min(14, Math.max(5, mediaSim)));
            const ingresoSim = jubiladoSim ? (ingresosMap[tarifaKey] || 0) : 0;

            return {
                minTotales,
                pct: Math.round(pct * 10) / 10,
                bajadaSim,
                mediaSim,
                progSim,
                jubiladoSim,
                jubEdad,
                jubMedia,
                ingresoSim
            };
        }

        function resolvePresetTargetValue(btn, j) {
            const fixedPreset = btn.getAttribute('data-sim-preset');
            const targetType = btn.getAttribute('data-sim-target');
            if (fixedPreset !== null) return parseInt(fixedPreset, 10) || 0;
            if (targetType === '75') return j.minutos_para_75 || 0;
            if (targetType === 'save_media') return j.minutos_para_salvar_media || 0;
            if (targetType === '100') return j.minutos_pendientes || 0;
            if (targetType === 'max_liga') return j.minutos_max_liga_restantes || 0;
            return 0;
        }

        function actualizarSimulador() {
            if (!simPlayerSelect || !jugadores.length) return;
            const idx = parseInt(simPlayerSelect.value || '0', 10);
            const j = jugadores[idx] || jugadores[0];
            if (!j) return;

            const extraMin = parseInt(simExtraMinutesRange ? simExtraMinutesRange.value : '0', 10) || 0;
            const esc = calcularEscenario(j, extraMin);

            syncTableSimHighlight();

            document.querySelectorAll('#rulesTabAges tr[data-rule-age]').forEach((tr) => {
                tr.classList.toggle('is-highlighted-rule', parseInt(tr.getAttribute('data-rule-age') || '0', 10) === j.edad);
            });
            document.querySelectorAll('#rulesTabPayouts tr[data-rule-media]').forEach((tr) => {
                tr.classList.toggle('is-highlighted-rule', parseInt(tr.getAttribute('data-rule-media') || '0', 10) === esc.mediaSim);
            });

            if (simPlayerCrest) {
                delete simPlayerCrest.dataset.fallbackApplied;
                simPlayerCrest.src = `/static/escudos/${encodeURIComponent(j.equipo_id || '')}.png`;
            }
            if (simPlayerTitle) {
                simPlayerTitle.textContent = `${j.nombre} (${j.edad} años · ${j.posicion})`;
            }
            if (simPlayerMeta) {
                const divTxt = j.division === 1 ? '1.ª División' : '2.ª División';
                simPlayerMeta.textContent = `${j.equipo} · ${divTxt} · Hab. Principal: ${j.media_actual} ${j.habilidad} (${j.progreso_actual} ${j.contador_label || 'Ab'})`;
            }
            if (simPlayerSkills) {
                simPlayerSkills.innerHTML = ['ST', 'TK', 'PS', 'SH'].map((sk) => {
                    const val = Number(j[sk.toLowerCase()] ?? 0);
                    const isP = j.habilidad === sk ? 'is-primary' : '';
                    return `<span class="skill-mini-pill ${isP}">${sk} ${val}</span>`;
                }).join('');
            }

            if (btnPreset75) {
                btnPreset75.innerHTML = `<i class="fa-solid fa-bullseye"></i> Corte 75% (+${Number(j.minutos_para_75 || 0)}')`;
            }
            if (btnPresetSaveMedia) {
                btnPresetSaveMedia.innerHTML = `<i class="fa-solid fa-shield-halved"></i> Salvar Media (+${Number(j.minutos_para_salvar_media || 0)}')`;
            }
            if (btnPreset100) {
                btnPreset100.innerHTML = `<i class="fa-solid fa-check"></i> 100% Cuota (+${Number(j.minutos_pendientes || 0)}')`;
            }
            if (btnPresetMaxLiga) {
                btnPresetMaxLiga.innerHTML = `<i class="fa-regular fa-futbol"></i> Máx. Liga (+${Number(j.minutos_max_liga_restantes || 0)}')`;
            }

            simPresetButtons.forEach((btn) => {
                btn.classList.toggle('is-active', resolvePresetTargetValue(btn, j) === extraMin);
            });

            if (simExtraMinutesLabel) simExtraMinutesLabel.textContent = `+${extraMin} min`;
            if (simExtraMatchesLabel) simExtraMatchesLabel.textContent = `${(extraMin / 90).toFixed(1)} PJ a 90'`;

            if (simMinutesComparison) {
                const reqTxt = j.minutos_requeridos ? `${j.minutos_requeridos} min` : 'Exento';
                if (extraMin > 0) {
                    simMinutesComparison.innerHTML = `<span class="sim-metric-old">${j.minutos_jugados}' (${j.porcentaje_cumplido}%)</span> &rarr; <span>${esc.minTotales}' / ${reqTxt} (${esc.pct}%)</span>`;
                } else {
                    simMinutesComparison.innerHTML = `<span>${j.minutos_jugados}' / ${reqTxt} (${j.porcentaje_cumplido}%)</span>`;
                }
            }
            if (simProgressBar) {
                simProgressBar.style.width = `${Math.min(100, esc.pct)}%`;
                simProgressBar.className = 'progress-fill ' + (esc.pct < 75 ? 'critical' : (esc.pct < 100 ? 'low' : ''));
            }
            if (simMinutesSub) {
                if (!j.minutos_requeridos) {
                    simMinutesSub.textContent = 'Exento de cuota mínima por edad y división.';
                } else if (extraMin > j.minutos_max_liga_restantes) {
                    const extraCopa = extraMin - j.minutos_max_liga_restantes;
                    simMinutesSub.textContent = `Supera el máximo restante en Liga (${j.minutos_max_liga_restantes}'): requiere +${extraCopa}' en Copas.`;
                } else {
                    const faltan100 = Math.max(0, j.minutos_requeridos - esc.minTotales);
                    simMinutesSub.textContent = faltan100 > 0
                        ? `A ${faltan100} min del 100% · Máx. Liga restante: ${j.minutos_max_liga_restantes} min.`
                        : 'Cuota del 100% alcanzada.';
                }
            }

            const ahorroAb = j.bajada_puntos - esc.bajadaSim;
            if (simDropComparison) {
                const toneCls = esc.bajadaSim === 0 ? 'sim-val-ok' : 'sim-val-drop';
                const counterLabel = escapeHtml(j.contador_label || 'Ab');
                if (extraMin > 0 && ahorroAb !== 0) {
                    simDropComparison.innerHTML = `<span class="sim-metric-old">-${j.bajada_puntos} pts</span> &rarr; <span class="${toneCls}">-${esc.bajadaSim} pts ${counterLabel}</span>`;
                } else {
                    simDropComparison.innerHTML = `<span class="${toneCls}">-${esc.bajadaSim} pts ${counterLabel}</span>`;
                }
            }
            if (simDropSub) {
                simDropSub.textContent = ahorroAb > 0
                    ? `Ahorro directo: +${ahorroAb} pts ${j.contador_label || 'Ab'} salvados (base máx: -${j.bajada_base} pts).`
                    : `Castigo base máximo para ${j.edad} años: -${j.bajada_base} pts.`;
            }

            if (simMediaComparison) {
                const hab = escapeHtml(j.habilidad);
                const counterLabel = escapeHtml(j.contador_label || 'Ab');
                if (esc.mediaSim !== j.media_proyectada) {
                    simMediaComparison.innerHTML = `<span class="sim-metric-old">${j.media_proyectada} ${hab} (${j.progreso_proyectado})</span> &rarr; <span class="sim-val-ok">${esc.mediaSim} ${hab} (${esc.progSim} ${counterLabel})</span>`;
                } else {
                    const toneCls = esc.mediaSim < j.media_actual ? 'sim-val-crimson' : 'sim-val-ok';
                    simMediaComparison.innerHTML = `<span class="${toneCls}">${esc.mediaSim} ${hab} (${esc.progSim} ${counterLabel})</span>`;
                }
            }
            if (simMediaSub) {
                if (j.pierde_media && esc.mediaSim === j.media_actual) {
                    simMediaSub.innerHTML = `<i class="fa-solid fa-circle-check sim-val-ok"></i> Rescata el punto entero de media (${Number(j.media_actual)} ${escapeHtml(j.habilidad)}).`;
                } else if (esc.mediaSim < j.media_actual) {
                    simMediaSub.textContent = `Pierde -${j.media_actual - esc.mediaSim} punto(s) de media sobre su ${j.media_actual} ${j.habilidad} actual.`;
                } else {
                    simMediaSub.textContent = `Mantiene intacto su nivel ${j.media_actual} ${j.habilidad}.`;
                }
            }

            if (simPayoutComparison) {
                if (esc.jubiladoSim) {
                    if (esc.ingresoSim !== j.ingreso_millones) {
                        simPayoutComparison.innerHTML = `<span class="sim-metric-old">+${Number(j.ingreso_millones || 0).toFixed(1)} M€</span> &rarr; <span class="sim-val-ok">+${Number(esc.ingresoSim || 0).toFixed(1)} M€ (Jubilación)</span>`;
                    } else {
                        simPayoutComparison.innerHTML = `<span class="sim-val-ok">+${Number(esc.ingresoSim || 0).toFixed(1)} M€ (Jubilación)</span>`;
                    }
                } else {
                    simPayoutComparison.innerHTML = `<span>Continúa en activo (${esc.bajadaSim > 0 ? 'Bajada Ab' : 'Al día'})</span>`;
                }
            }
            if (simPayoutSub) {
                if (esc.jubiladoSim) {
                    const diffM = +(esc.ingresoSim - j.ingreso_millones).toFixed(1);
                    if (diffM > 0) {
                        simPayoutSub.innerHTML = `<i class="fa-solid fa-coins sim-val-ok"></i> El club recupera +${diffM.toFixed(1)} M€ adicionales de indemnización.`;
                    } else {
                        simPayoutSub.textContent = `Indemnización calculada para media final ${esc.mediaSim} (${esc.jubEdad ? 'edad obligatoria' : 'media ≤ 5'}).`;
                    }
                } else if (j.estado === 'jubilacion' && !esc.jubiladoSim) {
                    simPayoutSub.innerHTML = '<i class="fa-solid fa-circle-check sim-val-ok"></i> Evita la jubilación forzosa por media ≤ 5 y sigue en activo.';
                } else {
                    simPayoutSub.textContent = `No alcanza edad de retiro obligatorio (${j.edad}/${j.edad_jubilacion} años).`;
                }
            }

            if (simVerdictBanner && simVerdictText) {
                const nombreSafe = escapeHtml(j.nombre);
                const equipoSafe = escapeHtml(j.equipo);
                const habSafe = escapeHtml(j.habilidad);
                const counterSafe = escapeHtml(j.contador_label || 'Ab');
                simVerdictBanner.className = 'sim-verdict-banner';
                if (j.pierde_media && esc.mediaSim === j.media_actual) {
                    simVerdictBanner.classList.add('tone-ok');
                    const extraMoneyHtml = esc.ingresoSim > j.ingreso_millones
                        ? ` y recupera <strong>+${(esc.ingresoSim - j.ingreso_millones).toFixed(1)} M€</strong> para ${equipoSafe}`
                        : '';
                    simVerdictText.innerHTML = `<strong>Objetivo cumplido:</strong> Con <strong>+${extraMin} min</strong> (${(extraMin / 90).toFixed(1)} PJ), <strong>${nombreSafe}</strong> salva su media de <strong>${j.media_actual} ${habSafe}</strong>${extraMoneyHtml}.`;
                } else if (esc.bajadaSim === 0) {
                    simVerdictBanner.classList.add('tone-ok');
                    simVerdictText.innerHTML = `<strong>Penalización cero:</strong> Con <strong>${esc.minTotales} min</strong> totales, <strong>${nombreSafe}</strong> queda 100% libre de bajada Ab.`;
                } else if (esc.mediaSim < j.media_actual) {
                    simVerdictBanner.classList.add('tone-critical');
                    const faltaSalvar = Math.max(0, (j.umbral_salvar_media || 0) - esc.minTotales);
                    simVerdictText.innerHTML = `<strong>Atención:</strong> Con +${extraMin} min aún pierde <strong>-${j.media_actual - esc.mediaSim} punto de media</strong> (${j.media_actual}&rarr;${esc.mediaSim} ${habSafe}). Necesita <strong>+${faltaSalvar} min más</strong> para conservar el ${j.media_actual} ${habSafe}.`;
                } else {
                    simVerdictBanner.classList.add('tone-warn');
                    simVerdictText.innerHTML = `<strong>Media a salvo:</strong> Sufre <strong>-${esc.bajadaSim} pts ${counterSafe}</strong> pero conserva su nivel <strong>${j.media_actual} ${habSafe}</strong> (${esc.progSim} pts restantes).`;
                }
            }
        }

        hydrateSimPlayerSelect();

        if (simPlayerSelect) {
            simPlayerSelect.addEventListener('change', () => {
                if (simExtraMinutesRange) simExtraMinutesRange.value = '0';
                actualizarSimulador();
            });
        }
        if (simExtraMinutesRange) {
            simExtraMinutesRange.addEventListener('input', actualizarSimulador);
        }

        simPresetButtons.forEach((btn) => {
            btn.addEventListener('click', () => {
                if (!simPlayerSelect || !simExtraMinutesRange) return;
                const idx = parseInt(simPlayerSelect.value || '0', 10);
                const j = jugadores[idx] || jugadores[0];
                if (!j) return;
                const val = resolvePresetTargetValue(btn, j);
                simExtraMinutesRange.max = String(Math.max(1800, val));
                simExtraMinutesRange.value = String(val);
                actualizarSimulador();
            });
        });

        // Delegación para botón "Simular minutos" en las filas de la tabla
        if (tbody) {
            tbody.addEventListener('click', (event) => {
                const btn = event.target.closest('.btn-sim-row[data-sim-idx]');
                if (!btn) return;
                event.stopPropagation();
                const idx = btn.getAttribute('data-sim-idx') || '0';
                if (simPlayerSelect) {
                    simPlayerSelect.value = idx;
                }
                const j = jugadores[parseInt(idx, 10)];
                if (simExtraMinutesRange && j) {
                    const suggested = j.pierde_media && j.minutos_para_salvar_media > 0
                        ? j.minutos_para_salvar_media
                        : (j.minutos_pendientes > 0 ? j.minutos_pendientes : 0);
                    simExtraMinutesRange.max = String(Math.max(1800, suggested));
                    simExtraMinutesRange.value = String(suggested);
                }
                actualizarSimulador();
                const simSection = document.getElementById('simulator-and-rules-section');
                if (simSection) {
                    simSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
                }
            });
        }

        // Pestañas del Cuadro Normativo Oficial
        const ruleTabButtons = Array.from(document.querySelectorAll('#rules-tabs [data-rule-tab]'));
        ruleTabButtons.forEach((btn) => {
            btn.addEventListener('click', () => {
                const tab = btn.getAttribute('data-rule-tab');
                ruleTabButtons.forEach((b) => {
                    const active = b === btn;
                    b.classList.toggle('active', active);
                    b.setAttribute('aria-pressed', active ? 'true' : 'false');
                });
                const tabAges = document.getElementById('rulesTabAges');
                const tabPayouts = document.getElementById('rulesTabPayouts');
                if (tabAges && tabPayouts) {
                    tabAges.classList.toggle('is-hidden', tab !== 'ages');
                    tabPayouts.classList.toggle('is-hidden', tab !== 'payouts');
                }
            });
        });

        aplicarPaginacionYOrden(true);
        actualizarSimulador();
    });
})();
