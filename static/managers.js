/* ==========================================================================
   Visual ESMS — CENTRO DE CONTROL DE MANAGERS (static/managers.js)
   Controla Top 10 Studio, Tabla contextual con acordeones perezosos,
   Exportación CSV, Radar de Movimientos, Mapa de Clubes, Dossier Modal
   accesible y Comparador Cara a Cara (H2H) con filtro rápido.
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

    const cleanName = (raw) => String(raw || '').replaceAll('_', ' ');

    function applyCrestFallback(imgEl) {
        if (!imgEl || imgEl.dataset.fallbackApplied === '1') return;
        imgEl.dataset.fallbackApplied = '1';
        imgEl.src = DEFAULT_CREST_SVG;
    }

    function installGlobalImageFallback() {
        window.addEventListener('error', (event) => {
            const target = event.target;
            if (!target || target.tagName !== 'IMG') return;
            if (!target.closest('.mgr-workspace, #manager-profile-modal')) return;
            applyCrestFallback(target);
        }, true);
    }

    function showToast(message) {
        const container = document.getElementById('mgr-toast-container');
        if (!container) return;
        const toast = document.createElement('div');
        toast.className = 'mgr-toast';
        toast.innerHTML = `<i class="fa-solid fa-circle-check"></i><span>${escapeHtml(message)}</span>`;
        container.appendChild(toast);
        setTimeout(() => {
            toast.style.opacity = '0';
            toast.style.transform = 'translateY(8px)';
            toast.style.transition = 'opacity 0.2s ease, transform 0.2s ease';
            setTimeout(() => toast.remove(), 220);
        }, 2800);
    }

    function loadBootstrapData() {
        const scriptEl = document.getElementById('managers-bootstrap-data');
        if (!scriptEl) return { managers: [], duelos: [], meta: {} };
        try {
            const parsed = JSON.parse(scriptEl.textContent || '{}');
            return {
                managers: Array.isArray(parsed.managers) ? parsed.managers : [],
                duelos: Array.isArray(parsed.duelos) ? parsed.duelos : [],
                meta: parsed.meta || {}
            };
        } catch (err) {
            console.error('Error parsing managers bootstrap JSON:', err);
            return { managers: [], duelos: [], meta: {} };
        }
    }

    function initHeaderFormControls() {
        const filterForm = document.getElementById('managers-filter-form');
        if (!filterForm) return;
        const seasonSelect = document.getElementById('season-filter');
        const divisionSelect = document.getElementById('division-filter');
        if (seasonSelect) seasonSelect.addEventListener('change', () => filterForm.submit());
        if (divisionSelect) divisionSelect.addEventListener('change', () => filterForm.submit());
    }

    function initQuickNavigation() {
        const navPills = Array.from(document.querySelectorAll('.mgr-nav-pill[href^="#"]'));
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
            }, { rootMargin: '-20% 0px -68% 0px', threshold: 0.01 });

            sections.forEach((item) => observer.observe(item.el));
        }

        // Los chips de banquillos disponibles saltan directamente al mapa filtrado por libres
        document.querySelectorAll('[data-jump-free-club]').forEach((chip) => {
            chip.addEventListener('click', () => {
                const freeTab = document.querySelector('#club-filter-tabs [data-club-tab="free"]');
                const clubsSec = document.getElementById('mgr-clubs-section');
                if (freeTab) freeTab.click();
                if (clubsSec) clubsSec.scrollIntoView({ behavior: 'smooth', block: 'start' });
            });
        });
    }

    document.addEventListener('DOMContentLoaded', () => {
        installGlobalImageFallback();
        initHeaderFormControls();
        initQuickNavigation();

        const { managers: allManagersData, duelos: duelosData, meta } = loadBootstrapData();
        const mgrByIdMap = new Map();
        allManagersData.forEach((m) => {
            if (m && m.id) mgrByIdMap.set(String(m.id).toLowerCase(), m);
        });

        // =====================================================================
        // 1. ESTUDIO TOP 10 MANAGERS (KPI RIBBON + BARRAS + CHART.JS + SPOTLIGHT)
        // =====================================================================
        const managersData = allManagersData.slice(0, 10);
        const chartCanvas = document.getElementById('managerChart');
        const kpiRibbonEl = document.getElementById('t10-kpi-ribbon');
        const rowsContainerEl = document.getElementById('t10-rows-container');
        const leftTitleEl = document.getElementById('t10-left-title');
        const leftLegendEl = document.getElementById('t10-left-legend');
        const rightTitleEl = document.getElementById('t10-right-title');
        const rightBadgeEl = document.getElementById('t10-right-badge');
        const spotlightBoxEl = document.getElementById('t10-spotlight-box');
        let managerChartInstance = null;
        let currentChartMode = 'wdl';

        const top10Count = managersData.length || 1;
        const maxPJ = Math.max(...managersData.map((m) => m.partidos || 0), 1);
        const maxGoals = Math.max(...managersData.map((m) => Math.max(m.goles_favor || 0, m.goles_contra || 0)), 1);
        const avgPPG = +(managersData.reduce((acc, m) => acc + (m.puntos_partido || 0), 0) / top10Count).toFixed(2);
        const avgPts = +(managersData.reduce((acc, m) => acc + (m.puntos || 0), 0) / top10Count).toFixed(1);
        const bestWinRateMgr = [...managersData].sort((a, b) => (b.porcentaje_victorias || 0) - (a.porcentaje_victorias || 0))[0];
        const bestDGMgr = [...managersData].sort((a, b) => (b.diferencia_goles || 0) - (a.diferencia_goles || 0))[0];

        function renderTop10KpiRibbon() {
            if (!kpiRibbonEl || !managersData.length) return;
            const leader = managersData[0];
            const dgSign = (bestDGMgr.diferencia_goles > 0 ? '+' : '') + bestDGMgr.diferencia_goles;
            kpiRibbonEl.innerHTML = `
                <div class="t10-kpi-chip">
                    <div class="t10-kpi-icon tone-gold"><i class="fa-solid fa-crown"></i></div>
                    <div class="t10-kpi-body">
                        <div class="t10-kpi-label">Líder de Puntuación</div>
                        <div class="t10-kpi-val">${escapeHtml(cleanName(leader.nombre))} · <span>${leader.puntos} pts</span></div>
                    </div>
                </div>
                <div class="t10-kpi-chip">
                    <div class="t10-kpi-icon tone-sky"><i class="fa-solid fa-scale-balanced"></i></div>
                    <div class="t10-kpi-body">
                        <div class="t10-kpi-label">Media Élite (Top 10)</div>
                        <div class="t10-kpi-val"><span>${avgPPG.toFixed(2)} Pts/PJ</span> · ${avgPts} pts</div>
                    </div>
                </div>
                <div class="t10-kpi-chip">
                    <div class="t10-kpi-icon tone-emerald"><i class="fa-solid fa-bullseye"></i></div>
                    <div class="t10-kpi-body">
                        <div class="t10-kpi-label">Techo de Victorias</div>
                        <div class="t10-kpi-val">${escapeHtml(cleanName(bestWinRateMgr.nombre))} · <span>${bestWinRateMgr.porcentaje_victorias.toFixed(1)}%</span></div>
                    </div>
                </div>
                <div class="t10-kpi-chip">
                    <div class="t10-kpi-icon tone-indigo"><i class="fa-solid fa-futbol"></i></div>
                    <div class="t10-kpi-body">
                        <div class="t10-kpi-label">Mejor Balance Goleador</div>
                        <div class="t10-kpi-val">${escapeHtml(cleanName(bestDGMgr.nombre))} · <span>${dgSign} DG</span></div>
                    </div>
                </div>
            `;
        }

        function updateSpotlight(index) {
            if (!spotlightBoxEl || !managersData[index]) return;
            const m = managersData[index];
            const clubNames = (m.nombres_equipos || []).join(', ') || 'Sin equipo';
            const dgText = (m.diferencia_goles > 0 ? '+' : '') + m.diferencia_goles;
            const crestSrc = m.escudo_principal || DEFAULT_CREST_SVG;

            spotlightBoxEl.innerHTML = `
                <div class="t10-spot-left">
                    <div class="t10-spot-crest">
                        <img src="${escapeHtml(crestSrc)}" alt="">
                    </div>
                    <div class="t10-spot-info">
                        <div class="t10-spot-title">#${String(index + 1).padStart(2, '0')} · ${escapeHtml(cleanName(m.nombre))}</div>
                        <div class="t10-spot-sub">${escapeHtml(clubNames)} · ${m.partidos} partidos dirigidos</div>
                    </div>
                </div>
                <div class="t10-spot-stats">
                    <div class="t10-spot-stat">
                        <strong>${m.puntos} pts</strong>
                        <span>Puntos</span>
                    </div>
                    <div class="t10-spot-stat emerald">
                        <strong>${m.puntos_partido.toFixed(2)}</strong>
                        <span>Pts / PJ</span>
                    </div>
                    <div class="t10-spot-stat amber">
                        <strong>${m.porcentaje_victorias.toFixed(1)}%</strong>
                        <span>% Vict.</span>
                    </div>
                    <div class="t10-spot-stat violet">
                        <strong>${m.goles_favor}:${m.goles_contra} (${dgText})</strong>
                        <span>Goles (DG)</span>
                    </div>
                    <button type="button" class="btn-open-dossier is-spot" data-open-manager="${escapeHtml(m.id)}">
                        <i class="fa-solid fa-id-card-clip"></i> Dossier
                    </button>
                </div>
            `;

            if (rowsContainerEl) {
                rowsContainerEl.querySelectorAll('.t10-row').forEach((rowEl, rowIdx) => {
                    rowEl.classList.toggle('is-active', rowIdx === index);
                });
            }
        }

        function renderVisualBars(mode = 'wdl') {
            if (!rowsContainerEl || !managersData.length) return;

            if (mode === 'wdl') {
                if (leftTitleEl) leftTitleEl.innerHTML = '<i class="fa-solid fa-bars-progress" style="color:var(--sky);"></i> Desglose de Resultados y Volumen de Puntos';
                if (leftLegendEl) {
                    leftLegendEl.innerHTML = `
                        <span class="t10-legend-item"><i class="t10-legend-swatch" style="background:#10b981;"></i> Victorias</span>
                        <span class="t10-legend-item"><i class="t10-legend-swatch" style="background:#f59e0b;"></i> Empates</span>
                        <span class="t10-legend-item"><i class="t10-legend-swatch" style="background:#ef4444;"></i> Derrotas</span>
                    `;
                }
            } else if (mode === 'ppg') {
                if (leftTitleEl) leftTitleEl.innerHTML = '<i class="fa-solid fa-gauge-high" style="color:var(--emerald);"></i> Ritmo de Puntuación (Pts/PJ) vs Media Top 10';
                if (leftLegendEl) {
                    leftLegendEl.innerHTML = `
                        <span class="t10-legend-item"><i class="t10-legend-swatch" style="background:#10b981;"></i> Sobre la media</span>
                        <span class="t10-legend-item"><i class="t10-legend-swatch" style="background:#0284c7;"></i> Bajo la media</span>
                        <span class="t10-legend-item"><i class="t10-legend-swatch is-round" style="background:#0f172a;"></i> Media (${avgPPG.toFixed(2)})</span>
                    `;
                }
            } else {
                if (leftTitleEl) leftTitleEl.innerHTML = '<i class="fa-solid fa-futbol" style="color:var(--indigo);"></i> Comparativa de Goles a Favor (GF) vs En Contra (GC)';
                if (leftLegendEl) {
                    leftLegendEl.innerHTML = `
                        <span class="t10-legend-item"><i class="t10-legend-swatch" style="background:#14b8a6;"></i> Goles a Favor (GF)</span>
                        <span class="t10-legend-item"><i class="t10-legend-swatch" style="background:#fb7185;"></i> Goles en Contra (GC)</span>
                    `;
                }
            }

            const avgLineLeftPct = Math.min(96, Math.max(5, (avgPPG / 3.0) * 100));

            rowsContainerEl.innerHTML = managersData.map((m, idx) => {
                const rankNum = idx + 1;
                const rankClass = rankNum <= 3 ? `rank-${rankNum}` : '';
                const clubName = (m.nombres_equipos || []).join(', ') || 'Sin club';
                const crestSrc = m.escudo_principal || DEFAULT_CREST_SVG;
                let trackHTML = '';
                let rightMetricsHTML = '';

                if (mode === 'wdl') {
                    const scaleWidth = Math.max(32, Math.round((m.partidos / maxPJ) * 100));
                    const wPct = m.partidos ? (m.victorias / m.partidos) * 100 : 0;
                    const dPct = m.partidos ? (m.empates / m.partidos) * 100 : 0;
                    const lPct = Math.max(0, 100 - wPct - dPct);

                    trackHTML = `
                        <div class="t10-track-wrap" title="${m.victorias} Victorias · ${m.empates} Empates · ${m.derrotas} Derrotas">
                            <div class="t10-bar-inner" style="width:${scaleWidth}%;">
                                <div class="t10-seg t10-seg-w" style="width:${wPct}%;">${m.victorias > 0 ? m.victorias + 'V' : ''}</div>
                                <div class="t10-seg t10-seg-d" style="width:${dPct}%;">${m.empates > 0 ? m.empates + 'E' : ''}</div>
                                <div class="t10-seg t10-seg-l" style="width:${lPct}%;">${m.derrotas > 0 ? m.derrotas + 'D' : ''}</div>
                            </div>
                        </div>
                    `;
                    rightMetricsHTML = `
                        <span class="t10-main-val">${m.puntos} <small>pts</small></span>
                        <span class="t10-sub-pill sky">${m.puntos_partido.toFixed(2)}</span>
                    `;
                } else if (mode === 'ppg') {
                    const ppgPct = Math.min(100, Math.max(12, (m.puntos_partido / 3.0) * 100));
                    const delta = +(m.puntos_partido - avgPPG).toFixed(2);
                    const deltaStr = (delta >= 0 ? '+' : '') + delta.toFixed(2);
                    const isElite = m.puntos_partido >= avgPPG;

                    trackHTML = `
                        <div class="t10-track-wrap" title="${m.puntos_partido.toFixed(2)} Pts/PJ (Media Top 10: ${avgPPG.toFixed(2)})">
                            <div class="t10-avg-line" style="left:${avgLineLeftPct}%;" title="Media Top 10: ${avgPPG.toFixed(2)} Pts/PJ"></div>
                            <div class="t10-bar-inner" style="width:${ppgPct}%;">
                                <div class="t10-seg t10-seg-ppg ${isElite ? 'is-elite' : ''}" style="width:100%;">
                                    ${m.porcentaje_victorias.toFixed(0)}% V
                                </div>
                            </div>
                        </div>
                    `;
                    rightMetricsHTML = `
                        <span class="t10-main-val">${m.puntos_partido.toFixed(2)}</span>
                        <span class="t10-sub-pill ${isElite ? 'pos' : 'neg'}">${deltaStr}</span>
                    `;
                } else {
                    const gfPct = Math.max(6, Math.round((m.goles_favor / maxGoals) * 86));
                    const gcPct = Math.max(6, Math.round((m.goles_contra / maxGoals) * 86));
                    const dg = m.diferencia_goles;
                    const dgSign = (dg > 0 ? '+' : '') + dg;
                    const gfpj = m.partidos ? (m.goles_favor / m.partidos).toFixed(1) : '0.0';
                    const dgClass = dg > 0 ? 'val-pos' : (dg < 0 ? 'val-neg' : '');

                    trackHTML = `
                        <div class="t10-goals-dual" title="${m.goles_favor} Goles a favor · ${m.goles_contra} Goles en contra">
                            <div class="t10-goal-line">
                                <div class="t10-goal-bar-gf" style="width:${gfPct}%;"></div>
                                <span class="t10-goal-num">${m.goles_favor} GF</span>
                            </div>
                            <div class="t10-goal-line">
                                <div class="t10-goal-bar-gc" style="width:${gcPct}%;"></div>
                                <span class="t10-goal-num">${m.goles_contra} GC</span>
                            </div>
                        </div>
                    `;
                    rightMetricsHTML = `
                        <span class="t10-main-val ${dgClass}">${dgSign}</span>
                        <span class="t10-sub-pill">${gfpj}/pj</span>
                    `;
                }

                return `
                    <div class="t10-row ${idx === 0 ? 'is-active' : ''}" data-t10-idx="${idx}">
                        <div class="t10-identity">
                            <span class="t10-rank ${rankClass}">${String(rankNum).padStart(2, '0')}</span>
                            <span class="t10-crest">
                                <img src="${escapeHtml(crestSrc)}" alt="">
                            </span>
                            <div class="t10-person">
                                <div class="t10-name">${escapeHtml(cleanName(m.nombre))}</div>
                                <div class="t10-club-sub">${escapeHtml(clubName)} · ${m.partidos} PJ</div>
                            </div>
                        </div>
                        ${trackHTML}
                        <div class="t10-metrics-right">
                            ${rightMetricsHTML}
                        </div>
                    </div>
                `;
            }).join('');

            rowsContainerEl.querySelectorAll('.t10-row').forEach((rowEl) => {
                const selectRow = () => {
                    const idx = parseInt(rowEl.getAttribute('data-t10-idx') || '0', 10);
                    updateSpotlight(idx);
                };
                rowEl.addEventListener('mouseenter', selectRow);
                rowEl.addEventListener('click', selectRow);
            });
        }

        function renderManagerChart(mode = 'wdl') {
            currentChartMode = mode;
            renderVisualBars(mode);
            if (!chartCanvas || !window.Chart || !managersData.length) return;
            if (managerChartInstance) managerChartInstance.destroy();

            const ctx = chartCanvas.getContext('2d');
            const shortLabels = managersData.map((m, idx) => `#${idx + 1} ${cleanName(m.nombre).split(' ').slice(-1)[0]}`);

            const gradSky = ctx.createLinearGradient(0, 0, 0, 260);
            gradSky.addColorStop(0, 'rgba(2, 132, 199, 0.92)');
            gradSky.addColorStop(1, 'rgba(37, 99, 235, 0.35)');

            const gradEmerald = ctx.createLinearGradient(0, 0, 0, 260);
            gradEmerald.addColorStop(0, 'rgba(16, 185, 129, 0.95)');
            gradEmerald.addColorStop(1, 'rgba(5, 150, 105, 0.35)');

            const gradCrimson = ctx.createLinearGradient(0, 0, 0, 260);
            gradCrimson.addColorStop(0, 'rgba(244, 63, 94, 0.9)');
            gradCrimson.addColorStop(1, 'rgba(225, 29, 72, 0.3)');

            let datasets = [];
            let scalesConfig = {};

            if (mode === 'wdl') {
                if (rightTitleEl) rightTitleEl.innerHTML = '<i class="fa-solid fa-chart-line" style="color:var(--indigo);"></i> Volumen de Puntos vs % de Victorias';
                if (rightBadgeEl) rightBadgeEl.textContent = 'Puntos + % Vict.';

                datasets = [
                    {
                        type: 'line',
                        label: '% Victorias',
                        data: managersData.map((m) => m.porcentaje_victorias),
                        borderColor: '#f59e0b',
                        backgroundColor: 'rgba(245, 158, 11, 0.15)',
                        borderWidth: 2.5,
                        pointBackgroundColor: '#ffffff',
                        pointBorderColor: '#d97706',
                        pointBorderWidth: 2.5,
                        pointRadius: 4.5,
                        pointHoverRadius: 7,
                        tension: 0.38,
                        yAxisID: 'y1',
                        order: 1
                    },
                    {
                        type: 'bar',
                        label: 'Puntos Totales',
                        data: managersData.map((m) => m.puntos),
                        backgroundColor: gradSky,
                        hoverBackgroundColor: '#0284c7',
                        borderRadius: 8,
                        borderSkipped: false,
                        barPercentage: 0.62,
                        yAxisID: 'y',
                        order: 2
                    }
                ];
                scalesConfig = {
                    x: {
                        grid: { display: false },
                        ticks: { font: { family: 'Inter', size: 10, weight: 700 }, color: '#475569' }
                    },
                    y: {
                        position: 'left',
                        beginAtZero: true,
                        grid: { color: '#f1f5f9' },
                        ticks: { font: { family: 'Inter', size: 10, weight: 700 }, color: '#64748b' },
                        title: { display: true, text: 'Puntos', font: { family: 'Inter', size: 10, weight: 800 }, color: '#64748b' }
                    },
                    y1: {
                        position: 'right',
                        beginAtZero: true,
                        max: 100,
                        grid: { drawOnChartArea: false },
                        ticks: { callback: (v) => `${v}%`, font: { family: 'Inter', size: 10, weight: 700 }, color: '#d97706' }
                    }
                };
            } else if (mode === 'ppg') {
                if (rightTitleEl) rightTitleEl.innerHTML = '<i class="fa-solid fa-gauge-high" style="color:var(--emerald);"></i> Curva de Eficacia (Pts/PJ) frente a la Media';
                if (rightBadgeEl) rightBadgeEl.textContent = `Media: ${avgPPG.toFixed(2)} Pts/PJ`;

                datasets = [
                    {
                        type: 'line',
                        label: `Media Top 10 (${avgPPG.toFixed(2)})`,
                        data: managersData.map(() => avgPPG),
                        borderColor: '#0f172a',
                        borderDash: [6, 5],
                        borderWidth: 2,
                        pointRadius: 0,
                        fill: false,
                        order: 1
                    },
                    {
                        type: 'bar',
                        label: 'Media Pts / PJ',
                        data: managersData.map((m) => m.puntos_partido),
                        backgroundColor: managersData.map((m) => (m.puntos_partido >= avgPPG ? gradEmerald : gradSky)),
                        borderRadius: 8,
                        borderSkipped: false,
                        barPercentage: 0.62,
                        order: 2
                    }
                ];
                scalesConfig = {
                    x: {
                        grid: { display: false },
                        ticks: { font: { family: 'Inter', size: 10, weight: 700 }, color: '#475569' }
                    },
                    y: {
                        beginAtZero: true,
                        suggestedMax: 3.0,
                        grid: { color: '#f1f5f9' },
                        ticks: { font: { family: 'Inter', size: 10, weight: 700 }, color: '#64748b' }
                    }
                };
            } else {
                if (rightTitleEl) rightTitleEl.innerHTML = '<i class="fa-solid fa-futbol" style="color:var(--indigo);"></i> Producción Ofensiva (GF) vs Encajados (GC)';
                if (rightBadgeEl) rightBadgeEl.textContent = 'GF vs GC y Dif.';

                datasets = [
                    {
                        type: 'line',
                        label: 'Dif. de Goles (DG)',
                        data: managersData.map((m) => m.diferencia_goles),
                        borderColor: '#6366f1',
                        backgroundColor: 'rgba(99, 102, 241, 0.12)',
                        borderWidth: 2.5,
                        pointBackgroundColor: '#ffffff',
                        pointBorderColor: '#4f46e5',
                        pointBorderWidth: 2.5,
                        pointRadius: 4,
                        tension: 0.35,
                        order: 1
                    },
                    {
                        type: 'bar',
                        label: 'Goles a Favor (GF)',
                        data: managersData.map((m) => m.goles_favor),
                        backgroundColor: gradEmerald,
                        borderRadius: 6,
                        barPercentage: 0.75,
                        order: 2
                    },
                    {
                        type: 'bar',
                        label: 'Goles en Contra (GC)',
                        data: managersData.map((m) => m.goles_contra),
                        backgroundColor: gradCrimson,
                        borderRadius: 6,
                        barPercentage: 0.75,
                        order: 3
                    }
                ];
                scalesConfig = {
                    x: {
                        grid: { display: false },
                        ticks: { font: { family: 'Inter', size: 10, weight: 700 }, color: '#475569' }
                    },
                    y: {
                        grid: { color: '#f1f5f9' },
                        ticks: { font: { family: 'Inter', size: 10, weight: 700 }, color: '#64748b' }
                    }
                };
            }

            managerChartInstance = new Chart(chartCanvas, {
                type: 'bar',
                data: { labels: shortLabels, datasets },
                options: {
                    maintainAspectRatio: false,
                    responsive: true,
                    onHover: (_event, elements) => {
                        if (elements && elements.length > 0) {
                            updateSpotlight(elements[0].index);
                        }
                    },
                    plugins: {
                        legend: {
                            position: 'bottom',
                            labels: {
                                usePointStyle: true,
                                boxWidth: 8,
                                padding: 14,
                                font: { family: 'Inter', size: 11, weight: 700 },
                                color: '#334155'
                            }
                        },
                        tooltip: {
                            mode: 'index',
                            intersect: false,
                            backgroundColor: 'rgba(15, 23, 42, 0.94)',
                            titleFont: { family: 'Inter', size: 12, weight: '800' },
                            bodyFont: { family: 'Inter', size: 11, weight: '600' },
                            padding: 11,
                            cornerRadius: 10,
                            callbacks: {
                                title: (items) => {
                                    if (!items.length) return '';
                                    const m = managersData[items[0].dataIndex];
                                    return m ? `#${items[0].dataIndex + 1} ${cleanName(m.nombre)} (${(m.nombres_equipos || []).join(', ')})` : '';
                                }
                            }
                        }
                    },
                    scales: scalesConfig
                }
            });
        }

        if (managersData.length) {
            renderTop10KpiRibbon();
            updateSpotlight(0);
            renderManagerChart('wdl');
        }

        const btnToggleChart = document.getElementById('btn-toggle-chart');
        const chartBox = document.getElementById('manager-chart-box');
        if (btnToggleChart && chartBox) {
            btnToggleChart.classList.add('active');
            btnToggleChart.setAttribute('aria-expanded', 'true');
            btnToggleChart.addEventListener('click', () => {
                const isHidden = chartBox.classList.toggle('is-hidden');
                btnToggleChart.classList.toggle('active', !isHidden);
                btnToggleChart.setAttribute('aria-expanded', String(!isHidden));
                if (!isHidden && managerChartInstance) {
                    managerChartInstance.resize();
                } else if (!isHidden && managersData.length) {
                    renderManagerChart(currentChartMode);
                }
            });
        }

        document.querySelectorAll('#chart-mode-tabs [data-chart-mode]').forEach((btn) => {
            btn.addEventListener('click', () => {
                document.querySelectorAll('#chart-mode-tabs .pill-tab').forEach((b) => b.classList.remove('active'));
                btn.classList.add('active');
                renderManagerChart(btn.getAttribute('data-chart-mode') || 'wdl');
            });
        });

        // =====================================================================
        // 2. TABLA CONTEXTUAL DE MANAGERS + ACORDEÓN PEREZOSO + CSV EXPORT
        // =====================================================================
        const searchInput = document.getElementById('manager-search-input');
        const sortSelect = document.getElementById('manager-sort-select');
        const tbody = document.getElementById('managers-tbody');
        const visibleCountEl = document.getElementById('mgr-visible-count');
        const mgrEmptyStateEl = document.getElementById('managers-empty-state');
        const rankingTableEl = document.getElementById('managers-ranking-table');
        let currentMgrFilter = 'all';
        let currentCtxFilter = 'all';

        function buildSplitBox(iconHtml, label, splitData) {
            const s = splitData || { pj: 0, v: 0, e: 0, d: 0, pts: 0, ppg: 0 };
            return `
                <div class="inline-split-box">
                    <div class="inline-split-kicker">
                        <span>${iconHtml} ${label}</span>
                        <span>${s.pj || 0} PJ</span>
                    </div>
                    <div class="inline-split-val">${Number(s.ppg || 0).toFixed(2)} Pts/PJ</div>
                    <div class="inline-split-sub">${s.v || 0}V-${s.e || 0}E-${s.d || 0}D · ${s.pts || 0} pts</div>
                </div>
            `;
        }

        function buildInlineDrawerHTML(manager) {
            const ctx = manager.desglose_contexto || {};
            const met = manager.metricas_avanzadas || {};
            const adn = manager.adn_tactico || {};
            const forms = Array.isArray(adn.formaciones) ? adn.formaciones.slice(0, 3) : [];
            const recent = Array.isArray(manager.ultimos_partidos) ? manager.ultimos_partidos.slice(0, 4) : [];

            const variantsHTML = forms.length ? `
                <div class="inline-variants-wrap">
                    ${forms.map((f) => `
                        <span class="adn-badge-pill is-variant">
                            ${escapeHtml(f.esquema)} (${f.usos} PJ · ${Number(f.puntos_partido || 0).toFixed(2)} pts/p)
                        </span>
                    `).join('')}
                </div>
            ` : '';

            const matchesHTML = recent.length ? recent.map((p) => `
                <div class="inline-match-row">
                    <span class="inline-match-main">
                        <span class="racha-dot sm res-${escapeHtml(p.resultado)}">${escapeHtml(p.resultado)}</span>
                        <span>${escapeHtml(p.club_nombre)} <strong>${p.gf}-${p.gc}</strong> ${escapeHtml(p.rival_nombre)}</span>
                    </span>
                    <span class="inline-match-meta">${escapeHtml(p.competicion)} · ${escapeHtml(p.tactica)}</span>
                </div>
            `).join('') : '<div class="muted-dash">Sin partidos recientes registrados.</div>';

            return `
                <td colspan="11" class="manager-detail-cell">
                    <div class="inline-drawer-card">
                        <div class="inline-drawer-col">
                            <div class="inline-col-title">
                                <i class="fa-solid fa-scale-balanced" style="color:var(--sky);"></i>
                                Desglose Casa / Fuera y Competición
                            </div>
                            <div class="inline-splits-mini">
                                ${buildSplitBox('<i class="fa-solid fa-house" style="color:var(--sky);"></i>', 'En Casa', ctx.local)}
                                ${buildSplitBox('<i class="fa-solid fa-plane" style="color:var(--indigo);"></i>', 'Visitante', ctx.visitante)}
                                ${buildSplitBox('<i class="fa-solid fa-trophy" style="color:var(--amber-dark);"></i>', 'Solo Liga', ctx.liga)}
                                ${buildSplitBox('<i class="fa-solid fa-medal" style="color:var(--crimson);"></i>', 'En Copas', ctx.copas)}
                            </div>
                        </div>
                        <div class="inline-drawer-col">
                            <div class="inline-col-title">
                                <i class="fa-solid fa-microchip" style="color:var(--emerald);"></i>
                                Telemetría de Juego y Variantes Tácticas
                            </div>
                            <div class="inline-telemetry-grid">
                                <div class="inline-stat-pill">
                                    <strong>${Number(met.posesion_media || 50).toFixed(1)}%</strong>
                                    <span>Posesión Media</span>
                                </div>
                                <div class="inline-stat-pill">
                                    <strong>${Number(met.ocasiones_media || 0).toFixed(1)} / ${Number(met.puerta_media || 0).toFixed(1)}</strong>
                                    <span>Ocas. / A Puerta</span>
                                </div>
                                <div class="inline-stat-pill">
                                    <strong>${Number(met.punteria_pct || 0).toFixed(1)}% / ${Number(met.conversion_pct || 0).toFixed(1)}%</strong>
                                    <span>Puntería / Conv.</span>
                                </div>
                                <div class="inline-stat-pill">
                                    <strong>${Number(met.pases_clave_media || 0).toFixed(1)}</strong>
                                    <span>Pases Clave / PJ</span>
                                </div>
                                <div class="inline-stat-pill">
                                    <strong><i class="fa-solid fa-shield-halved" style="color:var(--emerald-dark);"></i> ${manager.porterias_cero || 0} (${Math.round(manager.porterias_cero_pct || 0)}%)</strong>
                                    <span>Porterías a Cero</span>
                                </div>
                                <div class="inline-stat-pill">
                                    <strong>${met.amarillas_total || 0} <span class="card-dot yellow" aria-label="Amarillas"></span> · ${met.rojas_total || 0} <span class="card-dot red" aria-label="Rojas"></span></strong>
                                    <span>Disciplina Total</span>
                                </div>
                            </div>
                            ${variantsHTML}
                        </div>
                        <div class="inline-drawer-col">
                            <div class="inline-col-title">
                                <i class="fa-solid fa-clock-rotate-left" style="color:var(--indigo);"></i>
                                Últimos Partidos Dirigidos
                            </div>
                            <div class="inline-matches-mini">${matchesHTML}</div>
                            <div class="inline-drawer-foot">
                                <button type="button" class="btn-open-dossier is-h2h" data-send-h2h="${escapeHtml(manager.id)}">
                                    <i class="fa-solid fa-people-arrows"></i> Comparar en Cara a Cara
                                </button>
                                <button type="button" class="btn-open-dossier" data-open-manager="${escapeHtml(manager.id)}">
                                    <i class="fa-solid fa-expand"></i> Abrir Dossier Completo
                                </button>
                            </div>
                        </div>
                    </div>
                </td>
            `;
        }

        function ensureInlineDetailRow(mainRow, mgrId) {
            if (!tbody || !mainRow || !mgrId) return null;
            let detailRow = tbody.querySelector(`.manager-detail-row[data-detail-for="${CSS.escape(mgrId)}"]`);
            if (detailRow) return detailRow;

            const manager = mgrByIdMap.get(mgrId.toLowerCase());
            if (!manager) return null;

            detailRow = document.createElement('tr');
            detailRow.className = 'manager-detail-row';
            detailRow.setAttribute('data-detail-for', mgrId);
            detailRow.innerHTML = buildInlineDrawerHTML(manager);
            mainRow.after(detailRow);
            return detailRow;
        }

        function getContextStats(m, ctxKey) {
            if (ctxKey === 'all') {
                return {
                    pj: m.partidos || 0,
                    v: m.victorias || 0,
                    e: m.empates || 0,
                    d: m.derrotas || 0,
                    gf: m.goles_favor || 0,
                    gc: m.goles_contra || 0,
                    dg: m.diferencia_goles || 0,
                    pts: m.puntos || 0,
                    ppg: m.puntos_partido || 0,
                    winrate: m.porcentaje_victorias || 0,
                    pctV: m.pct_v || 0,
                    pctE: m.pct_e || 0,
                    pctD: m.pct_d || 0
                };
            }
            const split = (m.desglose_contexto || {})[ctxKey] || {};
            return {
                pj: split.pj || 0,
                v: split.v || 0,
                e: split.e || 0,
                d: split.d || 0,
                gf: split.gf || 0,
                gc: split.gc || 0,
                dg: split.dg || 0,
                pts: split.pts || 0,
                ppg: split.ppg || 0,
                winrate: split.winrate || 0,
                pctV: split.pct_v || 0,
                pctE: split.pct_e || 0,
                pctD: split.pct_d || 0
            };
        }

        function updateRowCellsForContext(row, ctxKey) {
            const mgrId = (row.getAttribute('data-mgr-id') || '').toLowerCase();
            const m = mgrByIdMap.get(mgrId);
            if (!m) return;

            const stats = getContextStats(m, ctxKey);
            row.setAttribute('data-puntos', String(stats.pts));
            row.setAttribute('data-ppg', String(stats.ppg));
            row.setAttribute('data-winrate', String(stats.winrate));
            row.setAttribute('data-dg', String(stats.dg));
            row.setAttribute('data-pj', String(stats.pj));

            const setText = (sel, text) => {
                const el = row.querySelector(sel);
                if (el) el.textContent = text;
            };
            setText('.js-cell-pj', stats.pj);
            setText('.js-cell-w', `${stats.v}V`);
            setText('.js-cell-d', `${stats.e}E`);
            setText('.js-cell-l', `${stats.d}D`);
            setText('.js-cell-gfgc', `${stats.gf}:${stats.gc}`);
            setText('.js-cell-pts', stats.pts);
            setText('.js-cell-ppg', stats.ppg.toFixed(2));
            setText('.js-cell-winrate', stats.winrate.toFixed(1));

            const barW = row.querySelector('.js-bar-w');
            const barD = row.querySelector('.js-bar-d');
            const barL = row.querySelector('.js-bar-l');
            if (barW) barW.style.width = `${stats.pctV}%`;
            if (barD) barD.style.width = `${stats.pctE}%`;
            if (barL) barL.style.width = `${stats.pctD}%`;

            const elDG = row.querySelector('.js-cell-dg');
            if (elDG) {
                elDG.textContent = stats.dg > 0 ? `+${stats.dg}` : String(stats.dg);
                elDG.className = `dg-pill ${stats.dg > 0 ? 'pos' : (stats.dg < 0 ? 'neg' : 'neu')} js-cell-dg`;
            }
        }

        function applyManagersTableFilterAndSort() {
            if (!tbody) return;
            const query = (searchInput ? searchInput.value : '').trim().toLowerCase();
            const sortBy = sortSelect ? sortSelect.value : 'puntos';
            const rows = Array.from(tbody.querySelectorAll('.manager-row'));

            rows.forEach((row) => updateRowCellsForContext(row, currentCtxFilter));

            rows.sort((a, b) => {
                const valA = parseFloat(a.getAttribute('data-' + sortBy) || '0');
                const valB = parseFloat(b.getAttribute('data-' + sortBy) || '0');
                if (valB !== valA) return valB - valA;
                return parseFloat(b.getAttribute('data-puntos') || '0') - parseFloat(a.getAttribute('data-puntos') || '0');
            });

            let visibleIdx = 0;
            rows.forEach((row) => {
                const mgrId = row.getAttribute('data-mgr-id') || '';
                const detailRow = mgrId ? tbody.querySelector(`.manager-detail-row[data-detail-for="${CSS.escape(mgrId)}"]`) : null;
                const name = row.getAttribute('data-name') || '';
                const clubs = row.getAttribute('data-clubs') || '';
                const isActive = row.getAttribute('data-active') === '1';
                const isMulti = row.getAttribute('data-multi') === '1';
                const pjCount = parseInt(row.getAttribute('data-pj') || '0', 10);

                const matchesQuery = !query || name.includes(query) || clubs.includes(query);
                let matchesTab = true;
                if (currentMgrFilter === 'active') matchesTab = isActive;
                else if (currentMgrFilter === 'inactive') matchesTab = !isActive;
                else if (currentMgrFilter === 'multi') matchesTab = isMulti;

                const matchesCtx = currentCtxFilter === 'all' || pjCount > 0;
                const isVisible = matchesQuery && matchesTab && matchesCtx;

                if (isVisible) {
                    row.style.display = '';
                    visibleIdx += 1;
                    const rankElem = row.querySelector('.js-rank-num');
                    if (rankElem) {
                        rankElem.textContent = String(visibleIdx).padStart(2, '0');
                        rankElem.className = `rank-badge ${visibleIdx <= 3 ? 'top-' + visibleIdx : ''} js-rank-num`;
                    }
                } else {
                    row.style.display = 'none';
                    row.classList.remove('is-expanded-row');
                    const btnToggle = row.querySelector('.btn-toggle-inline');
                    if (btnToggle) {
                        btnToggle.classList.remove('is-expanded');
                        btnToggle.setAttribute('aria-expanded', 'false');
                    }
                    if (detailRow) detailRow.classList.remove('is-open');
                }

                tbody.appendChild(row);
                if (detailRow) tbody.appendChild(detailRow);
            });

            if (visibleCountEl) {
                visibleCountEl.textContent = `${visibleIdx} / ${rows.length}`;
            }
            if (mgrEmptyStateEl && rankingTableEl) {
                mgrEmptyStateEl.classList.toggle('is-hidden', visibleIdx > 0);
                rankingTableEl.style.display = visibleIdx > 0 ? '' : 'none';
            }
        }

        if (searchInput) searchInput.addEventListener('input', applyManagersTableFilterAndSort);
        if (sortSelect) sortSelect.addEventListener('change', applyManagersTableFilterAndSort);

        document.querySelectorAll('#manager-status-tabs [data-mgr-filter]').forEach((btn) => {
            btn.addEventListener('click', () => {
                document.querySelectorAll('#manager-status-tabs .pill-tab').forEach((b) => b.classList.remove('active'));
                btn.classList.add('active');
                currentMgrFilter = btn.getAttribute('data-mgr-filter') || 'all';
                applyManagersTableFilterAndSort();
            });
        });

        document.querySelectorAll('#manager-context-tabs [data-ctx-filter]').forEach((btn) => {
            btn.addEventListener('click', () => {
                document.querySelectorAll('#manager-context-tabs .pill-tab').forEach((b) => b.classList.remove('active'));
                btn.classList.add('active');
                currentCtxFilter = btn.getAttribute('data-ctx-filter') || 'all';
                applyManagersTableFilterAndSort();
            });
        });

        const btnResetMgrFilters = document.getElementById('btn-reset-mgr-filters');
        if (btnResetMgrFilters) {
            btnResetMgrFilters.addEventListener('click', () => {
                if (searchInput) searchInput.value = '';
                if (sortSelect) sortSelect.value = 'puntos';
                currentMgrFilter = 'all';
                currentCtxFilter = 'all';
                document.querySelectorAll('#manager-status-tabs .pill-tab').forEach((b) => {
                    b.classList.toggle('active', b.getAttribute('data-mgr-filter') === 'all');
                });
                document.querySelectorAll('#manager-context-tabs .pill-tab').forEach((b) => {
                    b.classList.toggle('active', b.getAttribute('data-ctx-filter') === 'all');
                });
                applyManagersTableFilterAndSort();
            });
        }

        // Exportación CSV de las filas visibles respetando el contexto activo
        const btnExportCsv = document.getElementById('btn-export-managers-csv');
        if (btnExportCsv && tbody) {
            btnExportCsv.addEventListener('click', () => {
                const visibleRows = Array.from(tbody.querySelectorAll('.manager-row'))
                    .filter((r) => r.style.display !== 'none');

                if (!visibleRows.length) {
                    showToast('No hay mánagers visibles para exportar con este filtro');
                    return;
                }

                const escapeCsv = (val) => `"${String(val ?? '').replace(/"/g, '""')}"`;
                const headers = [
                    'Pos', 'Manager', 'Estado', 'Clubes', 'Contexto',
                    'PJ', 'Victorias', 'Empates', 'Derrotas',
                    'GF', 'GC', 'DG', 'Puntos', 'Pts/PJ', '% Victorias',
                    'Estilo Principal', 'Esquema Principal'
                ];
                const lines = [headers.map(escapeCsv).join(',')];

                visibleRows.forEach((row, index) => {
                    const mgrId = (row.getAttribute('data-mgr-id') || '').toLowerCase();
                    const m = mgrByIdMap.get(mgrId);
                    if (!m) return;
                    const s = getContextStats(m, currentCtxFilter);
                    const adn = m.adn_tactico || {};
                    const estilo = (adn.estilo_principal || {}).nombre || '-';
                    const esquema = (adn.formacion_principal || {}).esquema || '-';

                    const cols = [
                        index + 1,
                        cleanName(m.nombre),
                        m.activo ? 'En activo' : 'Sin banquillo',
                        (m.nombres_equipos || []).join(' | '),
                        currentCtxFilter,
                        s.pj,
                        s.v,
                        s.e,
                        s.d,
                        s.gf,
                        s.gc,
                        s.dg,
                        s.pts,
                        s.ppg.toFixed(2),
                        s.winrate.toFixed(1) + '%',
                        estilo,
                        esquema
                    ].map(escapeCsv);
                    lines.push(cols.join(','));
                });

                const csvContent = `\uFEFF${lines.join('\r\n')}`;
                const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
                const url = URL.createObjectURL(blob);
                const link = document.createElement('a');
                const seasonTag = (meta.temporadaId || 'temp').replace(/[^a-zA-Z0-9_-]/g, '_');
                const divTag = (meta.division || 'todas').replace(/[^a-zA-Z0-9_-]/g, '_');
                link.href = url;
                link.download = `esms_managers_${seasonTag}_div${divTag}_${currentCtxFilter}.csv`;
                document.body.appendChild(link);
                link.click();
                link.remove();
                setTimeout(() => URL.revokeObjectURL(url), 1000);
                showToast(`Exportados ${visibleRows.length} mánagers en CSV (${currentCtxFilter})`);
            });
        }

        // =====================================================================
        // 3. FILTRO DEL RADAR DE MOVIMIENTOS + ESTADO VACÍO
        // =====================================================================
        const timelineEmptyEl = document.getElementById('timeline-empty-state');
        const timelineListEl = document.getElementById('movements-timeline-list');

        function applyTimelineFilter(filterType) {
            let visibleCount = 0;
            document.querySelectorAll('#movements-timeline-list .timeline-item').forEach((item) => {
                const itemType = item.getAttribute('data-tl-type');
                const show = filterType === 'all' || itemType === filterType;
                item.style.display = show ? '' : 'none';
                if (show) visibleCount += 1;
            });
            if (timelineEmptyEl && timelineListEl) {
                timelineEmptyEl.classList.toggle('is-hidden', visibleCount > 0);
                timelineListEl.style.display = visibleCount > 0 ? '' : 'none';
            }
        }

        document.querySelectorAll('#timeline-filter-tabs [data-tl-filter]').forEach((btn) => {
            btn.addEventListener('click', () => {
                document.querySelectorAll('#timeline-filter-tabs .pill-tab').forEach((b) => b.classList.remove('active'));
                btn.classList.add('active');
                applyTimelineFilter(btn.getAttribute('data-tl-filter') || 'all');
            });
        });

        const btnResetTl = document.getElementById('btn-reset-tl-filters');
        if (btnResetTl) {
            btnResetTl.addEventListener('click', () => {
                const allBtn = document.querySelector('#timeline-filter-tabs [data-tl-filter="all"]');
                if (allBtn) allBtn.click();
            });
        }

        // =====================================================================
        // 4. FILTRO DEL MAPA DE BANQUILLOS POR CLUB + ESTADO VACÍO
        // =====================================================================
        const clubsGridEl = document.getElementById('clubs-directory-grid');
        const clubsEmptyEl = document.getElementById('clubs-empty-state');

        function applyClubFilter(tab) {
            let visibleCount = 0;
            document.querySelectorAll('#clubs-directory-grid .club-card').forEach((card) => {
                const div = card.getAttribute('data-division');
                const isFree = card.getAttribute('data-free') === '1';
                const hasChanges = card.getAttribute('data-changes') === '1';
                const status = card.getAttribute('data-status') || 'estable';
                let show = true;
                if (tab === 'div1') show = div === '1';
                else if (tab === 'div2') show = div === '2';
                else if (tab === 'hot') show = status === 'en_racha';
                else if (tab === 'pressure') show = status === 'bajo_presion';
                else if (tab === 'free') show = isFree;
                else if (tab === 'changes') show = hasChanges;

                card.style.display = show ? '' : 'none';
                if (show) visibleCount += 1;
            });
            if (clubsEmptyEl && clubsGridEl) {
                clubsEmptyEl.classList.toggle('is-hidden', visibleCount > 0);
                clubsGridEl.style.display = visibleCount > 0 ? '' : 'none';
            }
        }

        document.querySelectorAll('#club-filter-tabs [data-club-tab]').forEach((btn) => {
            btn.addEventListener('click', () => {
                document.querySelectorAll('#club-filter-tabs .pill-tab').forEach((b) => b.classList.remove('active'));
                btn.classList.add('active');
                applyClubFilter(btn.getAttribute('data-club-tab') || 'all');
            });
        });

        const btnResetClubs = document.getElementById('btn-reset-club-filters');
        if (btnResetClubs) {
            btnResetClubs.addEventListener('click', () => {
                const allBtn = document.querySelector('#club-filter-tabs [data-club-tab="all"]');
                if (allBtn) allBtn.click();
            });
        }

        // =====================================================================
        // 5. MODAL ACCESIBLE DE DOSSIER TÁCTICO DEL MANAGER
        // =====================================================================
        const modalEl = document.getElementById('manager-profile-modal');
        const modalBodyEl = document.getElementById('mp-modal-body');
        const modalNameEl = document.getElementById('mp-modal-name');
        const modalClubsEl = document.getElementById('mp-modal-clubs');
        const modalCrestEl = document.getElementById('mp-modal-crest');
        const modalRankEl = document.getElementById('mp-modal-rank');
        const modalStatusEl = document.getElementById('mp-modal-status');
        const btnCloseModal = document.getElementById('mp-close-btn');
        const btnPrevMgr = document.getElementById('mp-prev-btn');
        const btnNextMgr = document.getElementById('mp-next-btn');
        const btnModalH2H = document.getElementById('mp-h2h-btn');
        let currentModalIdx = -1;
        let lastFocusedTrigger = null;

        function renderManagerModalByIndex(idx) {
            if (!modalEl || !modalBodyEl || !allManagersData.length) return;
            const total = allManagersData.length;
            currentModalIdx = ((idx % total) + total) % total;
            const m = allManagersData[currentModalIdx];

            if (modalCrestEl) {
                modalCrestEl.dataset.fallbackApplied = '0';
                modalCrestEl.src = m.escudo_principal || DEFAULT_CREST_SVG;
            }
            if (modalRankEl) modalRankEl.textContent = `#${String(currentModalIdx + 1).padStart(2, '0')} RÁNKING GENERAL`;
            if (modalStatusEl) {
                modalStatusEl.textContent = m.activo ? 'En activo' : 'Sin banquillo actual';
                modalStatusEl.classList.toggle('inactive', !m.activo);
            }
            if (modalNameEl) modalNameEl.textContent = cleanName(m.nombre);
            if (modalClubsEl) {
                const clubsStr = (m.nombres_equipos || []).join(' · ') || 'Sin equipo';
                modalClubsEl.textContent = `${clubsStr} — ${m.partidos} partidos oficiales dirigidos`;
            }
            if (btnModalH2H) {
                btnModalH2H.setAttribute('data-mgr-target', m.id || '');
            }

            const adn = m.adn_tactico || {};
            const estTop = adn.estilo_principal || { codigo: 'N', nombre: 'Normal', porcentaje: 100, puntos_partido: m.puntos_partido };
            const formTop = adn.formacion_principal || { esquema: '4-4-2', porcentaje: 100, puntos_partido: m.puntos_partido };
            const estilosList = adn.estilos || [];
            const formacionesList = adn.formaciones || [];
            const met = m.metricas_avanzadas || {};
            const ctx = m.desglose_contexto || {};
            const loc = ctx.local || { pj: 0, v: 0, e: 0, d: 0, gf: 0, gc: 0, pts: 0, ppg: 0, winrate: 0 };
            const vis = ctx.visitante || { pj: 0, v: 0, e: 0, d: 0, gf: 0, gc: 0, pts: 0, ppg: 0, winrate: 0 };
            const lig = ctx.liga || { pj: 0, v: 0, e: 0, d: 0, gf: 0, gc: 0, pts: 0, ppg: 0, winrate: 0 };
            const cop = ctx.copas || { pj: 0, v: 0, e: 0, d: 0, gf: 0, gc: 0, pts: 0, ppg: 0, winrate: 0 };
            const ultimos = m.ultimos_partidos || [];

            const estilosHTML = estilosList.map((e) => `
                <div class="mp-tactic-row">
                    <div class="mp-tactic-row-top">
                        <span>
                            <span class="adn-style-tag st-${escapeHtml(e.codigo)} mr">${escapeHtml(e.codigo)}</span>
                            ${escapeHtml(e.nombre)}
                        </span>
                        <span class="mono" style="color:var(--ink-muted);">
                            ${e.usos} PJ (${e.porcentaje}%) · <strong style="color:var(--ink-primary);">${Number(e.puntos_partido || 0).toFixed(2)} pts/p</strong>
                        </span>
                    </div>
                    <div class="mp-tactic-bar-bg">
                        <div class="mp-tactic-bar-fill" style="width:${e.porcentaje}%;"></div>
                    </div>
                </div>
            `).join('');

            const formacionesHTML = formacionesList.map((f) => `
                <div class="mp-tactic-row">
                    <div class="mp-tactic-row-top">
                        <span class="mono" style="color:var(--indigo);">${escapeHtml(f.esquema)}</span>
                        <span class="mono" style="color:var(--ink-muted);">
                            ${f.victorias}V-${f.empates}E-${f.derrotas}D (${f.usos} PJ) · <strong style="color:var(--ink-primary);">${Number(f.puntos_partido || 0).toFixed(2)} pts/p</strong>
                        </span>
                    </div>
                    <div class="mp-tactic-bar-bg">
                        <div class="mp-tactic-bar-fill indigo" style="width:${f.porcentaje}%;"></div>
                    </div>
                </div>
            `).join('');

            const ultimosHTML = ultimos.length ? ultimos.map((p) => `
                <div class="mp-match-item">
                    <div class="mp-match-left">
                        <span class="mp-match-res res-${escapeHtml(p.resultado)}">${escapeHtml(p.resultado)}</span>
                        <div class="mp-match-info">
                            <div class="mp-match-teams">
                                ${escapeHtml(p.club_nombre)} <span class="mp-match-score">${p.gf} - ${p.gc}</span> ${escapeHtml(p.rival_nombre)}
                            </div>
                            <div class="mp-match-sub">
                                ${escapeHtml(p.competicion)}${p.ronda ? ' · ' + escapeHtml(p.ronda) : ''} · ${escapeHtml(p.condicion)}${p.fecha ? ' · ' + escapeHtml(p.fecha) : ''}
                            </div>
                        </div>
                    </div>
                    <div class="mp-match-right">
                        <span class="mp-match-tactic">${escapeHtml(p.tactica)}</span>
                        <div class="mp-match-sub" style="margin-top:2px;">${p.posesion}% pos · ${p.ocasiones} ocas.</div>
                    </div>
                </div>
            `).join('') : '<div class="muted-dash">No hay partidos registrados.</div>';

            modalBodyEl.innerHTML = `
                <div class="mp-kpi-strip">
                    <div class="mp-kpi-box">
                        <div class="mp-kpi-lbl">Puntos y Ritmo</div>
                        <div class="mp-kpi-val">${m.puntos} pts</div>
                        <div class="mp-kpi-sub sky">${m.puntos_partido.toFixed(2)} Pts / PJ</div>
                    </div>
                    <div class="mp-kpi-box">
                        <div class="mp-kpi-lbl">Balance & % Vict.</div>
                        <div class="mp-kpi-val">${m.porcentaje_victorias.toFixed(1)}%</div>
                        <div class="mp-kpi-sub">${m.victorias}V · ${m.empates}E · ${m.derrotas}D</div>
                    </div>
                    <div class="mp-kpi-box">
                        <div class="mp-kpi-lbl">Posesión Media</div>
                        <div class="mp-kpi-val">${(met.posesion_media || 50).toFixed(1)}%</div>
                        <div class="mp-kpi-sub">${(met.pases_clave_media || 0).toFixed(1)} pases clave / PJ</div>
                    </div>
                    <div class="mp-kpi-box">
                        <div class="mp-kpi-lbl">Caudal Ofensivo</div>
                        <div class="mp-kpi-val">${(met.goles_favor_media || 0).toFixed(2)} GF/p</div>
                        <div class="mp-kpi-sub">${(met.ocasiones_media || 0).toFixed(1)} ocas./p (${(met.conversion_pct || 0).toFixed(1)}% conv.)</div>
                    </div>
                    <div class="mp-kpi-box">
                        <div class="mp-kpi-lbl">Solidez Defensiva</div>
                        <div class="mp-kpi-val emerald"><i class="fa-solid fa-shield-halved"></i> ${met.porterias_cero || 0} CS</div>
                        <div class="mp-kpi-sub">${(met.porterias_cero_pct || 0).toFixed(1)}% imbatido · ${(met.goles_contra_media || 0).toFixed(2)} GC/p</div>
                    </div>
                    <div class="mp-kpi-box">
                        <div class="mp-kpi-lbl">Puntería & Disciplina</div>
                        <div class="mp-kpi-val">${(met.punteria_pct || 0).toFixed(1)}%</div>
                        <div class="mp-kpi-sub">${(met.puerta_media || 0).toFixed(1)} a puerta/p · ${met.amarillas_total || 0} <span class="card-dot yellow"></span> ${met.rojas_total || 0} <span class="card-dot red"></span></div>
                    </div>
                </div>

                <div class="mp-grid-2col">
                    <div class="mp-card">
                        <h3 class="mp-card-title">
                            <span><i class="fa-solid fa-chess-board" style="color:var(--sky);"></i> ADN Táctico ESMS</span>
                            <span class="mp-card-sub">Esquemas y Estilos</span>
                        </h3>
                        <div class="mp-adn-highlight">
                            <div class="mp-adn-hero-box">
                                <div class="mp-adn-hero-kicker">Estilo Predilecto</div>
                                <div class="mp-adn-hero-main">${escapeHtml(estTop.codigo)} · ${escapeHtml(estTop.nombre)}</div>
                                <div class="mp-adn-hero-meta">${estTop.porcentaje}% de los partidos · ${Number(estTop.puntos_partido || 0).toFixed(2)} Pts/PJ</div>
                            </div>
                            <div class="mp-adn-hero-box alt">
                                <div class="mp-adn-hero-kicker">Esquema Base</div>
                                <div class="mp-adn-hero-main mono">${escapeHtml(formTop.esquema)}</div>
                                <div class="mp-adn-hero-meta">${formTop.porcentaje}% de uso · ${Number(formTop.puntos_partido || 0).toFixed(2)} Pts/PJ</div>
                            </div>
                        </div>

                        <div class="mp-subblock-label">Desglose por Estilo de Juego</div>
                        <div class="mp-tactic-list mb">${estilosHTML}</div>

                        <div class="mp-subblock-label">Formaciones Más Utilizadas</div>
                        <div class="mp-tactic-list">${formacionesHTML}</div>
                    </div>

                    <div class="mp-card">
                        <h3 class="mp-card-title">
                            <span><i class="fa-solid fa-sliders" style="color:var(--emerald);"></i> Rendimiento por Contexto</span>
                            <span class="mp-card-sub">Casa / Fuera & Torneos</span>
                        </h3>

                        <div class="mp-splits-grid">
                            <div class="mp-split-card">
                                <div class="mp-split-head">
                                    <span><i class="fa-solid fa-house" style="color:var(--sky);"></i> Como Local</span>
                                    <span>${loc.pj} PJ</span>
                                </div>
                                <div class="mp-split-main">
                                    <span class="mp-split-ppg">${loc.ppg.toFixed(2)} <small>Pts/PJ</small></span>
                                    <span class="mp-split-record">${loc.v}V-${loc.e}E-${loc.d}D (${loc.gf}:${loc.gc})</span>
                                </div>
                                <div class="mp-tactic-bar-bg">
                                    <div class="mp-tactic-bar-fill emerald" style="width:${loc.winrate}%;"></div>
                                </div>
                                <div class="mp-split-foot">${loc.winrate}% victorias en casa · ${loc.pts} pts</div>
                            </div>

                            <div class="mp-split-card">
                                <div class="mp-split-head">
                                    <span><i class="fa-solid fa-plane-departure" style="color:var(--indigo);"></i> Como Visitante</span>
                                    <span>${vis.pj} PJ</span>
                                </div>
                                <div class="mp-split-main">
                                    <span class="mp-split-ppg">${vis.ppg.toFixed(2)} <small>Pts/PJ</small></span>
                                    <span class="mp-split-record">${vis.v}V-${vis.e}E-${vis.d}D (${vis.gf}:${vis.gc})</span>
                                </div>
                                <div class="mp-tactic-bar-bg">
                                    <div class="mp-tactic-bar-fill indigo" style="width:${vis.winrate}%;"></div>
                                </div>
                                <div class="mp-split-foot">${vis.winrate}% victorias fuera · ${vis.pts} pts</div>
                            </div>

                            <div class="mp-split-card">
                                <div class="mp-split-head">
                                    <span><i class="fa-solid fa-trophy" style="color:var(--amber);"></i> En Liga Regular</span>
                                    <span>${lig.pj} PJ</span>
                                </div>
                                <div class="mp-split-main">
                                    <span class="mp-split-ppg">${lig.ppg.toFixed(2)} <small>Pts/PJ</small></span>
                                    <span class="mp-split-record">${lig.v}V-${lig.e}E-${lig.d}D (${lig.gf}:${lig.gc})</span>
                                </div>
                                <div class="mp-split-foot">${lig.pts} puntos ligueros (${lig.winrate}% V)</div>
                            </div>

                            <div class="mp-split-card">
                                <div class="mp-split-head">
                                    <span><i class="fa-solid fa-medal" style="color:var(--crimson);"></i> En Copas Nacionales</span>
                                    <span>${cop.pj} PJ</span>
                                </div>
                                <div class="mp-split-main">
                                    <span class="mp-split-ppg">${cop.ppg.toFixed(2)} <small>Pts/PJ</small></span>
                                    <span class="mp-split-record">${cop.v}V-${cop.e}E-${cop.d}D (${cop.gf}:${cop.gc})</span>
                                </div>
                                <div class="mp-split-foot">Copa del Rey / Federación / Supercopa (${cop.winrate}% V)</div>
                            </div>
                        </div>

                        <div class="mp-subblock-label">Índices de Fiabilidad Táctica</div>
                        <div class="mp-tactic-list">
                            <div class="mp-tactic-row">
                                <div class="mp-tactic-row-top">
                                    <span>Eficacia Ofensiva (Partidos marcando gol)</span>
                                    <span class="mono">${met.partidos_marcando || 0}/${m.partidos} (${(met.partidos_marcando_pct || 0).toFixed(1)}%)</span>
                                </div>
                                <div class="mp-tactic-bar-bg">
                                    <div class="mp-tactic-bar-fill emerald" style="width:${met.partidos_marcando_pct || 0}%;"></div>
                                </div>
                            </div>
                            <div class="mp-tactic-row">
                                <div class="mp-tactic-row-top">
                                    <span>Cerrojo Defensivo (Porterías a cero)</span>
                                    <span class="mono">${met.porterias_cero || 0}/${m.partidos} (${(met.porterias_cero_pct || 0).toFixed(1)}%)</span>
                                </div>
                                <div class="mp-tactic-bar-bg">
                                    <div class="mp-tactic-bar-fill" style="width:${met.porterias_cero_pct || 0}%;"></div>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>

                <div class="mp-card">
                    <h3 class="mp-card-title">
                        <span><i class="fa-solid fa-clock-rotate-left" style="color:var(--indigo);"></i> Últimos Encuentros Dirigidos</span>
                        <span class="mp-card-sub">Marcador, Táctica y Telemetría por Partido</span>
                    </h3>
                    <div class="mp-matches-grid">${ultimosHTML}</div>
                </div>
            `;

            const wasOpen = modalEl.classList.contains('is-open');
            modalEl.classList.add('is-open');
            modalEl.setAttribute('aria-hidden', 'false');
            document.body.style.overflow = 'hidden';
            if (!wasOpen && btnCloseModal) {
                requestAnimationFrame(() => btnCloseModal.focus({ preventScroll: true }));
            }
        }

        function openManagerDossier(managerId, triggerEl = null) {
            if (!managerId || !allManagersData.length) return;
            const target = String(managerId).toLowerCase();
            const idx = allManagersData.findIndex((m) => String(m.id || '').toLowerCase() === target);
            if (idx === -1) return;
            lastFocusedTrigger = triggerEl || document.activeElement;
            renderManagerModalByIndex(idx);
        }

        function closeManagerModal() {
            if (!modalEl) return;
            modalEl.classList.remove('is-open');
            modalEl.setAttribute('aria-hidden', 'true');
            document.body.style.overflow = '';
            if (lastFocusedTrigger && typeof lastFocusedTrigger.focus === 'function') {
                lastFocusedTrigger.focus({ preventScroll: true });
                lastFocusedTrigger = null;
            }
        }

        if (btnCloseModal) btnCloseModal.addEventListener('click', closeManagerModal);
        if (btnPrevMgr) btnPrevMgr.addEventListener('click', () => renderManagerModalByIndex(currentModalIdx - 1));
        if (btnNextMgr) btnNextMgr.addEventListener('click', () => renderManagerModalByIndex(currentModalIdx + 1));

        document.addEventListener('keydown', (event) => {
            if (!modalEl || !modalEl.classList.contains('is-open')) return;
            if (event.key === 'Escape') closeManagerModal();
            else if (event.key === 'ArrowLeft') renderManagerModalByIndex(currentModalIdx - 1);
            else if (event.key === 'ArrowRight') renderManagerModalByIndex(currentModalIdx + 1);
        });

        // =====================================================================
        // 6. COMPARADOR CARA A CARA (H2H) + BUSCADOR RÁPIDO EN SELECTORES
        // =====================================================================
        const selectA = document.getElementById('h2h-select-a');
        const selectB = document.getElementById('h2h-select-b');
        const filterInputA = document.getElementById('h2h-filter-a');
        const filterInputB = document.getElementById('h2h-filter-b');
        const crestA = document.getElementById('h2h-crest-a');
        const crestB = document.getElementById('h2h-crest-b');
        const subA = document.getElementById('h2h-sub-a');
        const subB = document.getElementById('h2h-sub-b');
        const swapBtn = document.getElementById('h2h-swap-btn');
        const mirrorContainer = document.getElementById('h2h-mirror-container');
        const radarCanvas = document.getElementById('h2hRadarChart');
        const verdictBox = document.getElementById('h2h-verdict-box');
        const scoreboardEl = document.getElementById('h2h-scoreboard');
        const clashesListEl = document.getElementById('h2h-clashes-list');
        const clashesBadgeEl = document.getElementById('h2h-clashes-badge');
        let h2hRadarInstance = null;

        function populateH2HSelect(selectEl, query, selectedId, defaultIdx = 0) {
            if (!selectEl || !allManagersData.length) return;
            const normQuery = (query || '').trim().toLowerCase();
            const entries = allManagersData
                .map((m, idx) => ({ m, idx }))
                .filter(({ m }) => {
                    if (!normQuery) return true;
                    const haystack = `${cleanName(m.nombre)} ${(m.nombres_equipos || []).join(' ')}`.toLowerCase();
                    return haystack.includes(normQuery);
                });

            if (!entries.length) {
                selectEl.innerHTML = '<option value="">Sin coincidencias...</option>';
                return;
            }

            selectEl.innerHTML = entries.map(({ m, idx }) => {
                const rankLabel = `#${String(idx + 1).padStart(2, '0')}`;
                const clubs = (m.nombres_equipos || []).join(', ');
                return `<option value="${escapeHtml(m.id)}">${rankLabel} · ${escapeHtml(cleanName(m.nombre))} (${escapeHtml(clubs)})</option>`;
            }).join('');

            const hasSelected = selectedId && entries.some(({ m }) => String(m.id).toLowerCase() === String(selectedId).toLowerCase());
            if (hasSelected) {
                selectEl.value = entries.find(({ m }) => String(m.id).toLowerCase() === String(selectedId).toLowerCase()).m.id;
            } else if (!normQuery && allManagersData[defaultIdx]) {
                selectEl.value = allManagersData[defaultIdx].id;
            } else {
                selectEl.value = entries[0].m.id;
            }
        }

        function findMgrById(id) {
            return mgrByIdMap.get(String(id || '').toLowerCase()) || allManagersData[0];
        }

        function renderHeadToHead() {
            if (!selectA || !selectB || allManagersData.length < 2) return;
            const mgrA = findMgrById(selectA.value);
            const mgrB = findMgrById(selectB.value);
            if (!mgrA || !mgrB) return;

            const nameA = cleanName(mgrA.nombre);
            const nameB = cleanName(mgrB.nombre);
            const metA = mgrA.metricas_avanzadas || {};
            const metB = mgrB.metricas_avanzadas || {};
            const adnA = mgrA.adn_tactico || {};
            const adnB = mgrB.adn_tactico || {};

            if (crestA) {
                crestA.dataset.fallbackApplied = '0';
                crestA.src = mgrA.escudo_principal || DEFAULT_CREST_SVG;
            }
            if (crestB) {
                crestB.dataset.fallbackApplied = '0';
                crestB.src = mgrB.escudo_principal || DEFAULT_CREST_SVG;
            }

            const formA = (adnA.formacion_principal || {}).esquema || '4-4-2';
            const estA = (adnA.estilo_principal || {}).codigo || 'N';
            const formB = (adnB.formacion_principal || {}).esquema || '4-4-2';
            const estB = (adnB.estilo_principal || {}).codigo || 'N';

            if (subA) {
                subA.innerHTML = `
                    <span>${escapeHtml((mgrA.nombres_equipos || []).join(', '))}</span>
                    <span>· <strong>${mgrA.puntos} pts</strong> (${mgrA.puntos_partido.toFixed(2)}/pj)</span>
                    <span>· ADN: <strong>${escapeHtml(formA)} ${escapeHtml(estA)}</strong></span>
                `;
            }
            if (subB) {
                subB.innerHTML = `
                    <span>ADN: <strong>${escapeHtml(formB)} ${escapeHtml(estB)}</strong> ·</span>
                    <span><strong>${mgrB.puntos} pts</strong> (${mgrB.puntos_partido.toFixed(2)}/pj) ·</span>
                    <span>${escapeHtml((mgrB.nombres_equipos || []).join(', '))}</span>
                `;
            }

            const metricsSpec = [
                { label: 'Puntos Totales', valA: mgrA.puntos, valB: mgrB.puntos, fmtA: `${mgrA.puntos} pts`, fmtB: `${mgrB.puntos} pts`, higherWins: true },
                { label: 'Media Puntos / PJ', valA: mgrA.puntos_partido, valB: mgrB.puntos_partido, fmtA: mgrA.puntos_partido.toFixed(2), fmtB: mgrB.puntos_partido.toFixed(2), higherWins: true },
                { label: '% de Victorias', valA: mgrA.porcentaje_victorias, valB: mgrB.porcentaje_victorias, fmtA: `${mgrA.porcentaje_victorias.toFixed(1)}%`, fmtB: `${mgrB.porcentaje_victorias.toFixed(1)}%`, higherWins: true },
                { label: 'Goles a Favor / PJ', valA: metA.goles_favor_media || 0, valB: metB.goles_favor_media || 0, fmtA: (metA.goles_favor_media || 0).toFixed(2), fmtB: (metB.goles_favor_media || 0).toFixed(2), higherWins: true },
                { label: 'Goles Encajados / PJ (Menor es mejor)', valA: metA.goles_contra_media || 0, valB: metB.goles_contra_media || 0, fmtA: (metA.goles_contra_media || 0).toFixed(2), fmtB: (metB.goles_contra_media || 0).toFixed(2), higherWins: false },
                { label: '% Porterías a Cero (Imbatibilidad)', valA: metA.porterias_cero_pct || 0, valB: metB.porterias_cero_pct || 0, fmtA: `${(metA.porterias_cero_pct || 0).toFixed(1)}% (${metA.porterias_cero || 0})`, fmtB: `${(metB.porterias_cero_pct || 0).toFixed(1)}% (${metB.porterias_cero || 0})`, higherWins: true },
                { label: 'Posesión Media & Ocasiones/PJ', valA: metA.posesion_media || 50, valB: metB.posesion_media || 50, fmtA: `${(metA.posesion_media || 50).toFixed(1)}% · ${(metA.ocasiones_media || 0).toFixed(1)} oc.`, fmtB: `${(metB.posesion_media || 50).toFixed(1)}% · ${(metB.ocasiones_media || 0).toFixed(1)} oc.`, higherWins: true }
            ];

            let winsMetricA = 0;
            let winsMetricB = 0;

            if (mirrorContainer) {
                mirrorContainer.innerHTML = metricsSpec.map((item) => {
                    const sum = (item.valA + item.valB) || 1;
                    const pctA = Math.max(8, Math.min(92, (item.valA / sum) * 100));
                    const pctB = 100 - pctA;
                    const aWins = item.higherWins ? (item.valA > item.valB) : (item.valA < item.valB);
                    const bWins = item.higherWins ? (item.valB > item.valA) : (item.valB < item.valA);
                    if (aWins) winsMetricA += 1;
                    if (bWins) winsMetricB += 1;

                    return `
                        <div class="h2h-mirror-item">
                            <div class="h2h-mirror-top">
                                <span class="h2h-val-a ${aWins ? 'h2h-val-win' : ''}">${item.fmtA}</span>
                                <span class="h2h-metric-name">${item.label}</span>
                                <span class="h2h-val-b ${bWins ? 'h2h-val-win' : ''}">${item.fmtB}</span>
                            </div>
                            <div class="h2h-tug-track">
                                <div class="h2h-tug-a" style="width:${pctA}%;"></div>
                                <div class="h2h-tug-b" style="width:${pctB}%;"></div>
                            </div>
                        </div>
                    `;
                }).join('');
            }

            const normRadar = (m, met) => [
                Math.min(100, Math.round((m.puntos_partido / 3.0) * 100)),
                Math.min(100, Math.round(m.porcentaje_victorias || 0)),
                Math.min(100, Math.round(((met.goles_favor_media || 0) / 3.2) * 100)),
                Math.min(100, Math.round(met.porterias_cero_pct || 0)),
                Math.min(100, Math.round(met.posesion_media || 50)),
                Math.min(100, Math.round(((met.ocasiones_media || 0) / 18.0) * 100))
            ];

            if (radarCanvas && window.Chart) {
                if (h2hRadarInstance) h2hRadarInstance.destroy();
                h2hRadarInstance = new Chart(radarCanvas, {
                    type: 'radar',
                    data: {
                        labels: ['Pts/PJ', '% Vict.', 'Ataque (GF/p)', 'Cerrojo (% CS)', 'Posesión', 'Ocasiones/p'],
                        datasets: [
                            {
                                label: nameA,
                                data: normRadar(mgrA, metA),
                                backgroundColor: 'rgba(2, 132, 199, 0.22)',
                                borderColor: '#0284c7',
                                pointBackgroundColor: '#0284c7',
                                borderWidth: 2.2
                            },
                            {
                                label: nameB,
                                data: normRadar(mgrB, metB),
                                backgroundColor: 'rgba(245, 158, 11, 0.22)',
                                borderColor: '#d97706',
                                pointBackgroundColor: '#d97706',
                                borderWidth: 2.2
                            }
                        ]
                    },
                    options: {
                        maintainAspectRatio: false,
                        responsive: true,
                        scales: {
                            r: {
                                min: 0,
                                max: 100,
                                ticks: { display: false, stepSize: 25 },
                                grid: { color: '#e2e8f0' },
                                angleLines: { color: '#e2e8f0' },
                                pointLabels: { font: { family: 'Inter', size: 10, weight: 800 }, color: '#334155' }
                            }
                        },
                        plugins: {
                            legend: {
                                position: 'bottom',
                                labels: { usePointStyle: true, boxWidth: 8, font: { family: 'Inter', size: 11, weight: 800 } }
                            }
                        }
                    }
                });
            }

            if (verdictBox) {
                if (mgrA.id === mgrB.id) {
                    verdictBox.innerHTML = '<i class="fa-solid fa-circle-info" style="color:var(--sky);"></i> Selecciona un segundo entrenador distinto para contrastar ambos perfiles tácticos.';
                } else {
                    const leaderName = winsMetricA > winsMetricB ? nameA : (winsMetricB > winsMetricA ? nameB : 'Igualdad técnica');
                    const scoreMetrics = `${Math.max(winsMetricA, winsMetricB)} de 7 apartados`;
                    verdictBox.innerHTML = `
                        <strong><i class="fa-solid fa-clipboard-check" style="color:var(--indigo);"></i> Síntesis del cruce:</strong>
                        <strong>${escapeHtml(leaderName)}</strong> se impone en <strong>${scoreMetrics}</strong> estadísticos.
                        ${escapeHtml(nameA)} apuesta por <strong>${escapeHtml(formA)} (${escapeHtml(estA)})</strong> con ${(metA.posesion_media || 50).toFixed(1)}% de posesión, mientras que ${escapeHtml(nameB)} emplea <strong>${escapeHtml(formB)} (${escapeHtml(estB)})</strong> con ${(metB.posesion_media || 50).toFixed(1)}%.
                    `;
                }
            }

            const idA = String(mgrA.id || '').toLowerCase();
            const idB = String(mgrB.id || '').toLowerCase();
            const clashes = duelosData.filter((d) =>
                (d.manager_local_id === idA && d.manager_visitante_id === idB) ||
                (d.manager_local_id === idB && d.manager_visitante_id === idA)
            );

            let winsA = 0;
            let draws = 0;
            let winsB = 0;
            let goalsA = 0;
            let goalsB = 0;
            clashes.forEach((c) => {
                const aIsLocal = c.manager_local_id === idA;
                const gA = aIsLocal ? c.goles_local : c.goles_visitante;
                const gB = aIsLocal ? c.goles_visitante : c.goles_local;
                goalsA += gA;
                goalsB += gB;
                if (gA > gB) winsA += 1;
                else if (gB > gA) winsB += 1;
                else draws += 1;
            });

            if (clashesBadgeEl) {
                clashesBadgeEl.textContent = `${clashes.length} ${clashes.length === 1 ? 'duelo directo' : 'duelos directos'}`;
            }

            if (scoreboardEl) {
                scoreboardEl.innerHTML = `
                    <div class="h2h-score-pill side-a">
                        <div class="h2h-score-num">${winsA}</div>
                        <div class="h2h-score-lbl">Vict. ${escapeHtml(nameA)} (${goalsA}G)</div>
                    </div>
                    <div class="h2h-score-pill side-d">
                        <div class="h2h-score-num">${draws}</div>
                        <div class="h2h-score-lbl">Empates</div>
                    </div>
                    <div class="h2h-score-pill side-b">
                        <div class="h2h-score-num">${winsB}</div>
                        <div class="h2h-score-lbl">Vict. ${escapeHtml(nameB)} (${goalsB}G)</div>
                    </div>
                `;
            }

            if (clashesListEl) {
                if (!clashes.length) {
                    clashesListEl.innerHTML = `
                        <div class="h2h-clashes-empty">
                            <i class="fa-solid fa-calendar-xmark"></i>
                            No constan enfrentamientos directos en acta oficial entre <strong>${escapeHtml(nameA)}</strong> y <strong>${escapeHtml(nameB)}</strong> en esta selección.
                        </div>
                    `;
                } else {
                    clashesListEl.innerHTML = clashes.map((c) => `
                        <div class="h2h-clash-card">
                            <div class="h2h-clash-top">
                                <span>${escapeHtml(c.competicion)}${c.ronda ? ' · ' + escapeHtml(c.ronda) : ''}</span>
                                <span>${escapeHtml(c.fecha || 'Acta oficial')}</span>
                            </div>
                            <div class="h2h-clash-main">
                                <span class="h2h-clash-side">
                                    <strong>${escapeHtml(cleanName(c.manager_local))}</strong> <small>(${escapeHtml(c.local_club)})</small>
                                </span>
                                <span class="h2h-clash-score">${c.goles_local} - ${c.goles_visitante}</span>
                                <span class="h2h-clash-side is-right">
                                    <small>(${escapeHtml(c.visitante_club)})</small> <strong>${escapeHtml(cleanName(c.manager_visitante))}</strong>
                                </span>
                            </div>
                            <div class="h2h-clash-top">
                                <span>Táctica: ${escapeHtml(c.tactica_local)} (${c.posesion_local}% pos)</span>
                                <span>Táctica: ${escapeHtml(c.tactica_visitante)} (${c.posesion_visitante}% pos)</span>
                            </div>
                        </div>
                    `).join('');
                }
            }
        }

        function sendManagerToH2H(mgrId) {
            if (!selectA || !selectB || !mgrId) return;
            const normTarget = String(mgrId).toLowerCase();
            if (filterInputB) {
                filterInputB.value = '';
                populateH2HSelect(selectB, '', null, 1);
            }
            if (String(selectA.value || '').toLowerCase() === normTarget && allManagersData.length > 1) {
                const alt = allManagersData.find((item) => String(item.id || '').toLowerCase() !== normTarget);
                selectB.value = alt ? alt.id : allManagersData[1].id;
            } else {
                const match = mgrByIdMap.get(normTarget);
                selectB.value = match ? match.id : mgrId;
            }
            renderHeadToHead();
            const h2hSec = document.getElementById('h2h-comparator-section');
            if (h2hSec) h2hSec.scrollIntoView({ behavior: 'smooth', block: 'start' });
            const mgr = findMgrById(mgrId);
            if (mgr) showToast(`${cleanName(mgr.nombre)} cargado en Comparador Cara a Cara`);
        }

        if (selectA && selectB && allManagersData.length >= 2) {
            populateH2HSelect(selectA, '', allManagersData[0].id, 0);
            populateH2HSelect(selectB, '', allManagersData[1].id, 1);
            renderHeadToHead();

            selectA.addEventListener('change', renderHeadToHead);
            selectB.addEventListener('change', renderHeadToHead);

            if (filterInputA) {
                filterInputA.addEventListener('input', () => {
                    populateH2HSelect(selectA, filterInputA.value, selectA.value, 0);
                    renderHeadToHead();
                });
            }
            if (filterInputB) {
                filterInputB.addEventListener('input', () => {
                    populateH2HSelect(selectB, filterInputB.value, selectB.value, 1);
                    renderHeadToHead();
                });
            }

            if (swapBtn) {
                swapBtn.addEventListener('click', () => {
                    const tmpA = selectA.value;
                    const tmpB = selectB.value;
                    if (filterInputA) filterInputA.value = '';
                    if (filterInputB) filterInputB.value = '';
                    populateH2HSelect(selectA, '', tmpB, 0);
                    populateH2HSelect(selectB, '', tmpA, 1);
                    renderHeadToHead();
                });
            }

            document.querySelectorAll('[data-rivalry-a]').forEach((chip) => {
                chip.addEventListener('click', () => {
                    const rivA = chip.getAttribute('data-rivalry-a');
                    const rivB = chip.getAttribute('data-rivalry-b');
                    if (filterInputA) filterInputA.value = '';
                    if (filterInputB) filterInputB.value = '';
                    populateH2HSelect(selectA, '', rivA, 0);
                    populateH2HSelect(selectB, '', rivB, 1);
                    renderHeadToHead();
                });
            });
        }

        if (btnModalH2H) {
            btnModalH2H.addEventListener('click', () => {
                const mgrTarget = btnModalH2H.getAttribute('data-mgr-target');
                closeManagerModal();
                sendManagerToH2H(mgrTarget);
            });
        }

        // =====================================================================
        // 7. DELEGACIÓN GLOBAL DE CLICS Y TECLADO (MODAL / ACORDEÓN / H2H)
        // =====================================================================
        document.addEventListener('click', (event) => {
            const sendH2hBtn = event.target.closest('[data-send-h2h]');
            if (sendH2hBtn) {
                event.stopPropagation();
                sendManagerToH2H(sendH2hBtn.getAttribute('data-send-h2h'));
                return;
            }

            const openTrigger = event.target.closest('[data-open-manager]');
            if (openTrigger) {
                event.stopPropagation();
                openManagerDossier(openTrigger.getAttribute('data-open-manager'), openTrigger);
                return;
            }

            if (event.target === modalEl) {
                closeManagerModal();
                return;
            }

            const toggleInlineTrigger = event.target.closest('[data-toggle-inline]');
            if (toggleInlineTrigger && tbody) {
                const mgrId = toggleInlineTrigger.getAttribute('data-toggle-inline');
                const mainRow = tbody.querySelector(`.manager-row[data-mgr-id="${CSS.escape(mgrId)}"]`);
                if (!mainRow) return;
                const detailRow = ensureInlineDetailRow(mainRow, mgrId);
                const btn = mainRow.querySelector('.btn-toggle-inline');
                if (detailRow) {
                    const isOpen = detailRow.classList.toggle('is-open');
                    mainRow.classList.toggle('is-expanded-row', isOpen);
                    if (btn) {
                        btn.classList.toggle('is-expanded', isOpen);
                        btn.setAttribute('aria-expanded', String(isOpen));
                    }
                }
            }
        });

        document.addEventListener('keydown', (event) => {
            if (event.key !== 'Enter' && event.key !== ' ') return;
            const podiumCard = event.target.closest('.podium-card[data-open-manager]');
            if (!podiumCard) return;
            event.preventDefault();
            openManagerDossier(podiumCard.getAttribute('data-open-manager'), podiumCard);
        });
    });
})();
