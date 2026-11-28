/* ==========================================================================
   Visual ESMS — CONTROLADOR INTERACTIVO DE INICIO (static/inicio.js)
   Sin dependencias externas. Gestiona fallback SVG local para trofeos y
   banderas dentro de .home-workspace y filtrado instantáneo de módulos.
   ========================================================================== */
(function () {
    'use strict';

    const TROPHY_FALLBACK_URI =
        'data:image/svg+xml;utf8,' +
        encodeURIComponent(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 72">' +
            '<path d="M18 10h28v16c0 9-6.2 16-14 16s-14-7-14-16V10z" fill="#e11d48" stroke="#fecdd3" stroke-width="2.5"/>' +
            '<path d="M18 15h-7c0 9 3.5 14 8.5 14M46 15h7c0 9-3.5 14-8.5 14" fill="none" stroke="#fb7185" stroke-width="2.5" stroke-linecap="round"/>' +
            '<rect x="28" y="42" width="8" height="12" fill="#fda4af"/>' +
            '<rect x="20" y="54" width="24" height="7" rx="2.5" fill="#9f1239" stroke="#fecdd3" stroke-width="1.5"/>' +
            '</svg>'
        );

    const FLAG_FALLBACK_URI =
        'data:image/svg+xml;utf8,' +
        encodeURIComponent(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 36 36">' +
            '<circle cx="18" cy="18" r="16" fill="#1e3a8a" stroke="#60a5fa" stroke-width="2"/>' +
            '<ellipse cx="18" cy="18" rx="8" ry="15" fill="none" stroke="#93c5fd" stroke-width="1.5"/>' +
            '<path d="M3 18h30M6 11h24M6 25h24" stroke="#93c5fd" stroke-width="1.4"/>' +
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
        if (!img || img.dataset.homeFallbackApplied === '1') return;
        img.dataset.homeFallbackApplied = '1';
        img.src = img.dataset.fallback === 'flag' ? FLAG_FALLBACK_URI : TROPHY_FALLBACK_URI;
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

    function initModuleFilter(workspace) {
        const searchInput = workspace.querySelector('#homeModuleSearch');
        const clearBtn = workspace.querySelector('#homeSearchClear');
        const kbdHint = workspace.querySelector('.home-search-kbd');
        const chips = Array.from(workspace.querySelectorAll('.home-filter-chip'));
        const countEl = workspace.querySelector('#homeFilterCount');
        const emptyEl = workspace.querySelector('#homeEmptyFilter');
        const emptyResetBtn = workspace.querySelector('#homeEmptyReset');
        const columnsWrap = workspace.querySelector('.dashboard-columns');
        const leftCol = workspace.querySelector('.tool-groups-stack');
        const rightCol = workspace.querySelector('.home-sidebar-sticky');
        const groups = Array.from(workspace.querySelectorAll('.tool-group'));
        const cards = Array.from(workspace.querySelectorAll('[data-module-card]'));

        if (!searchInput || cards.length === 0) return;

        let activeCategory = 'all';

        const cardIndex = cards.map((card) => ({
            el: card,
            category: card.dataset.category || '',
            haystack: normalizeText(
                `${card.textContent || ''} ${card.dataset.keywords || ''}`
            ),
        }));

        function applyFilters() {
            const query = normalizeText(searchInput.value);
            const hasQuery = query.length > 0;

            if (clearBtn) clearBtn.hidden = !hasQuery;
            if (kbdHint) kbdHint.hidden = hasQuery;

            let visibleCount = 0;

            cardIndex.forEach((item) => {
                const catMatch =
                    activeCategory === 'all' || item.category === activeCategory;
                const queryMatch = !hasQuery || item.haystack.includes(query);
                const visible = catMatch && queryMatch;

                item.el.classList.toggle('is-hidden', !visible);
                if (visible) visibleCount += 1;
            });

            groups.forEach((group) => {
                const hasVisibleCard = group.querySelector(
                    '[data-module-card]:not(.is-hidden)'
                );
                group.classList.toggle('is-hidden', !hasVisibleCard);
            });

            if (columnsWrap) {
                const leftHasVisible =
                    leftCol && leftCol.querySelector('.tool-group:not(.is-hidden)');
                const rightHasVisible =
                    rightCol && rightCol.querySelector('.tool-group:not(.is-hidden)');

                if (leftCol) leftCol.classList.toggle('is-hidden', !leftHasVisible);
                if (rightCol) rightCol.classList.toggle('is-hidden', !rightHasVisible);
                columnsWrap.classList.toggle('is-hidden', !leftHasVisible && !rightHasVisible);
                columnsWrap.classList.toggle(
                    'is-single-col',
                    Boolean(leftHasVisible) !== Boolean(rightHasVisible)
                );
            }

            if (countEl) {
                countEl.textContent =
                    visibleCount === cardIndex.length
                        ? `${visibleCount} herramientas disponibles`
                        : `Mostrando ${visibleCount} de ${cardIndex.length}`;
            }

            if (emptyEl) {
                emptyEl.hidden = visibleCount > 0;
            }
        }

        function resetFilters() {
            activeCategory = 'all';
            searchInput.value = '';
            chips.forEach((chip) => {
                const isAll = (chip.dataset.filter || 'all') === 'all';
                chip.classList.toggle('is-active', isAll);
                chip.setAttribute('aria-pressed', isAll ? 'true' : 'false');
            });
            applyFilters();
        }

        chips.forEach((chip) => {
            chip.addEventListener('click', () => {
                activeCategory = chip.dataset.filter || 'all';
                chips.forEach((c) => {
                    const active = c === chip;
                    c.classList.toggle('is-active', active);
                    c.setAttribute('aria-pressed', active ? 'true' : 'false');
                });
                applyFilters();
            });
        });

        searchInput.addEventListener('input', applyFilters);

        if (clearBtn) {
            clearBtn.addEventListener('click', () => {
                searchInput.value = '';
                applyFilters();
                searchInput.focus();
            });
        }

        if (emptyResetBtn) {
            emptyResetBtn.addEventListener('click', () => {
                resetFilters();
                searchInput.focus();
            });
        }

        document.addEventListener('keydown', (ev) => {
            if (ev.key === '/' && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
                const tag = (document.activeElement && document.activeElement.tagName) || '';
                const isEditable =
                    tag === 'INPUT' ||
                    tag === 'TEXTAREA' ||
                    tag === 'SELECT' ||
                    (document.activeElement && document.activeElement.isContentEditable);
                if (!isEditable) {
                    ev.preventDefault();
                    searchInput.focus();
                    searchInput.select();
                }
            } else if (ev.key === 'Escape' && document.activeElement === searchInput) {
                if (searchInput.value) {
                    searchInput.value = '';
                    applyFilters();
                } else {
                    searchInput.blur();
                }
            }
        });

        applyFilters();
    }

    document.addEventListener('DOMContentLoaded', () => {
        const workspace = document.querySelector('.home-workspace');
        if (!workspace) return;

        initImageFallbacks(workspace);
        initModuleFilter(workspace);
    });
})();
