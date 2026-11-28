/* ==========================================================================
   Visual ESMS — INTERACCIÓN DE VISTA DE COMPETICIÓN PERSONALIZADA
   Archivo: static/competicion_custom.js
   ========================================================================== */
(function () {
    'use strict';

    document.addEventListener('DOMContentLoaded', () => {
        const ws = document.querySelector('.cc-workspace');
        if (!ws) return;

        // Pestañas principales
        const tabs = Array.from(ws.querySelectorAll('.cc-tab'));
        const panels = Array.from(ws.querySelectorAll('[data-cc-panel]'));

        function activateTab(tabKey) {
            tabs.forEach((t) => {
                const active = t.dataset.ccTab === tabKey;
                t.classList.toggle('is-active', active);
                t.setAttribute('aria-selected', active ? 'true' : 'false');
            });
            panels.forEach((p) => {
                p.hidden = p.dataset.ccPanel !== tabKey;
            });
        }

        tabs.forEach((tab) => {
            tab.addEventListener('click', () => activateTab(tab.dataset.ccTab));
        });

        if (window.location.hash === '#formato') {
            activateTab('formato');
        }

        // Navegador de jornadas
        const roundPills = Array.from(ws.querySelectorAll('.cc-round-pill'));
        const roundPanels = Array.from(ws.querySelectorAll('[data-round-panel]'));

        roundPills.forEach((pill) => {
            pill.addEventListener('click', () => {
                const target = pill.dataset.roundTarget;
                roundPills.forEach((p) => p.classList.toggle('is-active', p === pill));
                roundPanels.forEach((rp) => {
                    rp.hidden = rp.dataset.roundPanel !== target;
                });
            });
        });
    });
})();
