/* ==========================================================================
   Visual ESMS ADMIN — CONTROLADOR DE GESTIÓN DE COMPETICIONES Y PLANTILLAS
   Archivo: static/admin_competiciones.js
   ========================================================================== */
(function () {
    'use strict';

    const state = {
        competiciones: [],
        plantillas: [],
        paletas: [],
        trofeos: [],
        equipos: [],
        temporada: {},
        activeTab: 'competiciones',
        typeFilter: 'all',
        wizardMode: 'competition', // 'competition' | 'template_create' | 'template_edit'
        editingTemplateId: null,
        selectedType: 'liga',
        selectedTheme: 'crimson',
        selectedTrophy: '/static/trofeos/liga.png',
        selectedTeams: new Set(),
        detailComp: null,
        detailVista: null,
    };

    const $ = (sel, root = document) => root.querySelector(sel);
    const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

    function escapeHtml(str) {
        return String(str ?? '')
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    function parsePositions(text, maxN) {
        const out = new Set();
        String(text || '')
            .split(/[,;\s]+/)
            .filter(Boolean)
            .forEach((chunk) => {
                if (chunk.includes('-')) {
                    const [a, b] = chunk.split('-', 2).map((x) => parseInt(x, 10));
                    if (!Number.isNaN(a) && !Number.isNaN(b)) {
                        const lo = Math.min(a, b);
                        const hi = Math.max(a, b);
                        for (let i = lo; i <= hi; i += 1) {
                            if (i >= 1 && i <= maxN) out.add(i);
                        }
                    }
                } else {
                    const n = parseInt(chunk, 10);
                    if (!Number.isNaN(n) && n >= 1 && n <= maxN) out.add(n);
                }
            });
        return Array.from(out).sort((a, b) => a - b);
    }

    function formatPositions(arr) {
        if (!arr || !arr.length) return '';
        const sorted = [...arr].sort((a, b) => a - b);
        const ranges = [];
        let start = sorted[0];
        let prev = sorted[0];
        for (let i = 1; i < sorted.length; i += 1) {
            if (sorted[i] === prev + 1) {
                prev = sorted[i];
            } else {
                ranges.push(start === prev ? `${start}` : `${start}-${prev}`);
                start = prev = sorted[i];
            }
        }
        ranges.push(start === prev ? `${start}` : `${start}-${prev}`);
        return ranges.join(', ');
    }

    function deriveRounds(numQual) {
        const n = Math.max(2, parseInt(numQual, 10) || 2);
        const names = { 32: 'Dieciseisavos', 16: 'Octavos', 8: 'Cuartos', 4: 'Semifinales', 2: 'Final' };
        const pow2 = Math.pow(2, Math.floor(Math.log2(n)));
        const out = [];
        if (n > pow2) out.push('Previa');
        let cur = pow2;
        while (cur >= 2) {
            out.push(names[cur] || `Ronda_${cur}`);
            cur = Math.floor(cur / 2);
        }
        return out;
    }

    async function refreshData() {
        const res = await fetch('/api/admin/competiciones');
        const data = await res.json();
        if (res.ok && data.status === 'ok') {
            state.competiciones = data.competiciones || [];
            state.plantillas = data.plantillas || [];
            renderAll();
        }
    }

    function renderAll() {
        $('#countComps').textContent = state.competiciones.length;
        $('#countTpls').textContent = state.plantillas.length;
        renderCompeticiones();
        renderPlantillas();
    }

    function renderCompeticiones() {
        const grid = $('#gridCompeticiones');
        const items = state.competiciones.filter(
            (c) => state.typeFilter === 'all' || c.tipo === state.typeFilter
        );

        if (!items.length) {
            grid.innerHTML = `<div class="cm-form-section" style="grid-column: 1 / -1; text-align:center;">
                <p style="font-weight:700; color:var(--text-muted);">No hay competiciones en esta categoría.</p>
            </div>`;
            return;
        }

        grid.innerHTML = items
            .map((c) => {
                const pal = c.paleta || {};
                const res = c.resumen || {};
                const metrics = (res.metricas || [])
                    .map(
                        (m) => `<div class="cm-metric">
                            <div class="cm-metric-val">${escapeHtml(m.val)}</div>
                            <div class="cm-metric-lbl">${escapeHtml(m.lbl)}</div>
                        </div>`
                    )
                    .join('');
                const statusTxt = (c.estado_live && c.estado_live.estado_badge) || 'En Curso';
                const statusClass = c.sorteo_pendiente || !c.calendario_generado ? 'is-pending' : 'is-status';

                return `<article class="cm-card" style="--c-color:${escapeHtml(pal.color || '#0f172a')}; --c-dark:${escapeHtml(pal.dark || '#0f172a')}; --c-bg:${escapeHtml(pal.bg || '#f1f5f9')};">
                    <div class="cm-card-body">
                        <div class="cm-card-head">
                            <div class="cm-trophy-box">
                                <img src="${escapeHtml(c.trofeo)}" alt="${escapeHtml(c.nombre)}">
                            </div>
                            <div class="cm-card-title-wrap">
                                <div class="cm-badges-row">
                                    <span class="cm-pill">${escapeHtml(res.tag_corta || c.tipo)}</span>
                                    ${c.is_builtin ? '<span class="cm-pill is-lock"><i class="fa-solid fa-lock"></i> Oficial</span>' : '<span class="cm-pill is-custom"><i class="fa-solid fa-star"></i> Personalizada</span>'}
                                    <span class="cm-pill ${statusClass}">${escapeHtml(statusTxt)}</span>
                                </div>
                                <h3 class="cm-card-name">${escapeHtml(c.nombre)}</h3>
                            </div>
                        </div>
                        <p class="cm-card-desc">${escapeHtml(c.descripcion)}</p>
                        <div class="cm-metrics">${metrics}</div>
                    </div>
                    <div class="cm-card-footer">
                        <button type="button" class="cm-btn-main" data-open-detail="${escapeHtml(c.slug)}">
                            <i class="fa-solid fa-eye"></i> Ver Formato (Solo Lectura)
                        </button>
                        <a href="${escapeHtml(c.url)}" class="cm-btn-ghost cm-btn-sm" title="Abrir en el Front-End">
                            <i class="fa-solid fa-arrow-up-right-from-square"></i>
                        </a>
                    </div>
                </article>`;
            })
            .join('');

        $$('[data-open-detail]', grid).forEach((btn) => {
            btn.addEventListener('click', () => openDetailModal(btn.dataset.openDetail));
        });
    }

    function renderPlantillas() {
        const grid = $('#gridPlantillas');
        const items = state.plantillas.filter(
            (t) => state.typeFilter === 'all' || t.tipo === state.typeFilter
        );

        grid.innerHTML = items
            .map((t) => {
                const pal = t.paleta || {};
                const res = t.resumen || {};
                const metrics = (res.metricas || [])
                    .map(
                        (m) => `<div class="cm-metric">
                            <div class="cm-metric-val">${escapeHtml(m.val)}</div>
                            <div class="cm-metric-lbl">${escapeHtml(m.lbl)}</div>
                        </div>`
                    )
                    .join('');

                return `<article class="cm-card" style="--c-color:${escapeHtml(pal.color || '#0f172a')}; --c-dark:${escapeHtml(pal.dark || '#0f172a')}; --c-bg:${escapeHtml(pal.bg || '#f1f5f9')};">
                    <div class="cm-card-body">
                        <div class="cm-card-head">
                            <div class="cm-trophy-box">
                                <img src="${escapeHtml(t.trofeo)}" alt="${escapeHtml(t.nombre)}">
                            </div>
                            <div class="cm-card-title-wrap">
                                <div class="cm-badges-row">
                                    <span class="cm-pill">${escapeHtml(res.tag_corta || t.tipo)}</span>
                                    ${t.is_builtin ? '<span class="cm-pill is-lock"><i class="fa-solid fa-shield-halved"></i> Plantilla Oficial</span>' : '<span class="cm-pill is-custom"><i class="fa-solid fa-layer-group"></i> Plantilla Propia</span>'}
                                </div>
                                <h3 class="cm-card-name">${escapeHtml(t.nombre)}</h3>
                            </div>
                        </div>
                        <p class="cm-card-desc">${escapeHtml(t.descripcion)}</p>
                        <div class="cm-metrics">${metrics}</div>
                    </div>
                    <div class="cm-card-footer">
                        <button type="button" class="cm-btn-main" data-use-tpl="${escapeHtml(t.id)}">
                            <i class="fa-solid fa-rocket"></i> Usar para Crear
                        </button>
                        ${!t.is_builtin ? `
                            <button type="button" class="cm-btn-ghost cm-btn-sm" data-edit-tpl="${escapeHtml(t.id)}" title="Editar plantilla">
                                <i class="fa-solid fa-pen"></i>
                            </button>
                            <button type="button" class="cm-btn-danger cm-btn-sm" data-del-tpl="${escapeHtml(t.id)}" title="Eliminar plantilla">
                                <i class="fa-solid fa-trash"></i>
                            </button>
                        ` : `
                            <button type="button" class="cm-btn-ghost cm-btn-sm" data-clone-tpl="${escapeHtml(t.id)}" title="Duplicar como plantilla editable">
                                <i class="fa-solid fa-copy"></i>
                            </button>
                        `}
                    </div>
                </article>`;
            })
            .join('');

        $$('[data-use-tpl]', grid).forEach((btn) => {
            btn.addEventListener('click', () => openWizard('competition', btn.dataset.useTpl));
        });
        $$('[data-edit-tpl]', grid).forEach((btn) => {
            btn.addEventListener('click', () => openWizard('template_edit', btn.dataset.editTpl));
        });
        $$('[data-clone-tpl]', grid).forEach((btn) => {
            btn.addEventListener('click', () => openWizard('template_create', btn.dataset.cloneTpl));
        });
        $$('[data-del-tpl]', grid).forEach((btn) => {
            btn.addEventListener('click', () => handleDeleteTemplate(btn.dataset.delTpl));
        });
    }

    /* =====================================================================
       MODAL WIZARD (NUEVA COMPETICIÓN / NUEVA PLANTILLA / EDITAR PLANTILLA)
       ===================================================================== */

    function populateTemplateDropdown() {
        const sel = $('#wizardTemplateSelect');
        sel.innerHTML = '<option value="">— Configurar formato desde cero —</option>';
        state.plantillas.forEach((t) => {
            const opt = document.createElement('option');
            opt.value = t.id;
            opt.textContent = `${t.nombre} [${t.tipo.toUpperCase()} • ${t.resumen ? t.resumen.formato_humano : ''}]`;
            sel.appendChild(opt);
        });
    }

    function renderVisualPickers() {
        $('#wizSwatches').innerHTML = state.paletas
            .map(
                (p) => `<button type="button" class="cm-swatch ${state.selectedTheme === p.id ? 'is-selected' : ''}" data-theme="${escapeHtml(p.id)}" title="${escapeHtml(p.label)}" style="background:${escapeHtml(p.color)};"></button>`
            )
            .join('');
        $$('[data-theme]', $('#wizSwatches')).forEach((b) => {
            b.addEventListener('click', () => {
                state.selectedTheme = b.dataset.theme;
                renderVisualPickers();
            });
        });

        $('#wizTrophies').innerHTML = state.trofeos
            .map(
                (tr) => `<button type="button" class="cm-trophy-opt ${state.selectedTrophy === tr.path ? 'is-selected' : ''}" data-trophy="${escapeHtml(tr.path)}" title="${escapeHtml(tr.label)}">
                    <img src="${escapeHtml(tr.path)}" alt="${escapeHtml(tr.label)}">
                </button>`
            )
            .join('');
        $$('[data-trophy]', $('#wizTrophies')).forEach((b) => {
            b.addEventListener('click', () => {
                state.selectedTrophy = b.dataset.trophy;
                renderVisualPickers();
            });
        });
    }

    function renderTeamsPicker() {
        const q = ($('#teamsSearchInput').value || '').trim().toLowerCase();
        const grid = $('#teamsPickerGrid');
        const filtered = state.equipos.filter(
            (e) => !q || e.nombre.toLowerCase().includes(q) || e.id.toLowerCase().includes(q)
        );
        grid.innerHTML = filtered
            .map(
                (e) => `<button type="button" class="cm-team-opt ${state.selectedTeams.has(e.id) ? 'is-selected' : ''}" data-team-id="${escapeHtml(e.id)}">
                    <img src="${escapeHtml(e.escudo)}" alt="">
                    <span>${escapeHtml(e.nombre)}</span>
                </button>`
            )
            .join('');

        $$('[data-team-id]', grid).forEach((btn) => {
            btn.addEventListener('click', () => {
                const tid = btn.dataset.teamId;
                if (state.selectedTeams.has(tid)) {
                    state.selectedTeams.delete(tid);
                } else {
                    state.selectedTeams.add(tid);
                }
                renderTeamsPicker();
                updateTeamsCounter();
                renderCopaManualEditor();
            });
        });
        updateTeamsCounter();
    }

    function getTargetTeamCount() {
        return state.selectedType === 'liga'
            ? parseInt($('#ligaNumEquipos').value, 10) || 16
            : parseInt($('#copaNumEquipos').value, 10) || 16;
    }

    function updateTeamsCounter() {
        const target = getTargetTeamCount();
        const count = state.selectedTeams.size;
        const badge = $('#teamsCounterBadge');
        badge.textContent = `${count} / ${target} seleccionados`;
        badge.className = `cm-pill ${count === target ? 'is-status' : 'is-pending'}`;
    }

    function setSelectedType(tipo) {
        state.selectedType = tipo === 'copa' ? 'copa' : 'liga';
        $$('[data-choose-type]').forEach((b) => {
            b.classList.toggle('is-selected', b.dataset.chooseType === state.selectedType);
        });
        $('#sectionLiga').hidden = state.selectedType !== 'liga';
        $('#sectionCopa').hidden = state.selectedType !== 'copa';
        updateLigaPreview();
        updateCopaPreview();
        updateTeamsCounter();
    }

    function applyTemplateToForm(templateId, keepNameEmpty = false) {
        const tpl = state.plantillas.find((t) => t.id === templateId);
        if (!tpl) return;

        setSelectedType(tpl.tipo);
        if (!keepNameEmpty) {
            $('#wizNombre').value =
                state.wizardMode === 'template_create'
                    ? `${tpl.nombre} (Copia)`
                    : state.wizardMode === 'template_edit'
                    ? tpl.nombre
                    : `${tpl.nombre} (Nueva)`;
        }
        $('#wizCategoria').value = tpl.categoria_label || '';
        $('#wizDescripcion').value = tpl.descripcion || '';
        state.selectedTheme = tpl.tema || 'crimson';
        state.selectedTrophy = tpl.trofeo || '/static/trofeos/liga.png';
        renderVisualPickers();

        const f = tpl.formato || {};
        if (tpl.tipo === 'liga') {
            $('#ligaNumEquipos').value = f.num_equipos || 16;
            $('#ligaVueltas').value = f.vueltas || 'ida_vuelta';
            $('#ligaGenerarCal').checked = f.generar_calendario_ahora !== false;

            $('#ligaTieneDescensos').checked = Boolean(f.tiene_descensos);
            const desc = f.descensos || {};
            $('#ligaDescDirectos').value = formatPositions(desc.directos_posiciones || []);
            $('#ligaTienePlayout').checked = Boolean(desc.tiene_playout);
            $('#ligaPlayoutPos').value = formatPositions(desc.playout_posiciones || []);
            $('#ligaPlayoutFormato').value = desc.playout_formato || 'ida_vuelta';

            $('#ligaTieneAscensos').checked = Boolean(f.tiene_ascensos);
            const asc = f.ascensos || {};
            $('#ligaAscDirectos').value = formatPositions(asc.directos_posiciones || []);
            $('#ligaTienePlayoff').checked = Boolean(asc.tiene_playoff);
            $('#ligaPoLibran').value = formatPositions(asc.playoff_libran_primera_fase || []);
            $('#ligaPoJuegan').value = formatPositions(asc.playoff_juegan_primera_fase || []);
            $('#ligaPoEmp').value = asc.playoff_emparejamiento || 'mejor_vs_peor';
            $('#ligaPoFormato').value = asc.playoff_formato || 'ida_vuelta';
            updateLigaPreview();
        } else {
            $('#copaSubtipo').value = f.subtipo_copa || 'eliminatoria_pura';
            $('#copaNumEquipos').value = f.num_equipos || 16;
            if (f.fase_grupos) {
                $('#copaEqPorGrupo').value = f.fase_grupos.equipos_por_grupo || 4;
                $('#copaModalidadGrupos').value = f.fase_grupos.modalidad_jornadas || 'ida';
                $('#copaJornadasFijas').value = f.fase_grupos.jornadas_fijas || 4;
                $('#copaClasifGrupo').value = f.fase_grupos.clasificados_por_grupo || 2;
                $('#copaMejoresTerceros').value = f.fase_grupos.mejores_terceros || 0;
            }
            const elim = f.eliminatorias || {};
            $('#copaFormatoPartido').value = elim.formato_partido || 'partido_unico';
            $('#copaFinalUnico').checked = elim.final_partido_unico !== false;
            $('#copaDetCruces').value = elim.determinacion_cruces || 'sorteo_puro';
            $('#copaEsqPrefijado').value = elim.esquema_prefijado || 'mundial';
            $('#copaSorteoInicial').value = f.sorteo_inicial || 'ahora_auto';
            updateCopaPreview();
        }
        updateTeamsCounter();
    }

    function updateLigaPreview() {
        const n = Math.max(2, Math.min(32, parseInt($('#ligaNumEquipos').value, 10) || 16));
        const vueltas = $('#ligaVueltas').value;
        const nEff = n % 2 === 0 ? n : n + 1;
        const totJ = (nEff - 1) * (vueltas === 'ida_vuelta' ? 2 : 1);
        $('#ligaTotalJornadasPreview').value = `${totJ} jornadas${n % 2 === 1 ? ' (1 descansa/J)' : ''}`;

        const tieneDesc = $('#ligaTieneDescensos').checked;
        $('#ligaDescensosPanel').hidden = !tieneDesc;
        const tienePlayout = tieneDesc && $('#ligaTienePlayout').checked;
        $('#ligaPlayoutSub').hidden = !tienePlayout;

        const tieneAsc = $('#ligaTieneAscensos').checked;
        $('#ligaAscensosPanel').hidden = !tieneAsc;
        const tienePo = tieneAsc && $('#ligaTienePlayoff').checked;
        $('#ligaPlayoffSub').hidden = !tienePo;

        const ascDir = tieneAsc ? parsePositions($('#ligaAscDirectos').value, n) : [];
        const poLib = tienePo ? parsePositions($('#ligaPoLibran').value, n) : [];
        const poJue = tienePo ? parsePositions($('#ligaPoJuegan').value, n) : [];
        const descDir = tieneDesc ? parsePositions($('#ligaDescDirectos').value, n) : [];
        const playout = tienePlayout ? parsePositions($('#ligaPlayoutPos').value, n) : [];

        const warnings = [];
        const pills = [];
        for (let pos = 1; pos <= n; pos += 1) {
            const tags = [];
            if (ascDir.includes(pos)) tags.push('z-asc');
            if (poLib.includes(pos)) tags.push('z-po-bye');
            if (poJue.includes(pos)) tags.push('z-po-first');
            if (playout.includes(pos)) tags.push('z-playout');
            if (descDir.includes(pos)) tags.push('z-desc');

            let cls = '';
            let tip = `${pos}º — Zona Media`;
            if (tags.length > 1) {
                cls = 'z-conflict';
                tip = `${pos}º — ¡Conflicto de zonas!`;
                warnings.push(`Posición ${pos}º solapada en múltiples zonas.`);
            } else if (tags.length === 1) {
                cls = tags[0];
                const mapTip = {
                    'z-asc': 'Ascenso Directo',
                    'z-po-bye': 'Playoff (Libra 1ª Fase)',
                    'z-po-first': 'Playoff (1ª Fase)',
                    'z-playout': 'Playoff Permanencia',
                    'z-desc': 'Descenso Directo',
                };
                tip = `${pos}º — ${mapTip[cls]}`;
            } else if (pos === 1 && !tieneAsc) {
                cls = 'z-champ';
                tip = '1º — Campeón';
            }
            pills.push(`<span class="cm-zone-pos ${cls}" title="${escapeHtml(tip)}">${pos}º</span>`);
        }

        $('#ligaZonesPreview').innerHTML = pills.join('');
        const warnEl = $('#ligaZonesWarning');
        if (warnings.length) {
            warnEl.hidden = false;
            warnEl.textContent = warnings[0];
        } else {
            warnEl.hidden = true;
        }
    }

    function updateCopaPreview() {
        const sub = $('#copaSubtipo').value;
        const numEq = Math.max(2, Math.min(32, parseInt($('#copaNumEquipos').value, 10) || 16));
        const isGrupos = sub === 'grupos_eliminatoria';

        $('#copaGruposPanel').hidden = !isGrupos;
        const mod = $('#copaModalidadGrupos').value;
        $('#copaJornadasFijasWrap').hidden = mod !== 'jornadas_fijas';

        const det = $('#copaDetCruces').value;
        $('#copaEsqPrefWrap').hidden = det !== 'prefijado';

        let koCount = numEq;
        if (isGrupos) {
            const eqG = Math.max(2, parseInt($('#copaEqPorGrupo').value, 10) || 4);
            const clasif = Math.max(1, parseInt($('#copaClasifGrupo').value, 10) || 2);
            const terc = Math.max(0, parseInt($('#copaMejoresTerceros').value, 10) || 0);
            if (numEq % eqG !== 0) {
                $('#copaGruposCalc').textContent = `⚠ ${numEq} no es divisible entre ${eqG}`;
            } else {
                const ng = numEq / eqG;
                koCount = ng * clasif + terc;
                $('#copaGruposCalc').textContent = ng === 1 ? `Fase Liga única de ${eqG} equipos` : `${ng} grupos (A–${String.fromCharCode(64 + ng)}) de ${eqG} equipos`;
            }
        }

        const rondas = deriveRounds(koCount);
        const detLabel = det === 'prefijado' ? 'Cruces prefijados' : 'Sorteo puro';
        const fmtLabel = $('#copaFormatoPartido').value === 'ida_vuelta' ? 'Ida y Vuelta' : 'Partido Único';
        $('#copaRondasPreview').textContent = `Cuadro KO estimado (${koCount} clasificados): ${rondas.join(' → ')} • ${fmtLabel} • ${detLabel}`;

        renderCopaManualEditor();
    }

    function renderCopaManualEditor() {
        const box = $('#copaManualDrawEditor');
        if (state.wizardMode !== 'competition' || state.selectedType !== 'copa') {
            box.hidden = true;
            return;
        }
        const modo = $('#copaSorteoInicial').value;
        if (modo !== 'ahora_manual') {
            box.hidden = true;
            return;
        }
        box.hidden = false;

        const chosen = Array.from(state.selectedTeams).map((id) => state.equipos.find((e) => e.id === id)).filter(Boolean);
        const targetN = getTargetTeamCount();
        if (chosen.length !== targetN) {
            box.innerHTML = `<p class="cm-help" style="color:#b45309; font-weight:700;">Selecciona primero exactamente ${targetN} equipos abajo (ahora tienes ${chosen.length}) para asignar el sorteo manual.</p>`;
            return;
        }

        const sub = $('#copaSubtipo').value;
        if (sub === 'grupos_eliminatoria') {
            const eqG = Math.max(2, parseInt($('#copaEqPorGrupo').value, 10) || 4);
            if (targetN % eqG !== 0) {
                box.innerHTML = `<p class="cm-help" style="color:#b91c1c;">Ajusta equipos por grupo para que divida exactamente a ${targetN}.</p>`;
                return;
            }
            const ng = targetN / eqG;
            const groupNames = Array.from({ length: ng }, (_, i) => (ng === 1 ? 'Fase Liga' : `Grupo ${String.fromCharCode(65 + i)}`));
            box.innerHTML = `
                <div style="font-size:0.8rem; font-weight:800; margin-bottom:8px;">Asigna cada equipo a su grupo (${eqG} por grupo):</div>
                <div class="cm-grid-2">
                    ${chosen
                        .map(
                            (t, idx) => `<div style="display:flex; align-items:center; justify-content:space-between; gap:8px; padding:6px 8px; background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px;">
                                <span style="font-size:0.8rem; font-weight:700;">${escapeHtml(t.nombre)}</span>
                                <select class="cm-select" style="width:120px; padding:4px 8px; font-size:0.78rem;" data-manual-group-team="${escapeHtml(t.id)}">
                                    ${groupNames
                                        .map((gn, gi) => `<option value="${escapeHtml(gn)}" ${Math.floor(idx / eqG) === gi ? 'selected' : ''}>${escapeHtml(gn)}</option>`)
                                        .join('')}
                                </select>
                            </div>`
                        )
                        .join('')}
                </div>
            `;
        } else {
            const numMatches = Math.floor(chosen.length / 2);
            const optsHtml = (selId) =>
                chosen
                    .map((t) => `<option value="${escapeHtml(t.id)}" ${t.id === selId ? 'selected' : ''}>${escapeHtml(t.nombre)}</option>`)
                    .join('');
            let rows = '';
            for (let i = 0; i < numMatches; i += 1) {
                const l = chosen[i * 2];
                const v = chosen[i * 2 + 1];
                rows += `<div class="cm-match-row">
                    <select class="cm-select" data-manual-ko-loc="${i}">${optsHtml(l.id)}</select>
                    <span class="cm-vs-pill">VS</span>
                    <select class="cm-select" data-manual-ko-vis="${i}">${optsHtml(v.id)}</select>
                </div>`;
            }
            box.innerHTML = `<div style="font-size:0.8rem; font-weight:800; margin-bottom:8px;">Define los ${numMatches} cruces de la 1ª ronda:</div>${rows}`;
        }
    }

    function openWizard(mode = 'competition', templateId = null) {
        state.wizardMode = mode;
        state.editingTemplateId = mode === 'template_edit' ? templateId : null;
        state.selectedTeams.clear();
        $('#formWizard').reset();
        $('#wizardFeedback').hidden = true;

        populateTemplateDropdown();

        const isTpl = mode !== 'competition';
        $('#tplQuickLoadWrap').hidden = mode === 'template_edit';
        $('#ligaGenerarCalWrap').hidden = isTpl;
        $('#copaSorteoWrap').hidden = isTpl;
        $('#sectionEquipos').hidden = isTpl;

        if (mode === 'competition') {
            $('#wizardModalTitle').textContent = 'Crear Nueva Competición';
            $('#wizardModalSub').textContent = `Se añadirá a ${state.temporada.nombre || 'la temporada activa'} y aparecerá automáticamente en el Front-End.`;
            $('#btnWizardSubmit').innerHTML = '<i class="fa-solid fa-check"></i> Crear Competición';
        } else if (mode === 'template_create') {
            $('#wizardModalTitle').textContent = 'Nueva Plantilla de Competición';
            $('#wizardModalSub').textContent = 'Guarda un formato reutilizable (sin instanciar competición ni equipos).';
            $('#btnWizardSubmit').innerHTML = '<i class="fa-solid fa-floppy-disk"></i> Guardar Plantilla';
        } else {
            $('#wizardModalTitle').textContent = 'Editar Plantilla Personalizada';
            $('#wizardModalSub').textContent = 'Actualiza las reglas guardadas en esta plantilla reutilizable.';
            $('#btnWizardSubmit').innerHTML = '<i class="fa-solid fa-floppy-disk"></i> Actualizar Plantilla';
        }

        state.selectedTheme = 'crimson';
        state.selectedTrophy = '/static/trofeos/liga.png';
        setSelectedType('liga');
        renderVisualPickers();

        if (templateId) {
            $('#wizardTemplateSelect').value = templateId;
            applyTemplateToForm(templateId, false);
        } else {
            updateLigaPreview();
            updateCopaPreview();
        }
        renderTeamsPicker();
        $('#modalWizard').hidden = false;
    }

    function collectWizardPayload() {
        const tipo = state.selectedType;
        let formato = {};
        if (tipo === 'liga') {
            const numEq = parseInt($('#ligaNumEquipos').value, 10) || 16;
            const tieneDesc = $('#ligaTieneDescensos').checked;
            const tienePlayout = tieneDesc && $('#ligaTienePlayout').checked;
            const tieneAsc = $('#ligaTieneAscensos').checked;
            const tienePo = tieneAsc && $('#ligaTienePlayoff').checked;
            const poLib = tienePo ? parsePositions($('#ligaPoLibran').value, numEq) : [];
            const poJue = tienePo ? parsePositions($('#ligaPoJuegan').value, numEq) : [];

            formato = {
                num_equipos: numEq,
                vueltas: $('#ligaVueltas').value,
                generar_calendario_ahora: $('#ligaGenerarCal').checked,
                tiene_descensos: tieneDesc,
                descensos: {
                    directos_posiciones: tieneDesc ? parsePositions($('#ligaDescDirectos').value, numEq) : [],
                    tiene_playout: tienePlayout,
                    playout_posiciones: tienePlayout ? parsePositions($('#ligaPlayoutPos').value, numEq) : [],
                    playout_formato: $('#ligaPlayoutFormato').value,
                },
                tiene_ascensos: tieneAsc,
                ascensos: {
                    directos_posiciones: tieneAsc ? parsePositions($('#ligaAscDirectos').value, numEq) : [],
                    tiene_playoff: tienePo,
                    playoff_posiciones: Array.from(new Set([...poLib, ...poJue])).sort((a, b) => a - b),
                    playoff_libran_primera_fase: poLib,
                    playoff_juegan_primera_fase: poJue,
                    playoff_emparejamiento: $('#ligaPoEmp').value,
                    playoff_formato: $('#ligaPoFormato').value,
                },
            };
        } else {
            const sub = $('#copaSubtipo').value;
            const numEq = parseInt($('#copaNumEquipos').value, 10) || 16;
            formato = {
                subtipo_copa: sub,
                num_equipos: numEq,
                fase_grupos:
                    sub === 'grupos_eliminatoria'
                        ? {
                              equipos_por_grupo: parseInt($('#copaEqPorGrupo').value, 10) || 4,
                              modalidad_jornadas: $('#copaModalidadGrupos').value,
                              jornadas_fijas: parseInt($('#copaJornadasFijas').value, 10) || 4,
                              clasificados_por_grupo: parseInt($('#copaClasifGrupo').value, 10) || 2,
                              mejores_terceros: parseInt($('#copaMejoresTerceros').value, 10) || 0,
                          }
                        : null,
                eliminatorias: {
                    formato_partido: $('#copaFormatoPartido').value,
                    final_partido_unico: $('#copaFinalUnico').checked,
                    determinacion_cruces: $('#copaDetCruces').value,
                    esquema_prefijado: $('#copaEsqPrefijado').value,
                },
                sorteo_inicial: $('#copaSorteoInicial').value,
            };
        }

        const payload = {
            nombre: $('#wizNombre').value.trim(),
            categoria_label: $('#wizCategoria').value.trim(),
            descripcion: $('#wizDescripcion').value.trim(),
            tipo,
            tema: state.selectedTheme,
            trofeo: state.selectedTrophy,
            template_id: $('#wizardTemplateSelect').value || null,
            formato,
        };

        if (state.wizardMode === 'competition') {
            payload.equipos = Array.from(state.selectedTeams);
            payload.guardar_tambien_como_plantilla = $('#wizSaveAlsoAsTemplate').checked;

            if (tipo === 'copa' && formato.sorteo_inicial === 'ahora_manual') {
                if (formato.subtipo_copa === 'grupos_eliminatoria') {
                    const gm = {};
                    $$('[data-manual-group-team]').forEach((sel) => {
                        const g = sel.value;
                        gm[g] = gm[g] || [];
                        gm[g].push(sel.dataset.manualGroupTeam);
                    });
                    payload.grupos_manual = gm;
                } else {
                    const cm = [];
                    $$('[data-manual-ko-loc]').forEach((selL) => {
                        const idx = selL.dataset.manualKoLoc;
                        const selV = $(`[data-manual-ko-vis="${idx}"]`);
                        cm.push({ local: selL.value, visitante: selV ? selV.value : '' });
                    });
                    payload.cruces_manual = cm;
                }
            }
        }
        return payload;
    }

    async function handleWizardSubmit(ev) {
        ev.preventDefault();
        const fb = $('#wizardFeedback');
        fb.hidden = true;
        const btn = $('#btnWizardSubmit');
        btn.disabled = true;

        try {
            const payload = collectWizardPayload();
            let url = '/api/admin/competiciones';
            let method = 'POST';
            if (state.wizardMode === 'template_create') {
                url = '/api/admin/plantillas-competicion';
                method = 'POST';
            } else if (state.wizardMode === 'template_edit') {
                url = `/api/admin/plantillas-competicion/${encodeURIComponent(state.editingTemplateId)}`;
                method = 'PUT';
            }

            const res = await fetch(url, {
                method,
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload),
            });
            const data = await res.json();
            if (!res.ok || data.status !== 'ok') {
                fb.className = 'cm-alert is-error';
                fb.textContent = data.error || 'No se pudo completar la operación.';
                fb.hidden = false;
                return;
            }

            await refreshData();
            $('#modalWizard').hidden = true;
        } catch (err) {
            fb.className = 'cm-alert is-error';
            fb.textContent = `Error de red: ${err.message}`;
            fb.hidden = false;
        } finally {
            btn.disabled = false;
        }
    }

    async function handleDeleteTemplate(tplId) {
        if (!confirm('¿Eliminar esta plantilla personalizada? No afecta a competiciones ya creadas.')) return;
        const res = await fetch(`/api/admin/plantillas-competicion/${encodeURIComponent(tplId)}`, { method: 'DELETE' });
        const data = await res.json();
        if (!res.ok) {
            alert(data.error || 'No se pudo eliminar la plantilla.');
            return;
        }
        await refreshData();
    }

    /* =====================================================================
       MODAL 2: FICHA DETALLADA SOLO LECTURA + ACCIONES OPERATIVAS CUSTOM
       ===================================================================== */

    async function openDetailModal(slug) {
        const res = await fetch(`/api/admin/competiciones/${encodeURIComponent(slug)}`);
        const data = await res.json();
        if (!res.ok || data.status !== 'ok') {
            alert(data.error || 'No se pudo cargar el detalle de la competición.');
            return;
        }
        state.detailComp = data.competicion;
        state.detailVista = data.vista;
        renderDetailModal();
        $('#modalDetail').hidden = false;
    }

    function renderDetailModal() {
        const c = state.detailComp;
        const f = c.formato || {};
        const pal = c.paleta || {};

        $('#detailModalHead').style.borderBottomColor = pal.color || '#e11d48';
        $('#detailModalTitle').textContent = `${c.nombre}`;
        $('#detailModalSub').textContent = `${c.resumen ? c.resumen.formato_humano : ''} • ${c.carpeta}`;

        let html = `
            <div class="cm-readonly-banner">
                <i class="fa-solid fa-lock" style="font-size:1.1rem; color:#475569;"></i>
                <div>
                    <strong>Formato Bloqueado (Solo Lectura):</strong> Una vez creada la competición sus reglas estructurales no se pueden modificar. Puedes clonar este formato como nueva plantilla en cualquier momento.
                </div>
            </div>
        `;

        if (c.tipo === 'liga') {
            const desc = f.descensos || {};
            const asc = f.ascensos || {};
            html += `
                <div class="cm-detail-specs">
                    <div class="cm-spec-box"><div class="cm-spec-k">Equipos</div><div class="cm-spec-v">${f.num_equipos} clubes</div></div>
                    <div class="cm-spec-box"><div class="cm-spec-k">Vueltas / Jornadas</div><div class="cm-spec-v">${f.vueltas === 'ida_vuelta' ? 'Ida y Vuelta' : 'Solo Ida'} (${f.total_jornadas}J)</div></div>
                    <div class="cm-spec-box"><div class="cm-spec-k">Calendario</div><div class="cm-spec-v">${c.calendario_generado ? 'Generado en ESMS' : 'Pendiente de generar'}</div></div>
                    <div class="cm-spec-box"><div class="cm-spec-k">Descensos</div><div class="cm-spec-v">${f.tiene_descensos ? `Directo: ${formatPositions(desc.directos_posiciones) || 'No'}${desc.tiene_playout ? ` • Playout: ${formatPositions(desc.playout_posiciones)}` : ''}` : 'Sin descensos'}</div></div>
                    <div class="cm-spec-box"><div class="cm-spec-k">Ascensos Directos</div><div class="cm-spec-v">${f.tiene_ascensos ? (formatPositions(asc.directos_posiciones) || 'Solo Playoff') : 'Sin ascensos'}</div></div>
                    <div class="cm-spec-box"><div class="cm-spec-k">Playoff de Ascenso</div><div class="cm-spec-v">${f.tiene_ascensos && asc.tiene_playoff ? `Libran 1ª: ${formatPositions(asc.playoff_libran_primera_fase) || 'Ninguno'} • Juegan 1ª: ${formatPositions(asc.playoff_juegan_primera_fase)}` : 'No aplica'}</div></div>
                </div>
            `;
        } else {
            const fg = f.fase_grupos;
            const elim = f.eliminatorias || {};
            const modMap = { ida: 'Solo Ida', ida_vuelta: 'Ida y Vuelta', jornadas_fijas: `${fg ? fg.jornadas_fijas : 0} jornadas determinadas` };
            html += `
                <div class="cm-detail-specs">
                    <div class="cm-spec-box"><div class="cm-spec-k">Tipo de Copa</div><div class="cm-spec-v">${f.subtipo_copa === 'grupos_eliminatoria' ? 'Fase de Grupos + Eliminatoria' : 'Eliminatoria Pura'}</div></div>
                    <div class="cm-spec-box"><div class="cm-spec-k">Total Equipos</div><div class="cm-spec-v">${f.num_equipos} clubes</div></div>
                    <div class="cm-spec-box"><div class="cm-spec-k">Eliminatorias</div><div class="cm-spec-v">${(elim.rondas || []).join(' → ')}</div></div>
                    <div class="cm-spec-box"><div class="cm-spec-k">Criterio de Cruces KO</div><div class="cm-spec-v">${elim.determinacion_cruces === 'prefijado' ? `Prefijado (${elim.esquema_prefijado === 'mundial' ? 'Estilo Mundial' : 'Ranking General'})` : 'Sorteo Puro'}</div></div>
                    <div class="cm-spec-box"><div class="cm-spec-k">Formato Partido KO</div><div class="cm-spec-v">${elim.formato_partido === 'ida_vuelta' ? 'Ida y Vuelta' : 'Partido Único'}${elim.final_partido_unico ? ' (Final única)' : ''}</div></div>
                    <div class="cm-spec-box"><div class="cm-spec-k">Fase de Grupos</div><div class="cm-spec-v">${fg ? `${fg.num_grupos} grupo(s) × ${fg.equipos_por_grupo} eq • ${modMap[fg.modalidad_jornadas] || ''}` : 'No aplica'}</div></div>
                </div>
            `;
        }

        // Lista de equipos participantes
        if (c.equipos_detalle && c.equipos_detalle.length) {
            html += `
                <div class="cm-form-section" style="margin-bottom:14px;">
                    <div class="cm-form-section-title" style="margin-bottom:8px;">
                        <i class="fa-solid fa-shield-halved" style="color:${escapeHtml(pal.color || '#0f172a')};"></i>
                        Equipos Participantes (${c.equipos_detalle.length})
                    </div>
                    <div style="display:flex; flex-wrap:wrap; gap:6px;">
                        ${c.equipos_detalle
                            .map(
                                (eq) => `<span class="cm-pill is-lock" style="text-transform:none; font-size:0.75rem;">
                                    <img src="${escapeHtml(eq.escudo)}" alt="" style="width:15px; height:15px; object-fit:contain;"> ${escapeHtml(eq.nombre)}
                                </span>`
                            )
                            .join('')}
                    </div>
                </div>
            `;
        }

        // Panel de acciones operativas SOLO para competiciones personalizadas
        if (!c.is_builtin) {
            html += `<div class="cm-ops-panel">
                <div style="font-weight:900; font-size:0.9rem; margin-bottom:10px; color:var(--primary);">
                    <i class="fa-solid fa-sliders"></i> Operativa de la Competición (sin alterar el formato)
                </div>
                <div id="detailOpsFeedback" class="cm-alert" hidden></div>
                <div style="display:flex; gap:8px; flex-wrap:wrap; margin-bottom:12px;">
                    ${c.tipo === 'liga' && !c.calendario_generado ? `<button type="button" class="cm-btn-primary cm-btn-sm" id="btnOpGenCal"><i class="fa-solid fa-calendar-plus"></i> Generar Calendario Ahora</button>` : ''}
                    ${c.tipo === 'copa' && f.subtipo_copa === 'grupos_eliminatoria' && (!c.grupos || !Object.keys(c.grupos).length) ? `<button type="button" class="cm-btn-primary cm-btn-sm" id="btnOpSortGruposAuto"><i class="fa-solid fa-dice"></i> Sortear Grupos Automáticamente</button>` : ''}
                    ${c.tipo === 'copa' ? `<button type="button" class="cm-btn-ghost cm-btn-sm" id="btnOpSortKoAuto"><i class="fa-solid fa-shuffle"></i> Sortear Siguiente Ronda KO (Auto)</button>` : ''}
                </div>
            `;

            // Selector rápido de registro de marcadores manuales + subida ZIP
            const fasesDisponibles = [];
            (c.calendario_jornadas || []).forEach((j) => fasesDisponibles.push({ key: j.nombre, label: `Jornada ${j.jornada} (${j.nombre})`, partidos: j.partidos || [] }));
            Object.entries(c.rondas_ko || {}).forEach(([rNom, rPart]) => {
                if (rPart && rPart.length) fasesDisponibles.push({ key: rNom, label: `Eliminatoria: ${rNom}`, partidos: rPart });
            });

            if (fasesDisponibles.length) {
                html += `
                    <div style="border-top:1px dashed #cbd5e1; padding-top:12px; margin-top:8px;">
                        <div class="cm-grid-2" style="align-items:end; margin-bottom:10px;">
                            <div class="cm-field">
                                <label for="opFaseSelect">Registrar marcadores o subir ZIP por jornada / ronda</label>
                                <select id="opFaseSelect" class="cm-select">
                                    ${fasesDisponibles.map((fa) => `<option value="${escapeHtml(fa.key)}">${escapeHtml(fa.label)}</option>`).join('')}
                                </select>
                            </div>
                            <div style="display:flex; gap:8px; align-items:center;">
                                <input type="file" id="opZipInput" accept=".zip" class="cm-input" style="padding:6px;">
                                <button type="button" id="btnOpUploadZip" class="cm-btn-ghost cm-btn-sm"><i class="fa-solid fa-file-zipper"></i> Subir ZIP</button>
                            </div>
                        </div>
                        <div id="opScoresEditor"></div>
                        <div style="margin-top:10px; text-align:right;">
                            <button type="button" id="btnOpSaveScores" class="cm-btn-primary cm-btn-sm">
                                <i class="fa-solid fa-floppy-disk"></i> Guardar Marcadores y Actualizar Tabla/Cuadro
                            </button>
                        </div>
                    </div>
                `;
            }
            html += `</div>`;
        }

        $('#detailModalBody').innerHTML = html;

        // Footer del modal detalle
        $('#detailModalFoot').innerHTML = `
            <div style="display:flex; gap:8px; flex-wrap:wrap;">
                <button type="button" class="cm-btn-ghost cm-btn-sm" id="btnDetailCloneTpl">
                    <i class="fa-solid fa-copy"></i> Guardar Formato como Plantilla
                </button>
                ${!c.is_builtin ? `<button type="button" class="cm-btn-danger cm-btn-sm" id="btnDetailDelete"><i class="fa-solid fa-trash"></i> Eliminar Competición</button>` : ''}
            </div>
            <div style="display:flex; gap:8px;">
                <a href="${escapeHtml(c.url)}" class="cm-btn-primary cm-btn-sm">
                    <i class="fa-solid fa-arrow-up-right-from-square"></i> Ver en Front-End
                </a>
                <button type="button" class="cm-btn-ghost cm-btn-sm" data-close-modal="modalDetail">Cerrar</button>
            </div>
        `;

        // Bind footer buttons
        $('[data-close-modal="modalDetail"]', $('#detailModalFoot')).addEventListener('click', () => {
            $('#modalDetail').hidden = true;
        });

        $('#btnDetailCloneTpl').addEventListener('click', async () => {
            const tplNombre = prompt('Nombre para la nueva plantilla:', `${c.nombre} (Plantilla)`);
            if (!tplNombre || !tplNombre.trim()) return;
            const r = await fetch('/api/admin/plantillas-competicion', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    nombre: tplNombre.trim(),
                    tipo: c.tipo,
                    categoria_label: c.categoria_label,
                    tag_corta: c.tag_corta,
                    descripcion: c.descripcion,
                    tema: c.tema,
                    trofeo: c.trofeo,
                    formato: c.formato,
                }),
            });
            const d = await r.json();
            if (r.ok && d.status === 'ok') {
                await refreshData();
                alert(`Plantilla '${d.plantilla.nombre}' guardada correctamente.`);
            } else {
                alert(d.error || 'Error guardando plantilla.');
            }
        });

        if ($('#btnDetailDelete')) {
            $('#btnDetailDelete').addEventListener('click', async () => {
                if (!confirm(`¿Seguro que deseas eliminar permanentemente '${c.nombre}' y su carpeta en esta temporada?`)) return;
                const r = await fetch(`/api/admin/competiciones/${encodeURIComponent(c.slug)}`, { method: 'DELETE' });
                const d = await r.json();
                if (r.ok && d.status === 'ok') {
                    $('#modalDetail').hidden = true;
                    await refreshData();
                } else {
                    alert(d.error || 'No se pudo eliminar.');
                }
            });
        }

        // Bind operational actions on custom competitions
        const runOp = async (accion, extra = {}) => {
            const fb = $('#detailOpsFeedback');
            fb.hidden = true;
            const r = await fetch(`/api/admin/competiciones/${encodeURIComponent(c.slug)}/accion`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ accion, ...extra }),
            });
            const d = await r.json();
            if (!r.ok || d.status !== 'ok') {
                fb.className = 'cm-alert is-error';
                fb.textContent = d.error || 'No se pudo ejecutar la acción.';
                fb.hidden = false;
                return;
            }
            await refreshData();
            await openDetailModal(c.slug);
        };

        if ($('#btnOpGenCal')) {
            $('#btnOpGenCal').addEventListener('click', () => runOp('generar_calendario'));
        }
        if ($('#btnOpSortGruposAuto')) {
            $('#btnOpSortGruposAuto').addEventListener('click', () => runOp('sortear_grupos', { modo: 'auto' }));
        }
        if ($('#btnOpSortKoAuto')) {
            $('#btnOpSortKoAuto').addEventListener('click', () => {
                const rondas = (c.formato.eliminatorias && c.formato.eliminatorias.rondas) || [];
                const nextR = rondas.find((rn) => !(c.rondas_ko && c.rondas_ko[rn] && c.rondas_ko[rn].length)) || rondas[0];
                runOp('sortear_ronda_ko', { ronda: nextR, modo: 'auto' });
            });
        }

        if ($('#opFaseSelect')) {
            const renderScoresForSelectedFase = () => {
                const faseKey = $('#opFaseSelect').value;
                let matches = [];
                const jObj = (c.calendario_jornadas || []).find((x) => x.nombre === faseKey);
                if (jObj) matches = jObj.partidos || [];
                else if (c.rondas_ko && c.rondas_ko[faseKey]) matches = c.rondas_ko[faseKey];

                const nameOf = (cod) => {
                    const eq = state.equipos.find((e) => e.id === cod);
                    return eq ? eq.nombre : cod.toUpperCase();
                };

                $('#opScoresEditor').innerHTML = matches
                    .map(
                        (m, idx) => `<div class="cm-score-row" data-score-local="${escapeHtml(m.local)}" data-score-vis="${escapeHtml(m.visitante)}" data-score-orden="${m.orden || idx + 1}">
                            <span style="text-align:right;">${escapeHtml(nameOf(m.local))}</span>
                            <input type="number" min="0" max="30" class="op-gl" value="${m.goles_local !== null && m.goles_local !== undefined ? m.goles_local : ''}" placeholder="-">
                            <span style="text-align:center; color:#94a3b8;">–</span>
                            <input type="number" min="0" max="30" class="op-gv" value="${m.goles_visitante !== null && m.goles_visitante !== undefined ? m.goles_visitante : ''}" placeholder="-">
                            <span>${escapeHtml(nameOf(m.visitante))}</span>
                        </div>`
                    )
                    .join('');
            };

            $('#opFaseSelect').addEventListener('change', renderScoresForSelectedFase);
            renderScoresForSelectedFase();

            $('#btnOpSaveScores').addEventListener('click', () => {
                const fase = $('#opFaseSelect').value;
                const partidos = $$('.cm-score-row', $('#opScoresEditor')).map((row) => ({
                    orden: parseInt(row.dataset.scoreOrden, 10),
                    local: row.dataset.scoreLocal,
                    visitante: row.dataset.scoreVis,
                    goles_local: $('.op-gl', row).value,
                    goles_visitante: $('.op-gv', row).value,
                }));
                runOp('guardar_resultados', { fase, partidos });
            });

            $('#btnOpUploadZip').addEventListener('click', async () => {
                const fileInput = $('#opZipInput');
                if (!fileInput.files || !fileInput.files.length) {
                    alert('Selecciona primero un archivo .zip.');
                    return;
                }
                const fd = new FormData();
                fd.append('fase', $('#opFaseSelect').value);
                fd.append('archivo_zip', fileInput.files[0]);
                const r = await fetch(`/api/admin/competiciones/${encodeURIComponent(c.slug)}/importar-zip`, {
                    method: 'POST',
                    body: fd,
                });
                const d = await r.json();
                const fb = $('#detailOpsFeedback');
                fb.hidden = false;
                if (r.ok && d.status === 'ok') {
                    fb.className = 'cm-alert is-ok';
                    fb.textContent = d.mensaje;
                    await refreshData();
                } else {
                    fb.className = 'cm-alert is-error';
                    fb.textContent = d.error || 'Error subiendo ZIP.';
                }
            });
        }
    }

    /* =====================================================================
       INICIALIZACIÓN
       ===================================================================== */

    document.addEventListener('DOMContentLoaded', () => {
        try {
            const boot = JSON.parse($('#cmBootstrapData').textContent || '{}');
            state.competiciones = boot.competiciones || [];
            state.plantillas = boot.plantillas || [];
            state.paletas = boot.paletas || [];
            state.trofeos = boot.trofeos || [];
            state.equipos = boot.equipos || [];
            state.temporada = boot.temporada || {};
        } catch (err) {
            console.error('Error cargando bootstrap de competiciones:', err);
        }

        // Tabs principales
        $$('.cm-tab').forEach((tab) => {
            tab.addEventListener('click', () => {
                state.activeTab = tab.dataset.tab;
                $$('.cm-tab').forEach((t) => {
                    const active = t === tab;
                    t.classList.toggle('is-active', active);
                    t.setAttribute('aria-selected', active ? 'true' : 'false');
                });
                $('#panelCompeticiones').hidden = state.activeTab !== 'competiciones';
                $('#panelPlantillas').hidden = state.activeTab !== 'plantillas';
            });
        });

        // Filtros Liga / Copa
        $$('.cm-filter-btn').forEach((btn) => {
            btn.addEventListener('click', () => {
                state.typeFilter = btn.dataset.typeFilter;
                $$('.cm-filter-btn').forEach((b) => b.classList.toggle('is-active', b === btn));
                renderAll();
            });
        });

        // Abrir modales
        $('#btnOpenNewComp').addEventListener('click', () => openWizard('competition'));
        $('#btnOpenNewTpl').addEventListener('click', () => openWizard('template_create'));

        // Cerrar modales
        $$('[data-close-modal]').forEach((btn) => {
            btn.addEventListener('click', () => {
                const target = document.getElementById(btn.dataset.closeModal);
                if (target) target.hidden = true;
            });
        });

        // Selector de tipo (Liga / Copa)
        $$('[data-choose-type]').forEach((btn) => {
            btn.addEventListener('click', () => setSelectedType(btn.dataset.chooseType));
        });

        // Cargar plantilla dentro del wizard
        $('#wizardTemplateSelect').addEventListener('change', (ev) => {
            if (ev.target.value) applyTemplateToForm(ev.target.value, false);
        });

        // Eventos en vivo formulario Liga
        [
            '#ligaNumEquipos',
            '#ligaVueltas',
            '#ligaTieneDescensos',
            '#ligaDescDirectos',
            '#ligaTienePlayout',
            '#ligaPlayoutPos',
            '#ligaTieneAscensos',
            '#ligaAscDirectos',
            '#ligaTienePlayoff',
            '#ligaPoLibran',
            '#ligaPoJuegan',
        ].forEach((sel) => {
            const el = $(sel);
            if (el) {
                el.addEventListener('input', () => {
                    updateLigaPreview();
                    updateTeamsCounter();
                });
                el.addEventListener('change', () => {
                    updateLigaPreview();
                    updateTeamsCounter();
                });
            }
        });

        // Eventos en vivo formulario Copa
        [
            '#copaSubtipo',
            '#copaNumEquipos',
            '#copaEqPorGrupo',
            '#copaModalidadGrupos',
            '#copaJornadasFijas',
            '#copaClasifGrupo',
            '#copaMejoresTerceros',
            '#copaFormatoPartido',
            '#copaDetCruces',
            '#copaEsqPrefijado',
            '#copaSorteoInicial',
        ].forEach((sel) => {
            const el = $(sel);
            if (el) {
                el.addEventListener('input', () => {
                    updateCopaPreview();
                    updateTeamsCounter();
                });
                el.addEventListener('change', () => {
                    updateCopaPreview();
                    updateTeamsCounter();
                });
            }
        });

        // Presets de equipos
        $$('[data-preset-teams]').forEach((btn) => {
            btn.addEventListener('click', () => {
                const p = btn.dataset.presetTeams;
                state.selectedTeams.clear();
                if (p === 'div1') state.equipos.filter((e) => e.division === 1).forEach((e) => state.selectedTeams.add(e.id));
                else if (p === 'div2') state.equipos.filter((e) => e.division === 2).forEach((e) => state.selectedTeams.add(e.id));
                else if (p === 'all') state.equipos.forEach((e) => state.selectedTeams.add(e.id));
                renderTeamsPicker();
                renderCopaManualEditor();
            });
        });

        $('#teamsSearchInput').addEventListener('input', renderTeamsPicker);
        $('#formWizard').addEventListener('submit', handleWizardSubmit);

        renderAll();
    });
})();
