/* ==========================================================================
   Visual ESMS ADMIN — CONTROLADOR DE GESTIÓN DE EQUIPOS Y ESCUDOS
   Archivo: static/admin_equipos.js
   ========================================================================== */
(function () {
    'use strict';

    const state = {
        equipos: [],
        carpetasInfo: { temporada_iniciada: false, carpeta_por_defecto: 'PreMercado', carpetas: [] },
        escudosFicticios: [],
        divFilter: 'all',
        shapeFilter: 'all',
        modalMode: 'create', // 'create' | 'edit'
        editingTeam: null,
        shieldMode: 'ficticio', // 'ficticio' | 'real_url' | 'archivo' | 'mantener'
        selectedFicticioId: 'ficticio_01',
        selectedRealUrl: '',
        selectedRealTitle: '',
        codeManuallyEdited: false,
    };

    const $ = (sel, root = document) => root.querySelector(sel);
    const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

    function esc(s) {
        return String(s ?? '')
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    function normalizeCodeSuggestion(nombre) {
        const clean = String(nombre || '')
            .normalize('NFD')
            .replace(/[\u0300-\u036f]/g, '')
            .toLowerCase()
            .replace(/\b(fc|cf|cd|ud|rc|rcd|sd|ad|ca|real|club|deportivo|atletico|sporting)\b/g, ' ')
            .replace(/[^a-z0-9\s]/g, '')
            .trim();
        const words = clean.split(/\s+/).filter(Boolean);
        if (!words.length) {
            const raw = String(nombre || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]/g, '');
            return raw.slice(0, 3);
        }
        return words[0].slice(0, 3);
    }

    async function refreshTeams() {
        const res = await fetch('/api/admin/equipos');
        const data = await res.json();
        if (res.ok && data.status === 'ok') {
            state.equipos = data.equipos || [];
            state.carpetasInfo = data.carpetas_info || state.carpetasInfo;
            state.escudosFicticios = data.escudos_ficticios || state.escudosFicticios;
            renderKpis();
            renderTeamsTable();
        }
    }

    function renderKpis() {
        $('#kpiTotalTeams').textContent = state.equipos.length;
        $('#kpiDiv1').textContent = state.equipos.filter((e) => e.division === 1).length;
        $('#kpiDiv2').textContent = state.equipos.filter((e) => e.division === 2).length;
        $('#kpiSeasonFolder').textContent = state.carpetasInfo.carpeta_por_defecto || 'PreMercado';
    }

    function renderTeamsTable() {
        const q = ($('#teamSearchInput').value || '').trim().toLowerCase();
        const filtered = state.equipos.filter((e) => {
            if (state.divFilter === '1' && e.division !== 1) return false;
            if (state.divFilter === '2' && e.division !== 2) return false;
            if (state.divFilter === 'custom' && !(e.es_personalizado || (e.division !== 1 && e.division !== 2))) return false;
            if (q && !e.nombre.toLowerCase().includes(q) && !e.id.toLowerCase().includes(q)) return false;
            return true;
        });

        const tbody = $('#teamsTableBody');
        if (!filtered.length) {
            tbody.innerHTML = `<tr><td colspan="6" style="text-align:center; padding:32px; color:var(--text-muted); font-weight:700;">No se encontraron equipos con ese filtro.</td></tr>`;
            return;
        }

        tbody.innerHTML = filtered
            .map((e) => {
                const divPill =
                    e.division === 1
                        ? '<span class="tm-pill is-div1">1ª División</span>'
                        : e.division === 2
                        ? '<span class="tm-pill is-div2">2ª División</span>'
                        : '<span class="tm-pill is-extra">Extra / Libre</span>';

                const rosterCell = e.ultima_carpeta
                    ? `<span class="tm-pill is-folder"><i class="fa-solid fa-folder"></i> ${esc(e.ultima_carpeta)}</span> <span style="font-size:0.78rem; color:var(--text-muted); font-weight:700; margin-left:6px;">${e.num_jugadores} jug.</span>`
                    : '<span style="font-size:0.78rem; color:#b45309; font-weight:700;">Sin plantilla .txt</span>';

                const originPill = e.es_personalizado
                    ? '<span class="tm-pill is-custom"><i class="fa-solid fa-star"></i> Personalizado</span>'
                    : '<span class="tm-pill is-official"><i class="fa-solid fa-lock"></i> Oficial Visual ESMS</span>';

                return `<tr>
                    <td>
                        <div class="tm-club-cell">
                            <div class="tm-club-shield" style="--club-color:${esc(e.color)};">
                                <img src="${esc(e.escudo)}" alt="${esc(e.nombre)}" loading="lazy">
                            </div>
                            <div>
                                <div class="tm-club-name">${esc(e.nombre)}</div>
                                <div style="font-size:0.73rem; color:var(--text-muted); display:flex; align-items:center; gap:6px; margin-top:2px;">
                                    <span class="tm-color-dot" style="background:${esc(e.color)};"></span>
                                    <span>${esc(e.color)}</span>
                                </div>
                            </div>
                        </div>
                    </td>
                    <td><span class="tm-code-badge">${esc(e.id.toUpperCase())}</span></td>
                    <td>${divPill}</td>
                    <td>${rosterCell}</td>
                    <td>${originPill}</td>
                    <td style="text-align:right; white-space:nowrap;">
                        <a href="/equipo/${esc(e.id)}" class="tm-btn-ghost tm-btn-sm" title="Ver ficha pública del equipo">
                            <i class="fa-solid fa-eye"></i>
                        </a>
                        <button type="button" class="tm-btn-ghost tm-btn-sm" data-edit-team="${esc(e.id)}" title="Actualizar escudo o plantilla .txt">
                            <i class="fa-solid fa-pen-to-square"></i> Gestionar
                        </button>
                        ${e.es_personalizado ? `<button type="button" class="tm-btn-danger tm-btn-sm" data-del-team="${esc(e.id)}" title="Eliminar equipo personalizado"><i class="fa-solid fa-trash"></i></button>` : ''}
                    </td>
                </tr>`;
            })
            .join('');

        $$('[data-edit-team]', tbody).forEach((btn) => {
            btn.addEventListener('click', () => {
                const team = state.equipos.find((x) => x.id === btn.dataset.editTeam);
                if (team) openTeamModal('edit', team);
            });
        });

        $$('[data-del-team]', tbody).forEach((btn) => {
            btn.addEventListener('click', () => handleDeleteTeam(btn.dataset.delTeam));
        });
    }

    function populateFolderSelect() {
        const sel = $('#tmCarpetaDestino');
        const info = state.carpetasInfo;
        const notice = $('#seasonStateNotice');

        sel.innerHTML = '';
        (info.carpetas || []).forEach((c) => {
            const opt = document.createElement('option');
            opt.value = c.nombre;
            opt.textContent = `${c.nombre} (${c.archivos} plantillas)`;
            if (c.nombre === info.carpeta_por_defecto) opt.selected = true;
            sel.appendChild(opt);
        });

        const optNew = document.createElement('option');
        optNew.value = '__custom__';
        optNew.textContent = '+ Crear nueva subcarpeta...';
        sel.appendChild(optNew);

        if (info.temporada_iniciada) {
            notice.innerHTML = `<i class="fa-solid fa-circle-info"></i> <strong>Temporada iniciada:</strong> Puedes elegir en qué carpeta de <code>competiciones/Liga/</code> guardar la plantilla (por defecto <strong>${esc(info.carpeta_por_defecto)}</strong> o <strong>PreMercado</strong>).`;
        } else {
            notice.innerHTML = `<i class="fa-solid fa-circle-info"></i> <strong>Temporada sin iniciar / vacía:</strong> La plantilla se guardará por defecto en <code>competiciones/Liga/PreMercado/</code>.`;
        }
        $('#tmCarpetaCustom').hidden = true;
    }

    function renderFictionalGallery() {
        const grid = $('#fictionalShieldsGrid');
        const list = state.escudosFicticios.filter(
            (s) => state.shapeFilter === 'all' || s.silueta === state.shapeFilter
        );

        grid.innerHTML = list
            .map(
                (s) => `<button type="button" class="tm-shield-card ${state.selectedFicticioId === s.id ? 'is-selected' : ''}" data-fic-id="${esc(s.id)}" title="${esc(s.nombre)}">
                    <img src="${esc(s.url)}" alt="${esc(s.nombre)}" loading="lazy">
                    <span class="sh-name">${esc(s.nombre)}</span>
                </button>`
            )
            .join('');

        $$('[data-fic-id]', grid).forEach((btn) => {
            btn.addEventListener('click', () => {
                state.selectedFicticioId = btn.dataset.ficId;
                const spec = state.escudosFicticios.find((x) => x.id === state.selectedFicticioId);
                if (spec && state.modalMode === 'create') {
                    $('#tmColor').value = spec.c1;
                    $('#tmColorHex').value = spec.c1;
                }
                renderFictionalGallery();
                updateLivePreview();
            });
        });
    }

    function setShieldMode(mode) {
        state.shieldMode = mode;
        $$('.tm-shield-tab').forEach((t) => t.classList.toggle('is-active', t.dataset.shieldMode === mode));
        $('#paneShieldFicticio').hidden = mode !== 'ficticio';
        $('#paneShieldReal').hidden = mode !== 'real_url';
        $('#paneShieldArchivo').hidden = mode !== 'archivo';
        updateLivePreview();
    }

    function updateLivePreview() {
        const nombre = $('#tmNombreLargo').value.trim() || 'Nombre del Nuevo Club';
        const code = ($('#tmCodigoCorto').value || '').trim().toLowerCase() || '---';
        const color = $('#tmColor').value || '#0d9488';
        const carpSel = $('#tmCarpetaDestino').value === '__custom__'
            ? ($('#tmCarpetaCustom').value.trim() || 'PreMercado')
            : ($('#tmCarpetaDestino').value || 'PreMercado');

        $('#previewTeamName').textContent = nombre;
        $('#previewCodeBadge').textContent = code.toUpperCase();
        $('#previewCodeBadge').style.background = color;
        $('#previewShieldWrap').style.borderColor = color;
        $('#previewFolderBadge').textContent = `competiciones/Liga/${carpSel}/${code}.txt`;

        const monEl = $('#previewMonogram');
        monEl.hidden = true;

        if (state.shieldMode === 'mantener' && state.editingTeam) {
            $('#previewShieldImg').src = state.editingTeam.escudo;
            $('#previewShieldSource').textContent = 'Manteniendo el escudo actual del club';
        } else if (state.shieldMode === 'ficticio') {
            const spec = state.escudosFicticios.find((s) => s.id === state.selectedFicticioId) || state.escudosFicticios[0];
            if (spec) {
                $('#previewShieldImg').src = spec.url;
                const stamp = $('#tmEstamparIniciales').checked;
                $('#previewShieldSource').textContent = `Escudo ficticio: ${spec.nombre}${stamp ? ' (+ iniciales estampadas)' : ''}`;
                if (stamp && code !== '---') {
                    monEl.textContent = code.toUpperCase();
                    monEl.hidden = false;
                }
            }
        } else if (state.shieldMode === 'real_url') {
            if (state.selectedRealUrl) {
                $('#previewShieldImg').src = state.selectedRealUrl;
                $('#previewShieldSource').textContent = `Escudo real seleccionado: ${state.selectedRealTitle}`;
            } else {
                $('#previewShieldSource').textContent = 'Usa el buscador inferior para elegir un escudo real';
            }
        } else if (state.shieldMode === 'archivo') {
            const f = $('#tmEscudoArchivo').files && $('#tmEscudoArchivo').files[0];
            if (f) {
                $('#previewShieldImg').src = URL.createObjectURL(f);
                $('#previewShieldSource').textContent = `Archivo propio: ${f.name}`;
            } else {
                $('#previewShieldSource').textContent = 'Selecciona un archivo PNG/JPG desde tu ordenador';
            }
        }

        // Validación visual del código en modo creación
        const hint = $('#tmCodeHint');
        if (state.modalMode === 'create') {
            const exists = state.equipos.some((e) => e.id === code) || code === 'lib';
            if (code !== '---' && exists) {
                hint.textContent = `⚠ El código "${code.toUpperCase()}" ya existe. Elige otras 3 letras.`;
                hint.style.color = '#b91c1c';
            } else if (code !== '---' && !/^[a-z0-9]{3}$/.test(code)) {
                hint.textContent = 'Debe contener exactamente 3 letras o dígitos.';
                hint.style.color = '#b45309';
            } else {
                hint.textContent = `Se guardará como ${code}.txt y static/escudos/${code}.png`;
                hint.style.color = '';
            }
        }
    }

    function openTeamModal(mode = 'create', team = null) {
        state.modalMode = mode;
        state.editingTeam = team;
        state.codeManuallyEdited = false;
        state.selectedRealUrl = '';
        state.selectedRealTitle = '';

        $('#formTeam').reset();
        $('#formTeamFeedback').hidden = true;
        $('#txtPreviewFeedback').hidden = true;
        $('#realShieldResults').innerHTML = '';
        populateFolderSelect();

        if (mode === 'create') {
            $('#modalTeamTitle').textContent = 'Agregar Nuevo Equipo';
            $('#modalTeamSub').textContent = 'Sube la plantilla .txt ESMS, define el nombre largo y código de 3 letras, y elige un escudo real o ficticio.';
            $('#btnSubmitTeam').innerHTML = '<i class="fa-solid fa-check"></i> Crear Equipo';
            $('#tmCodigoCorto').disabled = false;
            $('#tmNombreLargo').disabled = false;
            $('#tmDivision').disabled = false;
            $('#tmColor').disabled = false;
            $('#tmColorHex').disabled = false;
            $('#tmArchivoTxt').required = true;
            $('#tmTxtLabel').textContent = 'Subir fichero .txt de la plantilla *';
            $('#tabKeepShield').hidden = true;
            state.selectedFicticioId = 'ficticio_01';
            $('#tmColor').value = '#be123c';
            $('#tmColorHex').value = '#be123c';
            setShieldMode('ficticio');
        } else {
            $('#modalTeamTitle').textContent = `Gestionar: ${team.nombre} (${team.id.toUpperCase()})`;
            $('#modalTeamSub').textContent = team.es_personalizado
                ? 'Actualiza la plantilla .txt, el escudo o los datos de este equipo personalizado.'
                : 'Club oficial Visual ESMS: puedes actualizar su plantilla .txt o cambiar su escudo.';
            $('#btnSubmitTeam').innerHTML = '<i class="fa-solid fa-floppy-disk"></i> Guardar Cambios';
            $('#tmNombreLargo').value = team.nombre;
            $('#tmCodigoCorto').value = team.id.toUpperCase();
            $('#tmDivision').value = String(team.division);
            $('#tmColor').value = team.color || '#0f172a';
            $('#tmColorHex').value = team.color || '#0f172a';
            $('#tmCodigoCorto').disabled = true;
            $('#tmNombreLargo').disabled = !team.es_personalizado;
            $('#tmDivision').disabled = !team.es_personalizado;
            $('#tmColor').disabled = !team.es_personalizado;
            $('#tmColorHex').disabled = !team.es_personalizado;
            $('#tmArchivoTxt').required = false;
            $('#tmTxtLabel').textContent = 'Subir nueva plantilla .txt (opcional)';
            $('#tabKeepShield').hidden = false;
            $('#realShieldQuery').value = team.nombre;
            setShieldMode('mantener');
        }

        renderFictionalGallery();
        updateLivePreview();
        $('#modalTeam').hidden = false;
    }

    async function handleSearchRealShield() {
        const q = ($('#realShieldQuery').value || $('#tmNombreLargo').value || '').trim();
        if (q.length < 2) {
            $('#realShieldStatus').textContent = 'Escribe al menos 2 caracteres del nombre del equipo.';
            return;
        }
        $('#realShieldQuery').value = q;
        const btn = $('#btnSearchRealShield');
        btn.disabled = true;
        $('#realShieldStatus').textContent = `Buscando escudos reales para "${q}"...`;
        $('#realShieldResults').innerHTML = '';

        try {
            const res = await fetch(`/api/admin/equipos/buscar-escudo?q=${encodeURIComponent(q)}`);
            const data = await res.json();
            if (!res.ok || data.status !== 'ok') {
                $('#realShieldStatus').textContent = data.error || 'Error buscando escudos.';
                return;
            }
            const items = data.resultados || [];
            if (!items.length) {
                $('#realShieldStatus').textContent = `No se encontraron escudos reales para "${q}". Prueba con otro nombre o elige uno de los 32 escudos ficticios.`;
                return;
            }
            $('#realShieldStatus').textContent = `${items.length} escudos encontrados. Haz clic en el que quieras usar:`;
            $('#realShieldResults').innerHTML = items
                .map(
                    (it, idx) => `<button type="button" class="tm-shield-card" data-real-idx="${idx}" data-real-url="${esc(it.url)}" data-real-title="${esc(it.titulo)}">
                        <img src="${esc(it.url)}" alt="${esc(it.titulo)}">
                        <span class="sh-name">${esc(it.titulo)}</span>
                        <span class="sh-sub">${esc(it.fuente)}</span>
                    </button>`
                )
                .join('');

            $$('[data-real-url]', $('#realShieldResults')).forEach((card) => {
                card.addEventListener('click', () => {
                    $$('[data-real-url]', $('#realShieldResults')).forEach((c) => c.classList.remove('is-selected'));
                    card.classList.add('is-selected');
                    state.selectedRealUrl = card.dataset.realUrl;
                    state.selectedRealTitle = card.dataset.realTitle;
                    updateLivePreview();
                });
            });
        } catch (err) {
            $('#realShieldStatus').textContent = `Error de red: ${err.message}`;
        } finally {
            btn.disabled = false;
        }
    }

    async function handlePreviewTxt() {
        const input = $('#tmArchivoTxt');
        const fb = $('#txtPreviewFeedback');
        fb.hidden = true;
        if (!input.files || !input.files.length) return;

        const fd = new FormData();
        fd.append('archivo_txt', input.files[0]);
        try {
            const res = await fetch('/api/admin/equipos/previsualizar-txt', { method: 'POST', body: fd });
            const data = await res.json();
            fb.hidden = false;
            if (res.ok && data.status === 'ok') {
                const nombres = (data.muestra || []).map((j) => j.nombre).join(', ');
                fb.className = 'tm-alert is-ok';
                fb.innerHTML = `<i class="fa-solid fa-circle-check"></i> Plantilla ESMS válida: <strong>${data.total_jugadores} jugadores detectados</strong> (${esc(nombres)}…).`;
            } else {
                fb.className = 'tm-alert is-error';
                fb.textContent = data.error || 'Formato .txt no válido.';
            }
        } catch (err) {
            fb.hidden = false;
            fb.className = 'tm-alert is-error';
            fb.textContent = `Error validando plantilla: ${err.message}`;
        }
    }

    async function handleTeamSubmit(ev) {
        ev.preventDefault();
        const fb = $('#formTeamFeedback');
        fb.hidden = true;
        const btn = $('#btnSubmitTeam');
        btn.disabled = true;

        try {
            const fd = new FormData();
            const carpVal = $('#tmCarpetaDestino').value === '__custom__'
                ? $('#tmCarpetaCustom').value.trim()
                : $('#tmCarpetaDestino').value;

            fd.append('nombre_largo', $('#tmNombreLargo').value.trim());
            fd.append('codigo_corto', $('#tmCodigoCorto').value.trim().toLowerCase());
            fd.append('color', $('#tmColor').value);
            fd.append('division', $('#tmDivision').value);
            fd.append('carpeta_destino', carpVal);
            fd.append('escudo_modo', state.shieldMode);
            fd.append('ficticio_id', state.selectedFicticioId);
            fd.append('estampar_iniciales', $('#tmEstamparIniciales').checked ? '1' : '0');
            fd.append('escudo_url', state.selectedRealUrl);

            const txtFile = $('#tmArchivoTxt').files && $('#tmArchivoTxt').files[0];
            if (txtFile) fd.append('archivo_txt', txtFile);

            const imgFile = $('#tmEscudoArchivo').files && $('#tmEscudoArchivo').files[0];
            if (imgFile) fd.append('escudo_archivo', imgFile);

            const url = state.modalMode === 'create'
                ? '/api/admin/equipos'
                : `/api/admin/equipos/${encodeURIComponent(state.editingTeam.id)}/actualizar`;

            const res = await fetch(url, { method: 'POST', body: fd });
            const data = await res.json();
            if (!res.ok || data.status !== 'ok') {
                fb.className = 'tm-alert is-error';
                fb.textContent = data.error || 'No se pudo guardar el equipo.';
                fb.hidden = false;
                return;
            }

            await refreshTeams();
            $('#modalTeam').hidden = true;
        } catch (err) {
            fb.className = 'tm-alert is-error';
            fb.textContent = `Error de red: ${err.message}`;
            fb.hidden = false;
        } finally {
            btn.disabled = false;
        }
    }

    async function handleDeleteTeam(cod) {
        const team = state.equipos.find((e) => e.id === cod);
        const label = team ? `${team.nombre} (${cod.toUpperCase()})` : cod.toUpperCase();
        if (!confirm(`¿Seguro que deseas eliminar permanentemente el equipo personalizado ${label}, su escudo y sus plantillas .txt?`)) return;
        const res = await fetch(`/api/admin/equipos/${encodeURIComponent(cod)}`, { method: 'DELETE' });
        const data = await res.json();
        if (!res.ok) {
            alert(data.error || 'No se pudo eliminar el equipo.');
            return;
        }
        await refreshTeams();
    }

    document.addEventListener('DOMContentLoaded', () => {
        try {
            const boot = JSON.parse($('#tmBootstrapData').textContent || '{}');
            state.equipos = boot.equipos || [];
            state.carpetasInfo = boot.carpetas_info || state.carpetasInfo;
            state.escudosFicticios = boot.escudos_ficticios || [];
        } catch (err) {
            console.error('Error leyendo bootstrap de equipos:', err);
        }

        renderKpis();
        renderTeamsTable();

        $('#btnOpenAddTeam').addEventListener('click', () => openTeamModal('create'));
        $('#btnCloseModalTeam').addEventListener('click', () => { $('#modalTeam').hidden = true; });
        $('#btnCancelModalTeam').addEventListener('click', () => { $('#modalTeam').hidden = true; });

        $('#teamSearchInput').addEventListener('input', renderTeamsTable);
        $$('[data-div-filter]').forEach((btn) => {
            btn.addEventListener('click', () => {
                state.divFilter = btn.dataset.divFilter;
                $$('[data-div-filter]').forEach((b) => b.classList.toggle('is-active', b === btn));
                renderTeamsTable();
            });
        });

        $$('[data-shield-mode]').forEach((tab) => {
            tab.addEventListener('click', () => setShieldMode(tab.dataset.shieldMode));
        });

        $$('#fictionalShapeFilters [data-shape]').forEach((btn) => {
            btn.addEventListener('click', () => {
                state.shapeFilter = btn.dataset.shape;
                $$('#fictionalShapeFilters [data-shape]').forEach((b) => b.classList.toggle('is-active', b === btn));
                renderFictionalGallery();
            });
        });

        $('#tmNombreLargo').addEventListener('input', () => {
            if (state.modalMode === 'create' && !state.codeManuallyEdited) {
                $('#tmCodigoCorto').value = normalizeCodeSuggestion($('#tmNombreLargo').value).toUpperCase();
            }
            if (!$('#realShieldQuery').value) {
                $('#realShieldQuery').placeholder = `Buscar escudo de ${$('#tmNombreLargo').value || 'equipo real'}...`;
            }
            updateLivePreview();
        });

        $('#tmCodigoCorto').addEventListener('input', () => {
            state.codeManuallyEdited = true;
            updateLivePreview();
        });

        $('#tmColor').addEventListener('input', () => {
            $('#tmColorHex').value = $('#tmColor').value;
            updateLivePreview();
        });

        $('#tmColorHex').addEventListener('input', () => {
            const v = $('#tmColorHex').value.trim();
            if (/^#[0-9a-fA-F]{6}$/.test(v)) {
                $('#tmColor').value = v;
                updateLivePreview();
            }
        });

        $('#tmCarpetaDestino').addEventListener('change', () => {
            $('#tmCarpetaCustom').hidden = $('#tmCarpetaDestino').value !== '__custom__';
            updateLivePreview();
        });
        $('#tmCarpetaCustom').addEventListener('input', updateLivePreview);
        $('#tmEstamparIniciales').addEventListener('change', updateLivePreview);
        $('#tmArchivoTxt').addEventListener('change', handlePreviewTxt);
        $('#tmEscudoArchivo').addEventListener('change', updateLivePreview);
        $('#btnSearchRealShield').addEventListener('click', handleSearchRealShield);
        $('#realShieldQuery').addEventListener('keydown', (ev) => {
            if (ev.key === 'Enter') {
                ev.preventDefault();
                handleSearchRealShield();
            }
        });
        $('#formTeam').addEventListener('submit', handleTeamSubmit);
    });
})();
