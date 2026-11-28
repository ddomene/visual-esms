/**
 * Carrusel En Vivo — ESMS 2.0 Broadcast Engine
 * Desacoplado del template, sin dependencias de Bootstrap ni manejadores inline.
 */
(function () {
    'use strict';

    const DEFAULT_CREST_SVG = 'data:image/svg+xml;utf8,' + encodeURIComponent(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">' +
        '<path d="M32 6 L54 14 V32 C54 45 43 54 32 58 C21 54 10 45 10 32 V14 Z" fill="#e2e8f0" stroke="#94a3b8" stroke-width="3"/>' +
        '<path d="M32 14 V50 M18 28 H46" stroke="#94a3b8" stroke-width="2.5" stroke-linecap="round"/>' +
        '</svg>'
    );

    const STORAGE_THEME_KEY = 'esms_carrusel_studio_dark';
    const STORAGE_VOICE_KEY = 'esms_carrusel_voice_name';
    const COMPACT_THRESHOLD_MS = 50;
    const WATCH_POLL_MS = 35000;
    const CINEMA_DURATION_MS = 3800;
    const COMP_HUB_URLS = {
        primera: '/primera',
        segunda: '/segunda',
        federacion: '/federacion',
        rey: '/coparey',
        regional: '/regional',
        supercopa: '/supercopa'
    };

    /** Estado global del reproductor y de la interfaz */
    const state = {
        data: null,
        isPlaying: false,
        isMuted: false,
        isVoiceActive: false,
        isWatchMode: false,
        isCompactView: false,
        isStudioDark: false,
        hasFinishedBroadcast: false,

        currentMinute: 0,
        lastEventIdx: -1,
        targetDurationSec: 120,
        speedMultiplier: 1,
        tickAccumulatorMs: 0,
        lastRafTs: 0,
        rafId: null,

        myClubId: '',
        feedFilter: 'ALL',
        virtualFilter: 'ALL',
        stadiumFilter: 'ALL',

        activeStatsMatchId: null,
        revealSpoilerStats: false,
        lastFocusedElement: null,

        audioCtx: null,
        activeAudioObj: null,
        selectedVoice: null,
        halftimeAnnounced: false,
        goalVariantIdx: 0,
        activeTimers: [],
        goalToastTimer: null,
        cinemaTimer: null,
        watchPollTimer: null,

        previousRanks: {},
        previousScores: {},
        liveMatchState: {},
        feedCount: 0,
        timelineBuckets: {}
    };

    const dom = {};

    /* ======================================================================
       UTILIDADES PURAS
       ====================================================================== */

    /**
     * Escapa caracteres peligrosos antes de insertar texto en innerHTML.
     * @param {*} val
     * @returns {string}
     */
    function escapeHtml(val) {
        if (val === null || val === undefined) return '';
        return String(val)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    /**
     * Elimina emojis Unicode y prefijos pictográficos de textos heredados del servidor.
     * @param {string} txt
     * @returns {string}
     */
    function stripLeadingEmoji(txt) {
        if (!txt) return '';
        return String(txt)
            .replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\uFE0F]/gu, '')
            .replace(/^\s+/, '')
            .trim();
    }

    /**
     * Lee un elemento del DOM por id sin lanzar excepciones.
     * @param {string} id
     * @returns {HTMLElement|null}
     */
    function $(id) {
        return document.getElementById(id);
    }

    /**
     * Devuelve la URL base de carrusel actual (/carrusel-en-vivo, /live-matchcast o /carrusel).
     * @returns {string}
     */
    function getBaseCarruselPath() {
        const path = window.location.pathname || '';
        if (path.indexOf('/carrusel-en-vivo') === 0) return '/carrusel-en-vivo';
        if (path.indexOf('/live-matchcast') === 0) return '/live-matchcast';
        return '/carrusel';
    }

    /**
     * Muestra una notificación UI no intrusiva sin colisionar con el banner de gol.
     * @param {string} message
     * @param {'info'|'success'|'error'} [variant='info']
     */
    function showUiToast(message, variant) {
        const container = dom.uiToastContainer;
        if (!container) return;

        const kind = variant || 'info';
        const iconMap = {
            success: 'fa-circle-check',
            error: 'fa-triangle-exclamation',
            info: 'fa-circle-info'
        };
        const toast = document.createElement('div');
        toast.className = 'carrusel-ui-toast is-' + kind;
        toast.innerHTML =
            '<i class="fa-solid ' + (iconMap[kind] || iconMap.info) + '" aria-hidden="true"></i>' +
            '<span>' + escapeHtml(message) + '</span>';

        container.appendChild(toast);
        setTimeout(function () {
            if (toast.parentNode) toast.parentNode.removeChild(toast);
        }, 3400);
    }

    /**
     * Construye el HTML de una etiqueta segura de escudo con respaldo local.
     * @param {string} src
     * @param {string} altText
     * @param {string} className
     * @returns {string}
     */
    function renderCrestImg(src, altText, className) {
        const safeSrc = src || DEFAULT_CREST_SVG;
        return '<img src="' + escapeHtml(safeSrc) + '" alt="' + escapeHtml(altText) + '" class="' + escapeHtml(className) + '" loading="lazy">';
    }

    /* ======================================================================
       SÍNTESIS DE AUDIO, LOCUCIÓN Y RESPUESTAS SONORAS
       ====================================================================== */

    function initAudioContext() {
        if (!state.audioCtx) {
            const Ctx = window.AudioContext || window.webkitAudioContext;
            if (Ctx) {
                state.audioCtx = new Ctx();
            }
        }
        if (state.audioCtx && state.audioCtx.state === 'suspended') {
            state.audioCtx.resume().catch(function () {});
        }
    }

    function stopAllAudioAndSpeech() {
        state.activeTimers.forEach(function (tid) { clearTimeout(tid); });
        state.activeTimers = [];

        if (state.activeAudioObj) {
            try {
                state.activeAudioObj.pause();
                state.activeAudioObj.currentTime = 0;
            } catch (e) {}
            state.activeAudioObj = null;
        }
        if ('speechSynthesis' in window) {
            try { window.speechSynthesis.cancel(); } catch (e) {}
        }
    }

    /**
     * Reduce suavemente el volumen del audio ambiental cuando el locutor habla.
     * @param {number} targetVol
     * @param {number} delayMs
     */
    function scheduleAudioDuck(targetVol, delayMs) {
        const audio = state.activeAudioObj;
        if (!audio) return;
        const tid = setTimeout(function () {
            if (state.activeAudioObj !== audio || state.isMuted) return;
            try {
                audio.volume = Math.max(0.08, Math.min(1, targetVol));
            } catch (e) {}
        }, delayMs || 0);
        state.activeTimers.push(tid);
    }

    function playAudioWithFallback(tipoClip, fallbackFn, options) {
        if (state.isMuted) return;
        initAudioContext();

        const opts = options || {};
        const startVol = typeof opts.volume === 'number' ? opts.volume : 0.78;

        try {
            if (state.activeAudioObj) {
                try {
                    state.activeAudioObj.pause();
                    state.activeAudioObj.currentTime = 0;
                } catch (errStop) {}
            }
            const audio = new Audio('/static/audio/events/' + encodeURIComponent(tipoClip) + '.mp3');
            audio.volume = startVol;
            state.activeAudioObj = audio;

            if (state.isVoiceActive && opts.duckForVoice) {
                scheduleAudioDuck(0.24, 520);
            }

            const p = audio.play();
            if (p && typeof p.catch === 'function') {
                p.catch(function () {
                    if (!state.isMuted && typeof fallbackFn === 'function') fallbackFn();
                });
            }
        } catch (e) {
            if (typeof fallbackFn === 'function') fallbackFn();
        }
    }

    /**
     * Genera un estallido acústico filtrado simulando grada de estadio (sin pitidos 8-bit).
     * @param {number} durationSec
     * @param {number} centerHz
     * @param {number} peakGain
     */
    function playStadiumNoiseBurst(durationSec, centerHz, peakGain) {
        if (state.isMuted || !state.audioCtx) return;
        try {
            const ctx = state.audioCtx;
            const now = ctx.currentTime;
            const sampleRate = ctx.sampleRate || 44100;
            const len = Math.max(1, Math.floor(sampleRate * durationSec));
            const buf = ctx.createBuffer(1, len, sampleRate);
            const data = buf.getChannelData(0);

            let b0 = 0;
            let b1 = 0;
            let b2 = 0;
            for (let i = 0; i < len; i++) {
                const white = Math.random() * 2 - 1;
                b0 = 0.99 * b0 + white * 0.055;
                b1 = 0.96 * b1 + white * 0.095;
                b2 = 0.85 * b2 + white * 0.145;
                data[i] = b0 + b1 + b2;
            }

            const src = ctx.createBufferSource();
            src.buffer = buf;

            const bp = ctx.createBiquadFilter();
            bp.type = 'bandpass';
            bp.frequency.setValueAtTime(centerHz || 620, now);
            bp.Q.setValueAtTime(1.15, now);

            const gain = ctx.createGain();
            gain.gain.setValueAtTime(0.001, now);
            gain.gain.exponentialRampToValueAtTime(peakGain || 0.24, now + Math.min(0.22, durationSec * 0.2));
            gain.gain.exponentialRampToValueAtTime(0.001, now + durationSec);

            src.connect(bp);
            bp.connect(gain);
            gain.connect(ctx.destination);
            src.start(now);
            src.stop(now + durationSec);
        } catch (e) {}
    }

    function playWarmBroadcastNote(freq, duration, vol, delayMs) {
        if (state.isMuted || !state.audioCtx) return;
        const tid = setTimeout(function () {
            if (state.isMuted || !state.audioCtx) return;
            try {
                const ctx = state.audioCtx;
                const now = ctx.currentTime;
                const osc1 = ctx.createOscillator();
                const osc2 = ctx.createOscillator();
                const lp = ctx.createBiquadFilter();
                const gain = ctx.createGain();

                osc1.type = 'sine';
                osc2.type = 'triangle';
                osc1.frequency.setValueAtTime(freq, now);
                osc2.frequency.setValueAtTime(freq * 2, now);

                lp.type = 'lowpass';
                lp.frequency.setValueAtTime(2200, now);

                gain.gain.setValueAtTime(0.001, now);
                gain.gain.exponentialRampToValueAtTime(vol || 0.09, now + 0.015);
                gain.gain.exponentialRampToValueAtTime(0.001, now + duration);

                const subGain = ctx.createGain();
                subGain.gain.setValueAtTime(0.22, now);

                osc1.connect(lp);
                osc2.connect(subGain);
                subGain.connect(lp);
                lp.connect(gain);
                gain.connect(ctx.destination);

                osc1.start(now);
                osc2.start(now);
                osc1.stop(now + duration);
                osc2.stop(now + duration);
            } catch (e) {}
        }, delayMs || 0);
        state.activeTimers.push(tid);
    }

    function playWhistleBurst(durationSec, delayMs) {
        if (state.isMuted || !state.audioCtx) return;
        const tid = setTimeout(function () {
            if (state.isMuted || !state.audioCtx) return;
            try {
                const ctx = state.audioCtx;
                const now = ctx.currentTime;

                const o1 = ctx.createOscillator();
                const o2 = ctx.createOscillator();
                const lfo = ctx.createOscillator();
                const lfoGain = ctx.createGain();
                const gain = ctx.createGain();

                o1.type = 'sine';
                o2.type = 'sine';
                o1.frequency.setValueAtTime(2740, now);
                o2.frequency.setValueAtTime(3085, now);

                // Trino natural de la bolita interna del silbato (~38 Hz)
                lfo.type = 'sine';
                lfo.frequency.setValueAtTime(38, now);
                lfoGain.gain.setValueAtTime(42, now);
                lfo.connect(lfoGain);
                lfoGain.connect(o1.frequency);
                lfoGain.connect(o2.frequency);

                gain.gain.setValueAtTime(0.001, now);
                gain.gain.exponentialRampToValueAtTime(0.09, now + 0.018);
                gain.gain.setValueAtTime(0.085, now + Math.max(0.02, durationSec - 0.04));
                gain.gain.exponentialRampToValueAtTime(0.001, now + durationSec);

                o1.connect(gain);
                o2.connect(gain);
                gain.connect(ctx.destination);

                lfo.start(now);
                o1.start(now);
                o2.start(now);
                lfo.stop(now + durationSec);
                o1.stop(now + durationSec);
                o2.stop(now + durationSec);
            } catch (e) {}
        }, delayMs || 0);
        state.activeTimers.push(tid);
    }

    function playCarruselChime() {
        if (state.isMuted) return;
        initAudioContext();
        playWarmBroadcastNote(523.25, 0.45, 0.08, 0);
        playWarmBroadcastNote(659.25, 0.55, 0.08, 95);
        playWarmBroadcastNote(783.99, 0.70, 0.07, 190);
    }

    function playWhistleSound(mode) {
        if (state.isMuted) return;
        initAudioContext();
        if (mode === 'fulltime') {
            playWhistleBurst(0.16, 0);
            playWhistleBurst(0.16, 250);
            playWhistleBurst(0.60, 520);
            playStadiumNoiseBurst(2.2, 680, 0.22);
        } else if (mode === 'halftime') {
            playWhistleBurst(0.18, 0);
            playWhistleBurst(0.48, 280);
            playStadiumNoiseBurst(1.4, 720, 0.14);
        } else {
            playWhistleBurst(0.24, 0);
        }
    }

    function playGoalSynth() {
        if (state.isMuted) return;
        initAudioContext();
        playStadiumNoiseBurst(2.5, 590, 0.26);
        playWarmBroadcastNote(523.25, 0.40, 0.09, 0);
        playWarmBroadcastNote(659.25, 0.45, 0.09, 90);
        playWarmBroadcastNote(783.99, 0.65, 0.09, 180);
    }

    function playRedCardSynth() {
        if (state.isMuted) return;
        initAudioContext();
        playWhistleBurst(0.15, 0);
        playWhistleBurst(0.28, 240);
        playStadiumNoiseBurst(1.5, 420, 0.16);
    }

    /* ======================================================================
       SELECCIÓN INTELIGENTE DE VOZ Y NORMALIZACIÓN DE LOCUCIÓN RADIOFÓNICA
       ====================================================================== */

    /**
     * Puntúa voces del navegador priorizando modelos neurales/naturales en español.
     * @param {SpeechSynthesisVoice} voice
     * @returns {number}
     */
    function getVoiceQualityScore(voice) {
        const name = (voice && voice.name || '').toLowerCase();
        const lang = (voice && voice.lang || '').toLowerCase();
        if (!lang.startsWith('es')) return -100;

        if (name.includes('natural') || name.includes('neural') || name.includes('online')) {
            if (name.includes('alvaro') || name.includes('álvaro')) return 120;
            if (name.includes('jorge')) return 116;
            if (name.includes('elvira')) return 112;
            if (name.includes('dalia') || name.includes('triana') || name.includes('teresa')) return 108;
            return 104;
        }
        if (name.includes('google')) {
            return lang === 'es-es' ? 96 : 92;
        }
        if (name.includes('monica') || name.includes('mónica') || name.includes('paulina') || name.includes('marisol') || name.includes('jorge')) {
            return 85;
        }
        if (name.includes('desktop') || name.includes('sapi') || name.includes('helena') || name.includes('sabina') || name.includes('pablo')) {
            return 12;
        }
        return lang === 'es-es' ? 50 : 40;
    }

    function formatVoiceLabel(voice) {
        const raw = (voice && voice.name) || 'Voz del sistema';
        const score = getVoiceQualityScore(voice);
        const clean = raw
            .replace(/Microsoft|Online|\(Natural\)|\(Neural\)|Desktop|Google/gi, '')
            .replace(/\s+/g, ' ')
            .trim();
        const tag = score >= 100 ? 'Natural HD' : (score >= 85 ? 'Cloud' : 'Clásica');
        return (clean || raw) + ' [' + tag + ']';
    }

    function updateVoiceQualityBadge(voice) {
        if (!dom.voiceQualityBadge) return;
        if (!voice) {
            dom.voiceQualityBadge.hidden = true;
            return;
        }
        const score = getVoiceQualityScore(voice);
        dom.voiceQualityBadge.hidden = false;
        dom.voiceQualityBadge.className = 'voice-quality-badge';
        if (score >= 100) {
            dom.voiceQualityBadge.classList.add('is-neural');
            dom.voiceQualityBadge.innerHTML = '<i class="fa-solid fa-wand-magic-sparkles" aria-hidden="true"></i><span>Voz Neural Natural</span>';
            dom.voiceQualityBadge.title = 'Voz neural de alta naturalidad activa.';
        } else if (score >= 85) {
            dom.voiceQualityBadge.classList.add('is-cloud');
            dom.voiceQualityBadge.innerHTML = '<i class="fa-solid fa-wave-square" aria-hidden="true"></i><span>Voz Fluida Cloud</span>';
            dom.voiceQualityBadge.title = 'Voz fluida de navegador activa.';
        } else {
            dom.voiceQualityBadge.classList.add('is-legacy');
            dom.voiceQualityBadge.innerHTML = '<i class="fa-solid fa-circle-info" aria-hidden="true"></i><span>Voz clásica SAPI</span>';
            dom.voiceQualityBadge.title = 'Este navegador solo expone voces SAPI clásicas. Microsoft Edge o Chrome ofrecen voces Neurales gratuitas.';
        }
    }

    function populateVoiceSelector() {
        if (!('speechSynthesis' in window) || typeof window.speechSynthesis.getVoices !== 'function') {
            if (dom.voiceQualityBadge) dom.voiceQualityBadge.hidden = true;
            return;
        }
        const voices = window.speechSynthesis.getVoices() || [];
        if (!voices.length) return;

        const esVoices = voices.filter(function (v) {
            return v.lang && v.lang.toLowerCase().startsWith('es');
        });
        const list = (esVoices.length ? esVoices : voices).slice().sort(function (a, b) {
            return getVoiceQualityScore(b) - getVoiceQualityScore(a);
        });

        let savedName = '';
        try {
            savedName = localStorage.getItem(STORAGE_VOICE_KEY) || localStorage.getItem('esms_selected_voice_name') || '';
        } catch (e) {}

        let chosen = null;
        if (dom.selectVoiceCarrusel) {
            let html = '';
            for (let i = 0; i < list.length; i++) {
                const v = list[i];
                const isSelected = savedName && v.name === savedName;
                if (isSelected) chosen = v;
                html += '<option value="' + escapeHtml(v.name) + '"' + (isSelected ? ' selected' : '') + '>' + escapeHtml(formatVoiceLabel(v)) + '</option>';
            }
            dom.selectVoiceCarrusel.innerHTML = html;
        }

        if (!chosen && list.length) {
            chosen = list[0];
            if (dom.selectVoiceCarrusel) dom.selectVoiceCarrusel.value = chosen.name;
        }
        state.selectedVoice = chosen;
        updateVoiceQualityBadge(chosen);
    }

    function onVoiceSelectionChanged(voiceName) {
        if (!('speechSynthesis' in window) || typeof window.speechSynthesis.getVoices !== 'function') return;
        const voices = window.speechSynthesis.getVoices() || [];
        let found = null;
        for (let i = 0; i < voices.length; i++) {
            if (voices[i].name === voiceName) {
                found = voices[i];
                break;
            }
        }
        if (found) {
            state.selectedVoice = found;
            updateVoiceQualityBadge(found);
            try { localStorage.setItem(STORAGE_VOICE_KEY, found.name); } catch (e) {}
            showUiToast('Locutor cambiado a ' + formatVoiceLabel(found), 'info');
            speakCarruselCommentary('Conexión de prueba desde la cabina de retransmisión.', true, { forceSpeak: true });
        }
    }

    function expandTeamAbbrev(name) {
        if (!name) return '';
        return String(name)
            .replace(/_/g, ' ')
            .replace(/\bRCD\b/gi, 'Real Club Deportivo')
            .replace(/\bR\.C\.D\.\b/gi, 'Real Club Deportivo')
            .replace(/\bFC\b/gi, 'Fútbol Club')
            .replace(/\bF\.C\.\b/gi, 'Fútbol Club')
            .replace(/\bUD\b/gi, 'Unión Deportiva')
            .replace(/\bCD\b/gi, 'Club Deportivo')
            .replace(/\bSD\b/gi, 'Sociedad Deportiva')
            .replace(/\bAD\b/gi, 'Agrupación Deportiva')
            .replace(/\bCF\b/gi, 'Club de Fútbol')
            .replace(/\bRC\b/gi, 'Real Club')
            .replace(/\bUE\b/gi, 'Unió Esportiva')
            .replace(/\bAt\.\s*/gi, 'Atlético ')
            .replace(/\s+/g, ' ')
            .trim();
    }

    function formatScoreForSpeech(scoreStr) {
        if (!scoreStr) return '';
        const m = String(scoreStr).match(/(\d+)\s*-\s*(\d+)/);
        if (!m) return String(scoreStr);
        const l = Number(m[1]);
        const v = Number(m[2]);
        if (l === 0 && v === 0) return 'empate sin goles';
        if (l === v) return 'empate a ' + l;
        return l + ' a ' + v;
    }

    function formatMinuteForSpeech(min, anadido) {
        const mNum = Number(min) || 0;
        const aNum = Number(anadido) || 0;
        if (aNum > 0) return 'minuto ' + mNum + ', más ' + aNum + ' de añadido';
        return 'minuto ' + mNum;
    }

    function cleanPlayerForSpeech(jugador) {
        if (!jugador) return '';
        return String(jugador)
            .replace(/_/g, ' ')
            .replace(/\(\s*pen\.?\s*\)/gi, 'de penalti')
            .replace(/\(\s*pp\s*\)/gi, 'en propia puerta')
            .replace(/\s+/g, ' ')
            .trim();
    }

    function speakCarruselCommentary(text, isHighPriority, options) {
        const opts = options || {};
        if (!opts.forceSpeak && (!state.isVoiceActive || state.isMuted)) return;
        if (!('speechSynthesis' in window) || !text) return;

        try {
            if (!state.selectedVoice) populateVoiceSelector();
            if (isHighPriority) window.speechSynthesis.cancel();

            const utter = new SpeechSynthesisUtterance(text);
            utter.lang = (state.selectedVoice && state.selectedVoice.lang) ? state.selectedVoice.lang : 'es-ES';
            if (state.selectedVoice) utter.voice = state.selectedVoice;
            utter.rate = typeof opts.rate === 'number' ? opts.rate : 1.05;
            utter.pitch = typeof opts.pitch === 'number' ? opts.pitch : 1.02;
            window.speechSynthesis.speak(utter);
        } catch (e) {}
    }

    function buildGoalCommentary(ev) {
        const minStr = formatMinuteForSpeech(ev.minuto, ev.anadido);
        const eq = expandTeamAbbrev(ev.equipo_nombre || '');
        const rival = expandTeamAbbrev(ev.rival_nombre || '');
        const loc = expandTeamAbbrev(ev.partido_local_nombre || '');
        const vis = expandTeamAbbrev(ev.partido_visitante_nombre || '');
        const jug = cleanPlayerForSpeech(ev.jugador);
        const scoreSpoken = formatScoreForSpeech(ev.score_str);

        if (ev.tipo === 'autogol') {
            return '¡Qué jugada más desafortunada en el ' + minStr + '! Gol en propia meta' + (jug ? ' de ' + jug : '') + ', que deja el marcador en ' + scoreSpoken + ' en el ' + loc + ' frente al ' + vis + '.';
        }

        const idx = state.goalVariantIdx++ % 3;
        if (idx === 0) {
            return '¡Gol en el ' + minStr + '! ' + (jug ? jug + ' marca para el ' + eq : 'Anota el ' + eq) + ', poniendo el ' + scoreSpoken + (rival ? ' ante el ' + rival : '') + '.';
        }
        if (idx === 1) {
            return '¡Se mueve el marcador en el ' + minStr + '! Tanto de ' + (jug || eq) + ' para el ' + eq + '. ' + loc + ' y ' + vis + ', ' + scoreSpoken + '.';
        }
        return '¡Balón al fondo de la red en el ' + minStr + '! Marca ' + (jug || eq) + ' y el ' + eq + ' sitúa el ' + scoreSpoken + '.';
    }

    function announceEventVoice(ev) {
        if (!state.isVoiceActive || state.isMuted) return;

        if (ev.es_gol) {
            const text = buildGoalCommentary(ev);
            const delayMs = state.isMuted ? 0 : 580;
            if (delayMs > 0) {
                const tid = setTimeout(function () {
                    speakCarruselCommentary(text, true, { rate: 1.08, pitch: 1.05 });
                }, delayMs);
                state.activeTimers.push(tid);
            } else {
                speakCarruselCommentary(text, true, { rate: 1.08, pitch: 1.05 });
            }
        } else if (ev.es_roja) {
            const minStr = formatMinuteForSpeech(ev.minuto, ev.anadido);
            const jug = cleanPlayerForSpeech(ev.jugador || 'un futbolista');
            const eq = expandTeamAbbrev(ev.equipo_nombre || '');
            const tid = setTimeout(function () {
                speakCarruselCommentary(
                    '¡Atención, tarjeta roja en el ' + minStr + '! Expulsado ' + jug + ', y el ' + eq + ' se queda con diez jugadores.',
                    true,
                    { rate: 1.02, pitch: 0.98 }
                );
            }, 380);
            state.activeTimers.push(tid);
        } else if (ev.tipo === 'penalti' && state.myClubId && (ev.partido_local_id === state.myClubId || ev.partido_visitante_id === state.myClubId)) {
            const loc = expandTeamAbbrev(ev.partido_local_nombre || '');
            const vis = expandTeamAbbrev(ev.partido_visitante_nombre || '');
            speakCarruselCommentary(
                '¡Máxima tensión en el ' + formatMinuteForSpeech(ev.minuto, ev.anadido) + '! Penalti señalado en el partido entre ' + loc + ' y ' + vis + '.',
                false,
                { rate: 1.05, pitch: 1.03 }
            );
        }
    }

    /* ======================================================================
       TEMA ESTUDIO TV / CLARO EDITORIAL Y PANTALLA COMPLETA
       ====================================================================== */

    function applyThemeState(isDark, persist) {
        state.isStudioDark = !!isDark;
        if (dom.workspace) {
            dom.workspace.classList.toggle('is-studio-dark', state.isStudioDark);
        }
        document.body.classList.toggle('carrusel-studio-body', state.isStudioDark);

        if (dom.btnToggleTheme) {
            dom.btnToggleTheme.classList.toggle('is-active', state.isStudioDark);
            dom.btnToggleTheme.setAttribute('aria-pressed', String(state.isStudioDark));
            dom.btnToggleTheme.innerHTML = state.isStudioDark
                ? '<i class="fa-solid fa-sun" aria-hidden="true"></i><span>Modo Claro Editorial</span>'
                : '<i class="fa-solid fa-moon" aria-hidden="true"></i><span>Modo Estudio TV</span>';
        }

        if (persist) {
            try {
                localStorage.setItem(STORAGE_THEME_KEY, state.isStudioDark ? '1' : '0');
            } catch (e) {}
        }
    }

    function loadInitialTheme() {
        let saved = false;
        try {
            saved = localStorage.getItem(STORAGE_THEME_KEY) === '1';
        } catch (e) {}
        applyThemeState(saved, false);
    }

    function toggleStudioTheme() {
        applyThemeState(!state.isStudioDark, true);
        showUiToast(
            state.isStudioDark ? 'Modo Estudio TV oscuro activado' : 'Modo Claro Editorial activado',
            'info'
        );
    }

    function syncFullscreenUI() {
        const isFs = !!document.fullscreenElement || document.body.classList.contains('is-fullscreen');
        document.body.classList.toggle('is-fullscreen', isFs);

        if (dom.btnFullscreen) {
            dom.btnFullscreen.classList.toggle('is-active', isFs);
            dom.btnFullscreen.innerHTML = isFs
                ? '<i class="fa-solid fa-compress" aria-hidden="true"></i><span>Salir Pantalla</span>'
                : '<i class="fa-solid fa-expand" aria-hidden="true"></i><span>Pantalla Completa</span>';
        }
        if (dom.btnHudFullscreen) {
            dom.btnHudFullscreen.classList.toggle('active', isFs);
        }
    }

    function toggleFullscreenMode() {
        const isCurrentlyFs = !!document.fullscreenElement || document.body.classList.contains('is-fullscreen');
        if (!isCurrentlyFs) {
            if (document.documentElement.requestFullscreen) {
                document.documentElement.requestFullscreen().catch(function () {
                    document.body.classList.add('is-fullscreen');
                    syncFullscreenUI();
                });
            } else {
                document.body.classList.add('is-fullscreen');
                syncFullscreenUI();
            }
        } else {
            if (document.fullscreenElement && document.exitFullscreen) {
                document.exitFullscreen().catch(function () {
                    document.body.classList.remove('is-fullscreen');
                    syncFullscreenUI();
                });
            } else {
                document.body.classList.remove('is-fullscreen');
                syncFullscreenUI();
            }
        }
    }

    /* ======================================================================
       INDEXADO DE DATOS Y ESTADO EN VIVO DE PARTIDOS
       ====================================================================== */

    function rebuildTimelineBuckets() {
        state.timelineBuckets = {};
        const events = (state.data && state.data.master_timeline) || [];
        for (let i = 0; i < events.length; i++) {
            const ev = events[i];
            const m = Number(ev.minuto) || 0;
            if (!state.timelineBuckets[m]) state.timelineBuckets[m] = [];
            state.timelineBuckets[m].push({ idx: i, ev: ev });
        }
    }

    function resetLiveMatchState() {
        state.liveMatchState = {};
        state.previousScores = {};
        const partidos = (state.data && state.data.partidos) || [];
        for (let i = 0; i < partidos.length; i++) {
            const p = partidos[i];
            state.liveMatchState[p.id] = {
                gl: 0,
                gv: 0,
                tags: [],
                started: false,
                finished: false
            };
            state.previousScores[p.id] = '0 - 0';
        }
    }

    /* ======================================================================
       NAVEGACIÓN SPA ENTRE COMPETICIONES Y JORNADAS
       ====================================================================== */

    function detectRoundOrderDescending() {
        const list = (state.data && state.data.jornadas_disponibles) || [];
        if (list.length < 2) return false;
        const firstNum = Number(list[0].numero || 0);
        const lastNum = Number(list[list.length - 1].numero || 0);
        return firstNum > lastNum;
    }

    function getAdjacentRoundClave(stepOlder) {
        const list = (state.data && state.data.jornadas_disponibles) || [];
        if (list.length <= 1 || !dom.selectRonda) return null;
        const curIdx = dom.selectRonda.selectedIndex;
        if (curIdx < 0) return null;

        const isDesc = detectRoundOrderDescending();
        // Si la lista está ordenada de mayor a menor (J20..J1), "Anterior" (+older) suma índice; "Siguiente" resta.
        const delta = isDesc ? (stepOlder ? 1 : -1) : (stepOlder ? -1 : 1);
        let candidate = curIdx + delta;
        while (candidate >= 0 && candidate < list.length) {
            if (list[candidate].disponible !== false) {
                return list[candidate].clave;
            }
            candidate += delta;
        }
        return null;
    }

    function updateRoundSteppers() {
        if (dom.btnPrevRonda) {
            dom.btnPrevRonda.disabled = !getAdjacentRoundClave(true);
        }
        if (dom.btnNextRonda) {
            dom.btnNextRonda.disabled = !getAdjacentRoundClave(false);
        }
    }

    function populateRoundSelect() {
        if (!dom.selectRonda || !state.data) return;
        const list = state.data.jornadas_disponibles || [];
        const currentRonda = state.data.ronda_nombre || '';

        if (!list.length) {
            dom.selectRonda.innerHTML = '<option value="default">Sin jornadas</option>';
            dom.selectRonda.disabled = true;
            updateRoundSteppers();
            return;
        }

        dom.selectRonda.disabled = false;
        let html = '';
        for (let i = 0; i < list.length; i++) {
            const item = list[i];
            const selected = item.clave === currentRonda ? ' selected' : '';
            const suffix = item.disponible === false ? ' (Pendiente)' : '';
            html += '<option value="' + escapeHtml(item.clave) + '"' + selected + '>' + escapeHtml((item.etiqueta || item.clave) + suffix) + '</option>';
        }
        dom.selectRonda.innerHTML = html;
        updateRoundSteppers();
    }

    function populateMiClubSelect() {
        if (!dom.selectMiClub || !state.data) return;
        const prevVal = state.myClubId;
        const clubes = {};
        const partidos = state.data.partidos || [];
        for (let i = 0; i < partidos.length; i++) {
            const p = partidos[i];
            if (p.local_id) clubes[p.local_id] = p.local_nombre || p.local_id;
            if (p.visitante_id) clubes[p.visitante_id] = p.visitante_nombre || p.visitante_id;
        }

        const sorted = Object.keys(clubes).sort(function (a, b) {
            return clubes[a].localeCompare(clubes[b]);
        });

        let html = '<option value="">Ninguno (Vista Global)</option>';
        let foundPrev = false;
        for (let i = 0; i < sorted.length; i++) {
            const cid = sorted[i];
            if (cid === prevVal) foundPrev = true;
            html += '<option value="' + escapeHtml(cid) + '">' + escapeHtml(clubes[cid]) + '</option>';
        }
        dom.selectMiClub.innerHTML = html;

        if (foundPrev) {
            dom.selectMiClub.value = prevVal;
        } else {
            state.myClubId = '';
            dom.selectMiClub.value = '';
            if (state.virtualFilter === 'CLUB') state.virtualFilter = 'ALL';
            if (state.stadiumFilter === 'MY_CLUB') state.stadiumFilter = 'ALL';
            if (state.feedFilter === 'MY_CLUB') state.feedFilter = 'ALL';
        }
    }

    function fetchCarruselSPA(comp, ronda, skipPushState) {
        if (!comp) return;
        const targetRonda = ronda || 'default';
        const urlApi = '/api/carrusel/datos/' + encodeURIComponent(comp) + '/' + encodeURIComponent(targetRonda);

        if (dom.workspace) dom.workspace.style.opacity = '0.78';

        fetch(urlApi)
            .then(function (resp) {
                if (!resp.ok) throw new Error('HTTP ' + resp.status);
                return resp.json();
            })
            .then(function (json) {
                if (dom.workspace) dom.workspace.style.opacity = '1';
                if (!json || json.status !== 'ok' || !json.carrusel) {
                    showUiToast('No se pudieron cargar los datos de la jornada', 'error');
                    return;
                }
                state.data = json.carrusel;
                if (!skipPushState) {
                    const base = getBaseCarruselPath();
                    const actualRonda = state.data.ronda_nombre || targetRonda;
                    const newUrl = base + '/' + encodeURIComponent(comp) + '/' + encodeURIComponent(actualRonda);
                    try {
                        window.history.pushState({ comp: comp, ronda: actualRonda }, '', newUrl);
                    } catch (e) {}
                }
                reiniciarInterfazTrasCarga();
            })
            .catch(function (err) {
                if (dom.workspace) dom.workspace.style.opacity = '1';
                console.error('Error SPA carrusel:', err);
                showUiToast('Error al sincronizar el carrusel con el servidor', 'error');
            });
    }

    function cambiarCompeticionCarrusel(comp) {
        stopPlaybackAndAudio();
        fetchCarruselSPA(comp, 'default', false);
    }

    function cambiarRondaCarrusel(ronda) {
        stopPlaybackAndAudio();
        const comp = (dom.selectCompeticion && dom.selectCompeticion.value) || (state.data && state.data.comp_key) || 'primera';
        fetchCarruselSPA(comp, ronda, false);
    }

    function findLatestAvailableRoundClave() {
        const list = (state.data && state.data.jornadas_disponibles) || [];
        for (let i = 0; i < list.length; i++) {
            if (list[i].disponible !== false) return list[i].clave;
        }
        return list.length ? list[0].clave : 'default';
    }

    function stopPlaybackAndAudio() {
        state.isPlaying = false;
        if (state.rafId) {
            cancelAnimationFrame(state.rafId);
            state.rafId = null;
        }
        stopAllAudioAndSpeech();
        updatePlayPauseButton();
    }

    function reiniciarInterfazTrasCarga() {
        const d = state.data;
        if (!d) return;

        state.currentMinute = 0;
        state.lastEventIdx = -1;
        state.hasFinishedBroadcast = false;
        state.halftimeAnnounced = false;
        state.tickAccumulatorMs = 0;
        state.previousRanks = {};
        state.feedCount = 0;
        state.revealSpoilerStats = false;
        state.activeStatsMatchId = null;

        if (dom.workspace && d.comp_color) {
            dom.workspace.style.setProperty('--comp-color', d.comp_color);
        }

        // Actualizar hero header
        if (dom.heroCompIcon) {
            dom.heroCompIcon.className = 'fa-solid ' + (d.comp_icono || 'fa-trophy');
        }
        if (dom.heroCompName) dom.heroCompName.textContent = d.comp_nombre || '';
        if (dom.heroRoundName) dom.heroRoundName.textContent = d.ronda_nombre || '';
        if (dom.heroValMatches) dom.heroValMatches.textContent = String(d.total_partidos || 0);
        if (dom.heroValEvents) dom.heroValEvents.textContent = String((d.master_timeline || []).length);
        if (dom.heroValGoals) dom.heroValGoals.textContent = String(d.total_goles || 0);
        if (dom.hudStatusDesc) {
            const count = Number(d.total_partidos) || 0;
            dom.hudStatusDesc.textContent = 'Minuto a minuto sincronizado en ' + count + (count === 1 ? ' estadio' : ' estadios');
        }

        if (dom.selectCompeticion && d.comp_key) {
            dom.selectCompeticion.value = d.comp_key;
        }
        if (dom.btnExitToLeague) {
            dom.btnExitToLeague.href = COMP_HUB_URLS[d.comp_key] || '/clasificacion';
        }

        populateRoundSelect();
        populateMiClubSelect();
        rebuildTimelineBuckets();
        resetLiveMatchState();

        // Actualizar sala previa vs estado pendiente
        const hasMatches = (d.total_partidos || 0) > 0;
        if (dom.preCompIcon) {
            dom.preCompIcon.className = 'fa-solid ' + (d.comp_icono || 'fa-trophy');
        }
        if (dom.preTitle) {
            dom.preTitle.textContent = (d.comp_nombre || '') + ' — ' + (d.ronda_nombre || '');
        }
        if (dom.preStatPartidos) dom.preStatPartidos.textContent = String(d.total_partidos || 0);
        if (dom.preStatEventos) dom.preStatEventos.textContent = String((d.master_timeline || []).length);
        if (dom.preStatGoles) dom.preStatGoles.textContent = String(d.total_goles || 0);

        if (dom.preReadyBox) dom.preReadyBox.hidden = !hasMatches;
        if (dom.prePendingBox) dom.prePendingBox.hidden = hasMatches;

        if (dom.preCarruselScreen) dom.preCarruselScreen.hidden = false;
        if (dom.liveHudContainer) dom.liveHudContainer.hidden = true;

        // Limpiar alerta de impacto y restaurar paneles inferiores
        if (dom.standingImpactAlert) {
            dom.standingImpactAlert.hidden = true;
            dom.standingImpactAlert.className = 'standing-impact-banner';
        }

        // Renderizado fresco de tarjetas, marcadores en la barra, tabla y teletipo
        renderStadiumGrid();
        renderTimelineMarkers();
        resetTickerFeedPlaceholder();
        renderStandingsSectionVisibility();
        updateLiveKPIs(0);
        renderTablaVirtual(0);
        renderCrucesCopa(0);
        applyAllFilterChipsUI();
    }

    /* ======================================================================
       RENDERIZADO DEL TABLERO DE ESTADIOS, TIMELINE Y KPIS
       ====================================================================== */

    function renderStadiumGrid() {
        if (!dom.stadiumsGrid || !state.data) return;
        const partidos = state.data.partidos || [];
        if (dom.badgePartidosCount) {
            dom.badgePartidosCount.textContent = partidos.length + (partidos.length === 1 ? ' partido' : ' partidos');
        }

        let html = '';
        for (let i = 0; i < partidos.length; i++) {
            const p = partidos[i];
            const isMyClub = state.myClubId && (p.local_id === state.myClubId || p.visitante_id === state.myClubId);
            html +=
                '<article class="stadium-card' + (isMyClub ? ' is-my-club' : '') + '" data-partido-id="' + escapeHtml(p.id) + '" data-local-id="' + escapeHtml(p.local_id) + '" data-visitante-id="' + escapeHtml(p.visitante_id) + '">' +
                    '<div class="stadium-header-row">' +
                        '<span class="stadium-status" id="status-' + escapeHtml(p.id) + '">EN JUEGO</span>' +
                        '<div class="stadium-actions">' +
                            '<button type="button" class="btn-stadium-stats" data-action="open-stats" data-partido-id="' + escapeHtml(p.id) + '" title="Estadísticas del partido" aria-label="Estadísticas de ' + escapeHtml(p.local_nombre) + ' vs ' + escapeHtml(p.visitante_nombre) + '">' +
                                '<i class="fa-solid fa-chart-simple" aria-hidden="true"></i>' +
                            '</button>' +
                            '<a href="' + escapeHtml(p.url_reporte || '#') + '" class="link-stadium-report" title="Abrir crónica completa">' +
                                '<i class="fa-solid fa-file-lines" aria-hidden="true"></i>' +
                            '</a>' +
                        '</div>' +
                    '</div>' +
                    '<div class="match-teams-box">' +
                        '<div class="team-col">' +
                            renderCrestImg(p.local_escudo, p.local_nombre, 'team-crest-sm') +
                            '<span class="team-name-live" title="' + escapeHtml(p.local_nombre) + '">' + escapeHtml(p.local_nombre) + '</span>' +
                        '</div>' +
                        '<div class="live-score-pill" id="score-' + escapeHtml(p.id) + '">0 - 0</div>' +
                        '<div class="team-col">' +
                            renderCrestImg(p.visitante_escudo, p.visitante_nombre, 'team-crest-sm') +
                            '<span class="team-name-live" title="' + escapeHtml(p.visitante_nombre) + '">' + escapeHtml(p.visitante_nombre) + '</span>' +
                        '</div>' +
                    '</div>' +
                    '<div class="stadium-events-list" id="events-' + escapeHtml(p.id) + '">' +
                        '<span class="stadium-events-muted">Sin incidencias</span>' +
                    '</div>' +
                    '<div class="stadium-footer">' +
                        '<button type="button" class="stadium-footer-btn" data-action="open-stats" data-partido-id="' + escapeHtml(p.id) + '">' +
                            '<i class="fa-solid fa-chart-bar" aria-hidden="true"></i> Ver estadísticas' +
                        '</button>' +
                    '</div>' +
                '</article>';
        }
        dom.stadiumsGrid.innerHTML = html;
        applyStadiumCardFilters();
    }

    function renderTimelineMarkers() {
        if (!dom.timelineMarkers || !state.data) return;
        const maxMin = Number(state.data.max_minuto) || 90;
        const timeline = state.data.master_timeline || [];
        let html = '';

        for (let i = 0; i < timeline.length; i++) {
            const ev = timeline[i];
            if (!ev.es_gol && !ev.es_roja) continue;
            const pct = Math.min(100, Math.max(0, (Number(ev.minuto) / maxMin) * 100));
            const cls = ev.es_gol ? 'marker-goal' : 'marker-red';
            const title = (ev.minuto + '\' ') + (ev.es_gol ? ('Gol de ' + (ev.jugador || ev.equipo_nombre)) : ('Roja: ' + (ev.jugador || ev.equipo_nombre)));
            html += '<span class="timeline-marker-dot ' + cls + '" style="left:' + pct.toFixed(2) + '%" data-minute="' + escapeHtml(ev.minuto) + '" title="' + escapeHtml(title) + '"></span>';
        }
        dom.timelineMarkers.innerHTML = html;
    }

    /**
     * Actualiza los KPIs calculados estrictamente hasta `min` (sin spoilers futuros).
     * Cuando se alcanza el final del partido usa también los resúmenes oficiales como respaldo.
     * @param {number} min
     */
    function updateLiveKPIs(min) {
        const d = state.data;
        if (!d) return;

        const maxMin = Number(d.max_minuto) || 90;
        const partidos = d.partidos || [];
        let totalGoalsLive = 0;
        let topMatchName = '—';
        let topMatchGoals = 0;

        for (let i = 0; i < partidos.length; i++) {
            const p = partidos[i];
            const ms = state.liveMatchState[p.id] || { gl: 0, gv: 0 };
            const sumG = (ms.gl || 0) + (ms.gv || 0);
            totalGoalsLive += sumG;
            if (sumG > topMatchGoals) {
                topMatchGoals = sumG;
                topMatchName = (p.local_nombre || p.local_id) + ' ' + ms.gl + '-' + ms.gv + ' ' + (p.visitante_nombre || p.visitante_id);
            }
        }

        // Goleadores acumulados hasta `min`
        const scorerCounts = {};
        const timeline = d.master_timeline || [];
        for (let i = 0; i < timeline.length; i++) {
            const ev = timeline[i];
            if (Number(ev.minuto) > min) break;
            if (ev.es_gol && ev.jugador) {
                const key = ev.jugador + ' (' + (ev.equipo_id ? ev.equipo_id.toUpperCase() : '') + ')';
                scorerCounts[key] = (scorerCounts[key] || 0) + 1;
            }
        }
        let topScorerLabel = '—';
        let topScorerGoals = 0;
        const scorerKeys = Object.keys(scorerCounts);
        for (let i = 0; i < scorerKeys.length; i++) {
            const sk = scorerKeys[i];
            if (scorerCounts[sk] > topScorerGoals) {
                topScorerGoals = scorerCounts[sk];
                topScorerLabel = sk + ' (' + topScorerGoals + ')';
            }
        }

        // Si ha terminado el carrusel y hay resúmenes autoritativos del backend, priorizarlos si superan/completan
        if (min >= maxMin) {
            if (d.partido_top_goles && d.partido_top_goles.nombre) {
                topMatchName = d.partido_top_goles.nombre + ' (' + d.partido_top_goles.goles + ' goles)';
            }
            if (d.pichichi_jornada && d.pichichi_jornada.jugador) {
                topScorerLabel = d.pichichi_jornada.jugador + ' (' + d.pichichi_jornada.goles + ')';
            }
        } else if (topMatchGoals > 0) {
            topMatchName = topMatchName + ' (' + topMatchGoals + ')';
        }

        if (dom.kpiTotalGoles) dom.kpiTotalGoles.textContent = String(totalGoalsLive);
        if (dom.kpiPromedioGoles) {
            const avg = partidos.length > 0 ? (totalGoalsLive / partidos.length).toFixed(2) : '0.00';
            dom.kpiPromedioGoles.textContent = avg;
        }
        if (dom.kpiPartidoTop) dom.kpiPartidoTop.textContent = topMatchName;
        if (dom.kpiPichichi) dom.kpiPichichi.textContent = topScorerLabel;
    }

    /* ======================================================================
       MOTOR DE REPRODUCCIÓN, SCRUBBING Y ACTUALIZACIÓN MINUTO A MINUTO
       ====================================================================== */

    function iniciarCarruselEnVivo() {
        const d = state.data;
        if (!d || (d.total_partidos || 0) <= 0) {
            showUiToast('No hay partidos disponibles en esta ronda', 'info');
            return;
        }

        if (dom.preCarruselScreen) dom.preCarruselScreen.hidden = true;
        if (dom.liveHudContainer) dom.liveHudContainer.hidden = false;

        initAudioContext();
        playCarruselChime();
        playWhistleSound('short');

        if (state.isVoiceActive && !state.isMuted) {
            const compName = d.comp_nombre || 'la competición';
            const roundName = d.ronda_nombre || '';
            const tidKick = setTimeout(function () {
                speakCarruselCommentary(
                    '¡Comienza la jornada en directo! Conexión simultánea en ' + d.total_partidos + ' campos de ' + compName + (roundName ? ', ' + roundName : '') + '.',
                    true,
                    { rate: 1.05, pitch: 1.03 }
                );
            }, 340);
            state.activeTimers.push(tidKick);
        }

        if (state.currentMinute >= (Number(d.max_minuto) || 90)) {
            actualizarAExactoMinuto(0, true);
        } else {
            actualizarAExactoMinuto(state.currentMinute, true);
        }

        state.isPlaying = true;
        state.lastRafTs = 0;
        state.tickAccumulatorMs = 0;
        updatePlayPauseButton();
        scheduleNextFrame();
    }

    function togglePlayPause() {
        const d = state.data;
        if (!d) return;
        const maxMin = Number(d.max_minuto) || 90;

        if (!state.isPlaying && state.currentMinute >= maxMin) {
            actualizarAExactoMinuto(0, true);
            state.hasFinishedBroadcast = false;
        }

        state.isPlaying = !state.isPlaying;
        updatePlayPauseButton();
        if (state.isPlaying) {
            initAudioContext();
            state.lastRafTs = 0;
            scheduleNextFrame();
        } else if (state.rafId) {
            cancelAnimationFrame(state.rafId);
            state.rafId = null;
        }
    }

    function updatePlayPauseButton() {
        if (!dom.btnPlayPause) return;
        dom.btnPlayPause.classList.toggle('active', state.isPlaying);
        dom.btnPlayPause.setAttribute('aria-pressed', String(state.isPlaying));
        dom.btnPlayPause.innerHTML = state.isPlaying
            ? '<i class="fa-solid fa-pause" aria-hidden="true"></i><span>Pausa</span>'
            : '<i class="fa-solid fa-play" aria-hidden="true"></i><span>Reproducir</span>';
    }

    function scheduleNextFrame() {
        if (!state.isPlaying) return;
        state.rafId = requestAnimationFrame(onAnimationTick);
    }

    function onAnimationTick(ts) {
        if (!state.isPlaying || !state.data) return;
        if (!state.lastRafTs) state.lastRafTs = ts;
        const delta = Math.min(250, ts - state.lastRafTs);
        state.lastRafTs = ts;
        state.tickAccumulatorMs += delta;

        const maxMin = Number(state.data.max_minuto) || 90;
        const msPerMinute = Math.max(
            COMPACT_THRESHOLD_MS,
            (state.targetDurationSec * 1000) / (maxMin * state.speedMultiplier)
        );

        if (state.tickAccumulatorMs >= msPerMinute) {
            state.tickAccumulatorMs = 0;
            if (state.currentMinute < maxMin) {
                stepToMinuteIncremental(state.currentMinute + 1);
            } else {
                onCarruselTerminado();
                return;
            }
        }
        scheduleNextFrame();
    }

    function stepToMinuteIncremental(targetMin) {
        state.currentMinute = targetMin;
        updateHudMinuteUI(targetMin);

        const bucket = state.timelineBuckets[targetMin] || [];
        let needsStandingsRefresh = false;

        for (let i = 0; i < bucket.length; i++) {
            const entry = bucket[i];
            if (entry.idx <= state.lastEventIdx) continue;
            state.lastEventIdx = entry.idx;
            processLiveEvent(entry.ev, false);
            if (entry.ev.es_gol) needsStandingsRefresh = true;
        }

        const maxMin = Number((state.data && state.data.max_minuto) || 90);
        if (targetMin === 45 && !state.halftimeAnnounced) {
            state.halftimeAnnounced = true;
            if (!state.isMuted) {
                playAudioWithFallback('descanso', function () {
                    playWhistleSound('halftime');
                }, { duckForVoice: true });
            }
            if (state.isVoiceActive && !state.isMuted) {
                const tidHt = setTimeout(function () {
                    speakCarruselCommentary(
                        'Tiempo de descanso en la jornada. Pitido arbitral y rumbo a vestuarios.',
                        false,
                        { rate: 1.03, pitch: 1.01 }
                    );
                }, 480);
                state.activeTimers.push(tidHt);
            }
        }
        if (targetMin === 45 || targetMin === maxMin || needsStandingsRefresh) {
            updateStadiumStatusesOnly(targetMin);
            renderTablaVirtual(targetMin);
            renderCrucesCopa(targetMin);
        }

        updateLiveKPIs(targetMin);
        applyStadiumCardFilters();

        if (state.activeStatsMatchId) {
            renderMatchStatsModalContent(state.activeStatsMatchId);
        }

        if (targetMin >= maxMin) {
            onCarruselTerminado();
        }
    }

    function actualizarAExactoMinuto(targetMin, isSilent) {
        const d = state.data;
        if (!d) return;
        const maxMin = Number(d.max_minuto) || 90;
        const clampedMin = Math.max(0, Math.min(maxMin, Math.round(targetMin)));

        const prevMin = state.currentMinute;
        state.currentMinute = clampedMin;
        if (clampedMin < maxMin) state.hasFinishedBroadcast = false;

        // Ocultar alerta de impacto obsoleta cuando se retrocede en el tiempo
        if (clampedMin < prevMin && dom.standingImpactAlert) {
            dom.standingImpactAlert.hidden = true;
        }

        resetLiveMatchState();
        resetTickerFeedPlaceholder();
        state.lastEventIdx = -1;

        const timeline = d.master_timeline || [];
        for (let i = 0; i < timeline.length; i++) {
            const ev = timeline[i];
            if (Number(ev.minuto) > clampedMin) break;
            state.lastEventIdx = i;
            processLiveEvent(ev, true);
        }

        syncAllStadiumCardsFromState(clampedMin);
        updateHudMinuteUI(clampedMin);
        updateLiveKPIs(clampedMin);
        renderTablaVirtual(clampedMin);
        renderCrucesCopa(clampedMin);
        applyStadiumCardFilters();

        if (state.activeStatsMatchId) {
            renderMatchStatsModalContent(state.activeStatsMatchId);
        }

        if (!isSilent && clampedMin >= maxMin) {
            onCarruselTerminado();
        }
    }

    function onCarruselTerminado() {
        state.isPlaying = false;
        if (state.rafId) {
            cancelAnimationFrame(state.rafId);
            state.rafId = null;
        }
        updatePlayPauseButton();

        if (state.hasFinishedBroadcast) return;
        state.hasFinishedBroadcast = true;

        if (!state.isMuted) {
            playAudioWithFallback('final', function () {
                playWhistleSound('fulltime');
            }, { duckForVoice: true, volume: 0.80 });
        }

        if (state.isVoiceActive && !state.isMuted && state.data) {
            speakCarruselCommentary(
                '¡Pitido final en los estadios! Termina la jornada en ' + (state.data.comp_nombre || 'la competición') + ' con todos los marcadores definitivos.',
                true,
                { rate: 1.04, pitch: 1.01 }
            );
        }
    }

    function updateHudMinuteUI(min) {
        const maxMin = Number((state.data && state.data.max_minuto) || 90);
        if (dom.minuteDisplay) dom.minuteDisplay.textContent = min + '\'';

        const pct = maxMin > 0 ? Math.min(100, Math.max(0, (min / maxMin) * 100)) : 0;
        if (dom.timelineFill) dom.timelineFill.style.width = pct.toFixed(2) + '%';

        if (dom.periodBadge) {
            dom.periodBadge.className = 'period-badge';
            if (min >= maxMin) {
                dom.periodBadge.textContent = 'FINAL';
                dom.periodBadge.classList.add('period-ft');
            } else if (min === 45) {
                dom.periodBadge.textContent = 'DESCANSO';
                dom.periodBadge.classList.add('period-ht');
            } else if (min > 45) {
                dom.periodBadge.textContent = '2.ª PARTE';
                dom.periodBadge.classList.add('period-2h');
            } else {
                dom.periodBadge.textContent = '1.ª PARTE';
                dom.periodBadge.classList.add('period-1h');
            }
        }
    }

    /* ======================================================================
       PROCESAMIENTO DE EVENTOS, MARCADORES Y TELETIPO
       ====================================================================== */

    function processLiveEvent(ev, isSilent) {
        const pid = ev.partido_id;
        const ms = state.liveMatchState[pid];
        if (!ms) return;

        if (ev.es_gol) {
            ms.gl = Number(ev.gl_tras_evento) || 0;
            ms.gv = Number(ev.gv_tras_evento) || 0;
            const iconCls = ev.tipo === 'autogol' ? 'fa-arrows-rotate' : 'fa-futbol';
            ms.tags.push({
                kind: 'goal',
                html: '<span class="goal-event-tag"><i class="fa-solid ' + iconCls + '" aria-hidden="true"></i> ' +
                    escapeHtml(ev.minuto + '\' ' + (ev.jugador || ev.equipo_nombre)) + '</span>'
            });
        } else if (ev.es_roja) {
            ms.tags.push({
                kind: 'red',
                html: '<span class="red-card-tag"><i class="fa-solid fa-square" aria-hidden="true"></i> ' +
                    escapeHtml(ev.minuto + '\' ' + (ev.jugador || ev.equipo_nombre)) + '</span>'
            });
        }

        appendTickerItem(ev, isSilent);

        if (!isSilent) {
            syncSingleStadiumCard(pid);

            if (ev.es_gol) {
                flashStadiumGoal(pid);
                showGoalToast(ev);
                if (!state.isMuted) {
                    playAudioWithFallback('gol', playGoalSynth, { duckForVoice: true, volume: 0.85 });
                }
                announceEventVoice(ev);
                if (shouldTriggerCinema(ev)) {
                    showCinemaOverlay(ev);
                }
            } else if (ev.es_roja) {
                showGoalToast(ev);
                if (!state.isMuted) {
                    playAudioWithFallback('roja', playRedCardSynth, { duckForVoice: true, volume: 0.82 });
                }
                announceEventVoice(ev);
                if (shouldTriggerCinema(ev)) {
                    showCinemaOverlay(ev);
                }
            } else if (ev.es_lesion && shouldTriggerCinema(ev)) {
                if (!state.isMuted) {
                    playAudioWithFallback('lesion', function () { playWhistleSound('short'); }, { duckForVoice: true, volume: 0.65 });
                }
                showCinemaOverlay(ev);
            } else if (ev.tipo === 'penalti' && shouldTriggerCinema(ev)) {
                if (!state.isMuted) {
                    playAudioWithFallback('penalti', function () { playWhistleSound('short'); }, { duckForVoice: true, volume: 0.80 });
                }
                showCinemaOverlay(ev);
                announceEventVoice(ev);
            }
        }
    }

    function syncSingleStadiumCard(pid) {
        const ms = state.liveMatchState[pid];
        if (!ms) return;

        const scoreEl = $('score-' + pid);
        const newScoreStr = ms.gl + ' - ' + ms.gv;
        if (scoreEl) {
            if (state.previousScores[pid] !== newScoreStr) {
                scoreEl.classList.remove('score-changed');
                void scoreEl.offsetWidth;
                scoreEl.classList.add('score-changed');
            }
            scoreEl.textContent = newScoreStr;
        }
        state.previousScores[pid] = newScoreStr;

        const eventsEl = $('events-' + pid);
        if (eventsEl) {
            if (!ms.tags.length) {
                eventsEl.innerHTML = '<span class="stadium-events-muted">Sin incidencias</span>';
            } else {
                eventsEl.innerHTML = ms.tags.map(function (t) { return t.html; }).join('');
            }
        }
    }

    function updateStadiumStatusesOnly(min) {
        const maxMin = Number((state.data && state.data.max_minuto) || 90);
        const partidos = (state.data && state.data.partidos) || [];
        const label = min >= maxMin ? 'FINAL' : (min === 45 ? 'DESCANSO' : 'EN JUEGO');

        for (let i = 0; i < partidos.length; i++) {
            const stEl = $('status-' + partidos[i].id);
            if (stEl) stEl.textContent = label;
        }
    }

    function syncAllStadiumCardsFromState(min) {
        const partidos = (state.data && state.data.partidos) || [];
        for (let i = 0; i < partidos.length; i++) {
            syncSingleStadiumCard(partidos[i].id);
        }
        updateStadiumStatusesOnly(min);
    }

    function flashStadiumGoal(pid) {
        if (!dom.stadiumsGrid) return;
        const card = dom.stadiumsGrid.querySelector('.stadium-card[data-partido-id="' + pid + '"]');
        if (!card) return;
        card.classList.remove('is-goal-flash');
        void card.offsetWidth;
        card.classList.add('is-goal-flash');
        setTimeout(function () { card.classList.remove('is-goal-flash'); }, 1900);
    }

    function resetTickerFeedPlaceholder() {
        state.feedCount = 0;
        if (!dom.tickerFeedBox) return;
        dom.tickerFeedBox.innerHTML =
            '<div class="ticker-placeholder">' +
                '<i class="fa-solid fa-satellite-dish" aria-hidden="true"></i>' +
                '<p>Esperando el pitido inicial de la jornada...</p>' +
            '</div>';
    }

    function getFeedIconHtml(ev) {
        if (ev.es_gol) return '<i class="fa-solid fa-futbol feed-ic-goal" aria-hidden="true"></i>';
        if (ev.es_roja) return '<i class="fa-solid fa-square feed-ic-red" aria-hidden="true"></i>';
        if (ev.es_amarilla) return '<i class="fa-solid fa-square feed-ic-yellow" aria-hidden="true"></i>';
        if (ev.es_lesion) return '<i class="fa-solid fa-briefcase-medical feed-ic-med" aria-hidden="true"></i>';
        if (ev.tipo === 'penalti') return '<i class="fa-solid fa-crosshairs feed-ic-goal" aria-hidden="true"></i>';
        if (ev.tipo === 'descanso') return '<i class="fa-solid fa-clock feed-ic-muted" aria-hidden="true"></i>';
        return '<i class="fa-solid fa-comment-dots feed-ic-muted" aria-hidden="true"></i>';
    }

    function appendTickerItem(ev, isSilent) {
        if (!dom.tickerFeedBox) return;

        // Aplicar filtro activo en el teletipo
        if (state.feedFilter === 'GOALS' && !ev.es_gol && !ev.es_roja) return;
        if (state.feedFilter === 'MY_CLUB') {
            if (!state.myClubId || (ev.partido_local_id !== state.myClubId && ev.partido_visitante_id !== state.myClubId)) {
                return;
            }
        }

        if (state.feedCount === 0) {
            dom.tickerFeedBox.innerHTML = '';
        }
        state.feedCount++;

        const item = document.createElement('div');
        item.className = 'feed-item' + (ev.es_gol ? ' feed-goal' : (ev.es_roja ? ' feed-red' : ''));

        const cleanHeadline = stripLeadingEmoji(ev.alerta_texto || ev.descripcion || '');
        const matchLabel = (ev.partido_local_nombre || '') + ' vs ' + (ev.partido_visitante_nombre || '') + ' (' + (ev.score_str || '0 - 0') + ')';
        const minLabel = ev.anadido ? (ev.minuto + '+' + ev.anadido + '\'') : (ev.minuto + '\'');

        item.innerHTML =
            '<div class="feed-minute">' + escapeHtml(minLabel) + '</div>' +
            '<div class="feed-body">' +
                '<div class="feed-headline">' + getFeedIconHtml(ev) + '<span>' + escapeHtml(cleanHeadline) + '</span></div>' +
                '<div class="feed-sub">' + escapeHtml(matchLabel) + '</div>' +
            '</div>';

        dom.tickerFeedBox.insertBefore(item, dom.tickerFeedBox.firstChild);

        if (!isSilent && dom.tickerFeedBox.children.length > 140) {
            dom.tickerFeedBox.removeChild(dom.tickerFeedBox.lastChild);
        }
    }

    function setFeedFilter(filterVal) {
        state.feedFilter = filterVal || 'ALL';
        applyAllFilterChipsUI();
        // Reconstruir el teletipo hasta el minuto actual sin re-disparar sonidos
        resetTickerFeedPlaceholder();
        const timeline = (state.data && state.data.master_timeline) || [];
        for (let i = 0; i < timeline.length; i++) {
            const ev = timeline[i];
            if (Number(ev.minuto) > state.currentMinute) break;
            appendTickerItem(ev, true);
        }
    }

    function showGoalToast(ev) {
        if (!dom.goalToast) return;
        if (state.goalToastTimer) clearTimeout(state.goalToastTimer);

        const titleEl = dom.goalToast.querySelector('.toast-headline');
        const detailEl = dom.goalToast.querySelector('.toast-detail');

        if (titleEl) {
            titleEl.textContent = ev.es_gol
                ? ('GOL — ' + (ev.equipo_nombre || '') + ' (' + ev.minuto + '\')')
                : ('EXPULSIÓN — ' + (ev.equipo_nombre || '') + ' (' + ev.minuto + '\')');
        }
        if (detailEl) {
            detailEl.textContent = stripLeadingEmoji(ev.alerta_texto || ev.descripcion || '');
        }

        dom.goalToast.hidden = false;
        dom.goalToastTimer = setTimeout(function () {
            if (dom.goalToast) dom.goalToast.hidden = true;
        }, 4200);
    }

    /* ======================================================================
       MODO CINE TV DE REPLAY (SIN HANDLERS INLINE EN VIDEO)
       ====================================================================== */

    function shouldTriggerCinema(ev) {
        if (!ev) return false;
        const isHigh = ev.es_gol || ev.es_roja || ev.es_lesion || ev.tipo === 'penalti';
        if (!isHigh) return false;
        if (state.speedMultiplier >= 5) return false;
        // Si hay Mi Club seleccionado, priorizar Modo Cine en sus goles/rojas/lesiones o en cualquier gol
        if (state.myClubId) {
            return (ev.partido_local_id === state.myClubId || ev.partido_visitante_id === state.myClubId) || ev.es_gol;
        }
        return ev.es_gol || ev.es_roja;
    }

    function getCinemaTheme(ev) {
        if (ev.es_roja) {
            return {
                cardClass: 'theme-roja',
                badgeClass: 'is-roja',
                label: 'EXPULSIÓN DIRECTA',
                iconHtml: '<i class="fa-solid fa-square cinema-svg-card" aria-hidden="true"></i>',
                clip: 'roja'
            };
        }
        if (ev.es_lesion) {
            return {
                cardClass: 'theme-lesion',
                badgeClass: 'is-lesion',
                label: 'PARTE MÉDICO',
                iconHtml: '<i class="fa-solid fa-kit-medical cinema-svg-med" aria-hidden="true"></i>',
                clip: 'lesion'
            };
        }
        if (ev.tipo === 'penalti') {
            return {
                cardClass: 'theme-penalti',
                badgeClass: 'is-penalti',
                label: 'PENALTI SEÑALADO',
                iconHtml: '<i class="fa-solid fa-crosshairs cinema-svg-pen" aria-hidden="true"></i>',
                clip: 'penalti'
            };
        }
        return {
            cardClass: 'theme-gol',
            badgeClass: 'is-gol',
            label: ev.tipo === 'autogol' ? 'AUTOGOL EN PROPIA META' : 'GOOOOOL EN DIRECTO',
            iconHtml: '<i class="fa-solid fa-futbol cinema-svg-ball" aria-hidden="true"></i>',
            clip: 'gol'
        };
    }

    function showCinemaOverlay(ev) {
        if (!dom.cinemaOverlay || !dom.cinemaCardContainer) return;
        if (state.cinemaTimer) clearTimeout(state.cinemaTimer);

        const theme = getCinemaTheme(ev);
        dom.cinemaCardContainer.className = 'cinema-card-container ' + theme.cardClass;

        if (dom.cinemaTvTitle) dom.cinemaTvTitle.textContent = (state.data && state.data.comp_nombre) || 'SEÑAL EN DIRECTO';
        if (dom.cinemaMinuteTag) dom.cinemaMinuteTag.textContent = 'MIN ' + ev.minuto + '\'';
        if (dom.cinemaIconStage) dom.cinemaIconStage.innerHTML = theme.iconHtml;

        if (dom.cinemaEventBadge) {
            dom.cinemaEventBadge.className = 'cinema-event-badge-label ' + theme.badgeClass;
            dom.cinemaEventBadge.textContent = theme.label;
        }
        if (dom.cinemaEventMainTitle) {
            dom.cinemaEventMainTitle.className = 'cinema-event-main-title ' + theme.badgeClass;
            dom.cinemaEventMainTitle.textContent = ev.jugador || ev.equipo_nombre || 'ACCIÓN DECISIVA';
        }
        if (dom.cinemaEventSubtitle) {
            dom.cinemaEventSubtitle.textContent = stripLeadingEmoji(ev.alerta_texto || ev.descripcion || '');
        }
        if (dom.cinemaActorsRow) {
            const crestPath = ev.equipo_id ? ('/static/escudos/' + encodeURIComponent(ev.equipo_id) + '.png') : DEFAULT_CREST_SVG;
            dom.cinemaActorsRow.innerHTML =
                renderCrestImg(crestPath, ev.equipo_nombre || '', 'cinema-actor-crest') +
                '<div class="cinema-actor-info">' +
                    '<div class="cinema-actor-name">' + escapeHtml((ev.partido_local_nombre || '') + ' vs ' + (ev.partido_visitante_nombre || '')) + '</div>' +
                    '<div class="cinema-actor-club">' + escapeHtml(ev.equipo_nombre || '') + '</div>' +
                '</div>' +
                '<div class="cinema-score-chip">' + escapeHtml(ev.score_str || '0 - 0') + '</div>';
        }

        // Video opcional sin atributos inline
        if (dom.cinemaVideoPlayer) {
            dom.cinemaVideoPlayer.hidden = true;
            dom.cinemaVideoPlayer.src = '/static/videos/events/' + encodeURIComponent(theme.clip) + '.mp4';
            try { dom.cinemaVideoPlayer.load(); } catch (e) {}
        }

        if (dom.cinemaTimerFill) {
            dom.cinemaTimerFill.style.transition = 'none';
            dom.cinemaTimerFill.style.width = '100%';
            void dom.cinemaTimerFill.offsetWidth;
            dom.cinemaTimerFill.style.transition = 'width ' + CINEMA_DURATION_MS + 'ms linear';
            dom.cinemaTimerFill.style.width = '0%';
        }

        dom.cinemaOverlay.hidden = false;
        dom.cinemaOverlay.classList.add('active');
        state.cinemaTimer = setTimeout(closeCinemaOverlay, CINEMA_DURATION_MS);
    }

    function closeCinemaOverlay() {
        if (state.cinemaTimer) {
            clearTimeout(state.cinemaTimer);
            state.cinemaTimer = null;
        }
        if (dom.cinemaVideoPlayer) {
            try {
                dom.cinemaVideoPlayer.pause();
                dom.cinemaVideoPlayer.removeAttribute('src');
            } catch (e) {}
            dom.cinemaVideoPlayer.hidden = true;
        }
        if (dom.cinemaOverlay) {
            dom.cinemaOverlay.classList.remove('active');
            dom.cinemaOverlay.hidden = true;
        }
    }

    /* ======================================================================
       FILTROS DE ESTADIOS, CLASIFICACIÓN VIRTUAL Y CUADRO DE COPAS
       ====================================================================== */

    function setStadiumFilter(filterVal) {
        state.stadiumFilter = filterVal || 'ALL';
        applyAllFilterChipsUI();
        applyStadiumCardFilters();
    }

    function applyStadiumCardFilters() {
        if (!dom.stadiumsGrid) return;
        const cards = dom.stadiumsGrid.querySelectorAll('.stadium-card');
        let visibleCount = 0;

        for (let i = 0; i < cards.length; i++) {
            const card = cards[i];
            const pid = card.getAttribute('data-partido-id');
            const lid = card.getAttribute('data-local-id');
            const vid = card.getAttribute('data-visitante-id');
            const ms = state.liveMatchState[pid] || { gl: 0, gv: 0 };
            const isMyClub = !!(state.myClubId && (lid === state.myClubId || vid === state.myClubId));
            card.classList.toggle('is-my-club', isMyClub);

            let show = true;
            if (state.stadiumFilter === 'GOALS') {
                show = (ms.gl + ms.gv) > 0;
            } else if (state.stadiumFilter === 'DRAWS') {
                show = ms.gl === ms.gv;
            } else if (state.stadiumFilter === 'MY_CLUB') {
                show = isMyClub;
            }

            card.hidden = !show;
            if (show) visibleCount++;
        }

        if (dom.stadiumsFilterEmpty) {
            dom.stadiumsFilterEmpty.hidden = !(cards.length > 0 && visibleCount === 0);
        }
    }

    function setVirtualFilter(filterVal) {
        state.virtualFilter = filterVal || 'ALL';
        applyAllFilterChipsUI();
        renderTablaVirtual(state.currentMinute);
    }

    function applyAllFilterChipsUI() {
        const sChips = document.querySelectorAll('[data-stadium-filter]');
        for (let i = 0; i < sChips.length; i++) {
            const chip = sChips[i];
            const val = chip.getAttribute('data-stadium-filter');
            chip.classList.toggle('active', val === state.stadiumFilter);
        }

        const fChips = document.querySelectorAll('[data-feed-filter]');
        for (let i = 0; i < fChips.length; i++) {
            const chip = fChips[i];
            const val = chip.getAttribute('data-feed-filter');
            chip.classList.toggle('active', val === state.feedFilter);
        }

        const vChips = document.querySelectorAll('[data-virtual-filter]');
        for (let i = 0; i < vChips.length; i++) {
            const chip = vChips[i];
            const val = chip.getAttribute('data-virtual-filter');
            chip.classList.toggle('active', val === state.virtualFilter);
        }
    }

    function seleccionarMiClub(clubId) {
        state.myClubId = clubId || '';
        if (!state.myClubId) {
            if (state.virtualFilter === 'CLUB') state.virtualFilter = 'ALL';
            if (state.stadiumFilter === 'MY_CLUB') state.stadiumFilter = 'ALL';
            if (state.feedFilter === 'MY_CLUB') state.feedFilter = 'ALL';
            if (dom.standingImpactAlert) dom.standingImpactAlert.hidden = true;
        }
        applyAllFilterChipsUI();
        applyStadiumCardFilters();
        setFeedFilter(state.feedFilter);
        renderTablaVirtual(state.currentMinute);
    }

    function renderStandingsSectionVisibility() {
        if (!state.data) return;
        const esLiga = !!state.data.es_liga;

        if (dom.standingsPanelTitle) {
            dom.standingsPanelTitle.innerHTML = esLiga
                ? '<i class="fa-solid fa-trophy ic-standings" aria-hidden="true"></i> Clasificación en Vivo'
                : '<i class="fa-solid fa-sitemap ic-standings" aria-hidden="true"></i> Cuadro de Eliminatoria';
        }
        if (dom.compRoundBadge) {
            dom.compRoundBadge.textContent = (state.data.comp_nombre || '') + ' · ' + (state.data.ronda_nombre || '');
        }
        if (dom.virtualStandingsSection) dom.virtualStandingsSection.hidden = !esLiga;
        if (dom.cupTiesSection) dom.cupTiesSection.hidden = esLiga;
    }

    function getZoneRowClass(rank, totalRows, compKey) {
        if (compKey === 'primera') {
            if (rank <= 4) return 'zone-ucl';
            if (rank <= 6) return 'zone-uel';
            if (rank === 7) return 'zone-uecl';
            if (rank > totalRows - 3) return 'zone-rel';
        } else if (compKey === 'segunda') {
            if (rank <= 2) return 'zone-ucl';
            if (rank <= 6) return 'zone-uel';
            if (rank > totalRows - 4) return 'zone-rel';
        } else if (compKey === 'federacion') {
            if (rank <= 2) return 'zone-ucl';
            if (rank <= 5) return 'zone-uel';
            if (rank > totalRows - 4) return 'zone-rel';
        }
        return '';
    }

    function renderTablaVirtual(min) {
        if (!dom.virtualStandingsBody || !state.data || !state.data.es_liga) return;
        const baseTabla = state.data.tabla_previa || [];
        if (!baseTabla.length) {
            dom.virtualStandingsBody.innerHTML = '<tr><td colspan="7" class="stadium-events-muted">Sin clasificación previa disponible.</td></tr>';
            return;
        }

        // Clonar y sumar resultados vivos de la jornada actual
        const rows = [];
        for (let i = 0; i < baseTabla.length; i++) {
            const orig = baseTabla[i];
            const item = {
                id: orig.id,
                nombre: orig.nombre,
                escudo: orig.escudo,
                puesto_inicial: orig.puesto_inicial,
                pj: Number(orig.pj) || 0,
                pg: Number(orig.pg) || 0,
                pe: Number(orig.pe) || 0,
                pp: Number(orig.pp) || 0,
                gf: Number(orig.gf) || 0,
                gc: Number(orig.gc) || 0,
                dif: Number(orig.dif) || 0,
                pts: Number(orig.pts) || 0,
                juega: !!orig.juega_en_carrusel,
                partido_id: orig.partido_id,
                es_local: !!orig.es_local,
                liveTagClass: 'is-rest',
                liveTagText: 'DESC.'
            };

            if (item.juega && item.partido_id && state.liveMatchState[item.partido_id]) {
                const ms = state.liveMatchState[item.partido_id];
                const gFavor = item.es_local ? ms.gl : ms.gv;
                const gContra = item.es_local ? ms.gv : ms.gl;

                item.pj += 1;
                item.gf += gFavor;
                item.gc += gContra;
                item.dif = item.gf - item.gc;

                if (gFavor > gContra) {
                    item.pts += 3;
                    item.pg += 1;
                    item.liveTagClass = 'is-win';
                    item.liveTagText = gFavor + '-' + gContra;
                } else if (gFavor === gContra) {
                    item.pts += 1;
                    item.pe += 1;
                    item.liveTagClass = 'is-draw';
                    item.liveTagText = gFavor + '-' + gContra;
                } else {
                    item.pp += 1;
                    item.liveTagClass = 'is-loss';
                    item.liveTagText = gFavor + '-' + gContra;
                }

                if (min === 0 && !state.isPlaying) {
                    item.liveTagClass = 'is-idle';
                }
            }
            rows.push(item);
        }

        // Ordenar por Pts desc, Dif desc, GF desc, Nombre asc
        rows.sort(function (a, b) {
            if (b.pts !== a.pts) return b.pts - a.pts;
            if (b.dif !== a.dif) return b.dif - a.dif;
            if (b.gf !== a.gf) return b.gf - a.gf;
            return a.nombre.localeCompare(b.nombre);
        });

        const totalRows = rows.length;
        const compKey = state.data.comp_key || 'primera';
        const nextRanks = {};
        let html = '';

        for (let i = 0; i < totalRows; i++) {
            const r = rows[i];
            const rank = i + 1;
            nextRanks[r.id] = rank;

            const deltaPrev = Number(r.puesto_inicial) - rank;
            const prevFrameRank = state.previousRanks[r.id];
            const animClimb = prevFrameRank && rank < prevFrameRank;
            const animDrop = prevFrameRank && rank > prevFrameRank;

            // Filtro de vista rápida
            if (state.virtualFilter === 'TOP' && rank > 8) continue;
            if (state.virtualFilter === 'REL' && rank <= totalRows - 6) continue;
            if (state.virtualFilter === 'CLUB' && state.myClubId && r.id !== state.myClubId) continue;

            const zoneCls = getZoneRowClass(rank, totalRows, compKey);
            const isMyRow = state.myClubId && r.id === state.myClubId;

            if (isMyRow && dom.standingImpactAlert && min > 0) {
                if (deltaPrev > 0) {
                    dom.standingImpactAlert.hidden = false;
                    dom.standingImpactAlert.className = 'standing-impact-banner is-climb';
                    dom.standingImpactAlert.innerHTML =
                        '<i class="fa-solid fa-arrow-trend-up" aria-hidden="true"></i> ' +
                        '<span><strong>' + escapeHtml(r.nombre) + '</strong> sube virtualmente al puesto <strong>#' + rank + '</strong> (+' + deltaPrev + ') con ' + r.pts + ' pts.</span>';
                } else if (deltaPrev < 0) {
                    dom.standingImpactAlert.hidden = false;
                    dom.standingImpactAlert.className = 'standing-impact-banner is-drop';
                    dom.standingImpactAlert.innerHTML =
                        '<i class="fa-solid fa-arrow-trend-down" aria-hidden="true"></i> ' +
                        '<span><strong>' + escapeHtml(r.nombre) + '</strong> cae virtualmente al puesto <strong>#' + rank + '</strong> (' + deltaPrev + ') con ' + r.pts + ' pts.</span>';
                } else {
                    dom.standingImpactAlert.hidden = true;
                }
            }

            let deltaHtml = '<span class="delta-arrow delta-same">·</span>';
            if (deltaPrev > 0) {
                deltaHtml = '<span class="delta-arrow delta-up"><i class="fa-solid fa-caret-up" aria-hidden="true"></i>' + deltaPrev + '</span>';
            } else if (deltaPrev < 0) {
                deltaHtml = '<span class="delta-arrow delta-down"><i class="fa-solid fa-caret-down" aria-hidden="true"></i>' + Math.abs(deltaPrev) + '</span>';
            }

            const trClasses = [
                zoneCls,
                isMyRow ? 'is-my-row' : '',
                animClimb ? 'row-climbed' : '',
                animDrop ? 'row-dropped' : ''
            ].filter(Boolean).join(' ');

            html +=
                '<tr class="' + escapeHtml(trClasses) + '">' +
                    '<td class="rank-cell">' + rank + deltaHtml + '</td>' +
                    '<td class="col-club"><div class="team-cell-v">' + renderCrestImg(r.escudo, r.nombre, 'team-crest-sm') + '<span class="team-cell-v-name">' + escapeHtml(r.nombre) + '</span></div></td>' +
                    '<td class="val-win">' + r.pg + '</td>' +
                    '<td class="val-draw">' + r.pe + '</td>' +
                    '<td class="val-loss">' + r.pp + '</td>' +
                    '<td class="pts-virtual">' + r.pts + '</td>' +
                    '<td><span class="live-tag-pill ' + escapeHtml(r.liveTagClass) + '">' + escapeHtml(r.liveTagText) + '</span></td>' +
                '</tr>';
        }

        state.previousRanks = nextRanks;
        dom.virtualStandingsBody.innerHTML = html || '<tr><td colspan="7" class="stadium-events-muted">Sin equipos que cumplan el filtro.</td></tr>';
    }

    function renderCrucesCopa(min) {
        if (!dom.cupTiesContainer || !state.data || state.data.es_liga) return;
        const partidos = state.data.partidos || [];
        const maxMin = Number(state.data.max_minuto) || 90;
        const statusText = min >= maxMin ? 'FINAL' : (min === 45 ? 'DESCANSO' : 'EN DIRECTO');

        let html = '';
        for (let i = 0; i < partidos.length; i++) {
            const p = partidos[i];
            const ms = state.liveMatchState[p.id] || { gl: 0, gv: 0 };
            html +=
                '<div class="cup-tie-card">' +
                    '<div class="cup-tie-teams">' +
                        '<div class="cup-tie-side">' + renderCrestImg(p.local_escudo, p.local_nombre, 'team-crest-sm') + '<span>' + escapeHtml(p.local_nombre) + '</span></div>' +
                        '<div class="cup-tie-score">' + ms.gl + ' - ' + ms.gv + '</div>' +
                        '<div class="cup-tie-side">' + renderCrestImg(p.visitante_escudo, p.visitante_nombre, 'team-crest-sm') + '<span>' + escapeHtml(p.visitante_nombre) + '</span></div>' +
                    '</div>' +
                    '<div class="stadium-header-row">' +
                        '<span class="stadium-status">' + escapeHtml(statusText) + '</span>' +
                        '<button type="button" class="stadium-footer-btn" data-action="open-stats" data-partido-id="' + escapeHtml(p.id) + '">Estadísticas</button>' +
                    '</div>' +
                '</div>';
        }
        dom.cupTiesContainer.innerHTML = html || '<div class="stadium-events-muted">Sin eliminatorias registradas.</div>';
    }

    /* ======================================================================
       MODALES NATIVOS ACCESIBLES (ESTADÍSTICAS SIN SPOILER + ATAJOS)
       ====================================================================== */

    function renderStatCompareRow(label, vLoc, vVis, suffix) {
        const lNum = Number(vLoc) || 0;
        const vNum = Number(vVis) || 0;
        const total = lNum + vNum;
        const pctL = total > 0 ? Math.round((lNum / total) * 100) : 50;
        const pctV = 100 - pctL;
        const unit = suffix || '';

        return (
            '<div class="stat-compare-row">' +
                '<div class="stat-compare-labels">' +
                    '<strong>' + lNum + unit + '</strong>' +
                    '<span>' + escapeHtml(label) + '</span>' +
                    '<strong>' + vNum + unit + '</strong>' +
                '</div>' +
                '<div class="stat-compare-bar">' +
                    '<div class="bar-loc" style="width:' + pctL + '%"></div>' +
                    '<div class="bar-vis" style="width:' + pctV + '%"></div>' +
                '</div>' +
            '</div>'
        );
    }

    function openMatchStatsModal(partidoId) {
        if (!dom.modalMatchStats || !state.data) return;
        const partidos = state.data.partidos || [];
        let p = null;
        for (let i = 0; i < partidos.length; i++) {
            if (partidos[i].id === partidoId) {
                p = partidos[i];
                break;
            }
        }
        if (!p) return;

        state.lastFocusedElement = document.activeElement;
        state.activeStatsMatchId = partidoId;
        state.revealSpoilerStats = false;

        renderMatchStatsModalContent(partidoId, p);
        dom.modalMatchStats.hidden = false;
        const closeBtn = dom.modalMatchStats.querySelector('.carrusel-modal-close');
        if (closeBtn) closeBtn.focus();
    }

    function renderMatchStatsModalContent(partidoId, partidoObj) {
        if (!dom.modalMatchStatsBody || !state.data) return;
        let p = partidoObj;
        if (!p) {
            const list = state.data.partidos || [];
            for (let i = 0; i < list.length; i++) {
                if (list[i].id === partidoId) { p = list[i]; break; }
            }
        }
        if (!p) return;

        const maxMin = Number(state.data.max_minuto) || 90;
        const isFinal = state.currentMinute >= maxMin;
        const ms = state.liveMatchState[p.id] || { gl: 0, gv: 0 };

        if (dom.modalMatchTitle) {
            dom.modalMatchTitle.textContent = (p.local_nombre || '') + ' vs ' + (p.visitante_nombre || '');
        }
        if (dom.modalMatchScore) {
            dom.modalMatchScore.textContent = ms.gl + ' - ' + ms.gv;
        }
        if (dom.modalFullReportLink) {
            dom.modalFullReportLink.href = p.url_reporte || '#';
        }

        const showFullActa = isFinal || state.revealSpoilerStats;
        const stats = p.stats || {};
        let html = '';

        html +=
            '<div class="modal-status-strip">' +
                '<span class="modal-phase-pill">' +
                    '<i class="fa-solid fa-stopwatch" aria-hidden="true"></i> ' +
                    (isFinal ? 'MARCADOR FINAL OFICIAL' : ('MINUTO ' + state.currentMinute + '\' EN DIRECTO')) +
                '</span>' +
                (!isFinal && !state.revealSpoilerStats
                    ? '<button type="button" class="btn-modal-secondary" data-action="reveal-full-stats">Mostrar estadísticas finales</button>'
                    : '') +
            '</div>';

        if (!showFullActa) {
            // Modo anti-spoiler: eventos cronológicos ocurridos hasta el minuto actual
            const liveEvents = (p.eventos || []).filter(function (ev) {
                return Number(ev.minuto) <= state.currentMinute && (ev.es_gol || ev.es_roja || ev.es_amarilla || ev.es_lesion || ev.tipo === 'penalti');
            });

            if (liveEvents.length) {
                html += '<div class="modal-scorers-grid">';
                const locEvs = [];
                const visEvs = [];
                for (let i = 0; i < liveEvents.length; i++) {
                    const ev = liveEvents[i];
                    const lbl = ev.minuto + '\' ' + (ev.jugador || ev.descripcion || ev.tipo);
                    if (ev.lado === 'local') locEvs.push(lbl);
                    else visEvs.push(lbl);
                }
                html += '<div><div class="modal-scorers-lbl">' + escapeHtml(p.local_nombre) + '</div><div>' + (locEvs.length ? locEvs.map(escapeHtml).join('<br>') : 'Sin eventos aún') + '</div></div>';
                html += '<div><div class="modal-scorers-lbl">' + escapeHtml(p.visitante_nombre) + '</div><div>' + (visEvs.length ? visEvs.map(escapeHtml).join('<br>') : 'Sin eventos aún') + '</div></div>';
                html += '</div>';
            } else {
                html += '<p class="stadium-events-muted">Sin incidencias clave hasta el minuto ' + state.currentMinute + '\'. Las estadísticas completas se desbloquearán automáticamente al pitido final.</p>';
            }
        } else {
            if (stats.indebida) {
                html += '<div class="modal-indebida-alert"><i class="fa-solid fa-gavel" aria-hidden="true"></i> <span>' + escapeHtml(stats.indebida) + '</span></div>';
            }
            html += renderStatCompareRow('Posesión', stats.posesion_l || 50, stats.posesion_v || 50, '%');
            html += renderStatCompareRow('Tiros Totales', stats.tiros_l || 0, stats.tiros_v || 0, '');
            html += renderStatCompareRow('Tiros a Puerta', stats.puerta_l || 0, stats.puerta_v || 0, '');
            html += renderStatCompareRow('Saques de Esquina', stats.corners_l || 0, stats.corners_v || 0, '');
            html += renderStatCompareRow('Faltas Cometidas', stats.faltas_l || 0, stats.faltas_v || 0, '');
            html += renderStatCompareRow('Tarjetas Amarillas', stats.amarillas_l || 0, stats.amarillas_v || 0, '');
            html += renderStatCompareRow('Tarjetas Rojas', stats.rojas_l || 0, stats.rojas_v || 0, '');

            const golL = (stats.goleadores_l && stats.goleadores_l.length) ? stats.goleadores_l.map(escapeHtml).join('<br>') : '—';
            const golV = (stats.goleadores_v && stats.goleadores_v.length) ? stats.goleadores_v.map(escapeHtml).join('<br>') : '—';

            html +=
                '<div class="modal-scorers-grid">' +
                    '<div><div class="modal-scorers-lbl">Goleadores ' + escapeHtml(p.local_nombre) + '</div><div>' + golL + '</div></div>' +
                    '<div><div class="modal-scorers-lbl">Goleadores ' + escapeHtml(p.visitante_nombre) + '</div><div>' + golV + '</div></div>' +
                '</div>';

            if (stats.mvp) {
                html +=
                    '<div class="modal-mvp-banner">' +
                        '<i class="fa-solid fa-star" aria-hidden="true"></i>' +
                        '<span>MVP del Encuentro: <strong>' + escapeHtml(stats.mvp) + '</strong></span>' +
                    '</div>';
            }
        }

        dom.modalMatchStatsBody.innerHTML = html;
    }

    function openShortcutsModal() {
        if (!dom.modalShortcuts) return;
        state.lastFocusedElement = document.activeElement;
        dom.modalShortcuts.hidden = false;
        const closeBtn = dom.modalShortcuts.querySelector('.carrusel-modal-close');
        if (closeBtn) closeBtn.focus();
    }

    function closeAnyOpenModal() {
        if (dom.modalMatchStats && !dom.modalMatchStats.hidden) {
            dom.modalMatchStats.hidden = true;
            state.activeStatsMatchId = null;
        }
        if (dom.modalShortcuts && !dom.modalShortcuts.hidden) {
            dom.modalShortcuts.hidden = true;
        }
        if (state.lastFocusedElement && typeof state.lastFocusedElement.focus === 'function') {
            try { state.lastFocusedElement.focus(); } catch (e) {}
            state.lastFocusedElement = null;
        }
    }

    /* ======================================================================
       CONTROLES AUXILIARES (SALTAR A GOL, COPIAR RESUMEN, AUTO-LIVE, COMPACT)
       ====================================================================== */

    function irAlFinalDirecto() {
        const d = state.data;
        if (!d || (d.total_partidos || 0) <= 0) return;

        if (dom.preCarruselScreen) dom.preCarruselScreen.hidden = true;
        if (dom.liveHudContainer) dom.liveHudContainer.hidden = false;
        state.isPlaying = false;
        updatePlayPauseButton();

        const maxMin = Number(d.max_minuto) || 90;
        actualizarAExactoMinuto(maxMin, false);
    }

    function saltarAlSiguienteGol() {
        const timeline = (state.data && state.data.master_timeline) || [];
        for (let i = 0; i < timeline.length; i++) {
            const ev = timeline[i];
            if (ev.es_gol && Number(ev.minuto) > state.currentMinute) {
                actualizarAExactoMinuto(Number(ev.minuto), true);
                flashStadiumGoal(ev.partido_id);
                showGoalToast(ev);
                if (!state.isMuted) {
                    playAudioWithFallback('gol', playGoalSynth);
                }
                return;
            }
        }
        showUiToast('No quedan más goles por delante en esta jornada', 'info');
    }

    function cycleSpeed() {
        const speeds = [1, 2, 5, 0.5];
        const idx = speeds.indexOf(state.speedMultiplier);
        state.speedMultiplier = speeds[(idx + 1) % speeds.length];
        if (dom.btnSpeedToggle) {
            dom.btnSpeedToggle.textContent = state.speedMultiplier + 'x';
        }
    }

    function toggleSound() {
        state.isMuted = !state.isMuted;
        if (state.isMuted) stopAllAudioAndSpeech();

        if (dom.btnSonido) {
            dom.btnSonido.classList.toggle('active', !state.isMuted);
            dom.btnSonido.setAttribute('aria-pressed', String(!state.isMuted));
            dom.btnSonido.innerHTML = state.isMuted
                ? '<i class="fa-solid fa-volume-xmark" aria-hidden="true"></i>'
                : '<i class="fa-solid fa-volume-high" aria-hidden="true"></i>';
        }
    }

    function toggleVoz() {
        state.isVoiceActive = !state.isVoiceActive;
        if (!state.isVoiceActive && 'speechSynthesis' in window) {
            try { window.speechSynthesis.cancel(); } catch (e) {}
        }
        if (dom.btnVoz) {
            dom.btnVoz.classList.toggle('active', state.isVoiceActive);
            dom.btnVoz.setAttribute('aria-pressed', String(state.isVoiceActive));
        }
        if (state.isVoiceActive) {
            populateVoiceSelector();
            speakCarruselCommentary('Locución en directo activada desde el estudio central.', true);
        }
        showUiToast(
            state.isVoiceActive ? 'Locución por voz activada' : 'Locución por voz desactivada',
            'info'
        );
    }

    function toggleCompactView() {
        state.isCompactView = !state.isCompactView;
        if (dom.stadiumsGrid) {
            dom.stadiumsGrid.classList.toggle('stadiums-compact-view', state.isCompactView);
        }
        if (dom.btnCompactView) {
            dom.btnCompactView.classList.toggle('active', state.isCompactView);
            dom.btnCompactView.setAttribute('aria-pressed', String(state.isCompactView));
        }
    }

    function toggleWatchMode() {
        state.isWatchMode = !state.isWatchMode;
        if (dom.btnWatchMode) {
            dom.btnWatchMode.classList.toggle('active', state.isWatchMode);
            dom.btnWatchMode.setAttribute('aria-pressed', String(state.isWatchMode));
        }
        if (state.watchPollTimer) {
            clearInterval(state.watchPollTimer);
            state.watchPollTimer = null;
        }
        if (state.isWatchMode) {
            showUiToast('Auto-Live activado: vigilando nuevas rondas cada 35 s', 'info');
            state.watchPollTimer = setInterval(pollForNewRoundUpdates, WATCH_POLL_MS);
        } else {
            showUiToast('Auto-Live desactivado', 'info');
        }
    }

    function pollForNewRoundUpdates() {
        if (!state.isWatchMode || !state.data) return;
        const comp = state.data.comp_key || 'primera';
        const prevCount = (state.data.jornadas_disponibles || []).filter(function (j) { return j.disponible; }).length;
        const prevMatches = Number(state.data.total_partidos) || 0;

        fetch('/api/carrusel/datos/' + encodeURIComponent(comp) + '/default')
            .then(function (r) { return r.json(); })
            .then(function (json) {
                if (!json || json.status !== 'ok' || !json.carrusel) return;
                const nextCount = (json.carrusel.jornadas_disponibles || []).filter(function (j) { return j.disponible; }).length;
                const nextMatches = Number(json.carrusel.total_partidos) || 0;
                if (nextCount > prevCount || (nextMatches > 0 && prevMatches === 0)) {
                    state.data = json.carrusel;
                    reiniciarInterfazTrasCarga();
                    showUiToast('Nueva jornada detectada automáticamente', 'success');
                }
            })
            .catch(function () {});
    }

    function copyJornadaSummary() {
        if (!state.data) return;
        const partidos = state.data.partidos || [];
        const lines = [
            (state.data.comp_nombre || '') + ' — ' + (state.data.ronda_nombre || '') + ' (Min ' + state.currentMinute + '\')',
            ''
        ];
        for (let i = 0; i < partidos.length; i++) {
            const p = partidos[i];
            const ms = state.liveMatchState[p.id] || { gl: 0, gv: 0 };
            lines.push((p.local_nombre || p.local_id) + ' ' + ms.gl + ' - ' + ms.gv + ' ' + (p.visitante_nombre || p.visitante_id));
        }
        const text = lines.join('\n');

        if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
            navigator.clipboard.writeText(text)
                .then(function () { showUiToast('Resumen copiado al portapapeles', 'success'); })
                .catch(function () { fallbackCopyText(text); });
        } else {
            fallbackCopyText(text);
        }
    }

    function fallbackCopyText(text) {
        try {
            const ta = document.createElement('textarea');
            ta.value = text;
            ta.setAttribute('readonly', '');
            ta.style.position = 'fixed';
            ta.style.left = '-9999px';
            document.body.appendChild(ta);
            ta.select();
            document.execCommand('copy');
            document.body.removeChild(ta);
            showUiToast('Resumen copiado al portapapeles', 'success');
        } catch (e) {
            showUiToast('No se pudo copiar automáticamente', 'error');
        }
    }

    function reiniciarCarrusel() {
        stopPlaybackAndAudio();
        if (dom.standingImpactAlert) dom.standingImpactAlert.hidden = true;
        actualizarAExactoMinuto(0, true);
        if (dom.liveHudContainer) dom.liveHudContainer.hidden = false;
        if (dom.preCarruselScreen) dom.preCarruselScreen.hidden = true;
    }

    /* ======================================================================
       SCRUBBING DEL TIMELINE Y DELEGACIÓN DE EVENTOS
       ====================================================================== */

    function computeMinuteFromPointer(clientX) {
        if (!dom.timelineBar || !state.data) return 0;
        const rect = dom.timelineBar.getBoundingClientRect();
        if (!rect.width) return 0;
        const ratio = Math.min(1, Math.max(0, (clientX - rect.left) / rect.width));
        const maxMin = Number(state.data.max_minuto) || 90;
        return Math.round(ratio * maxMin);
    }

    function bindTimelineScrubbing() {
        if (!dom.timelineTrack || !dom.timelineBar) return;
        let isDragging = false;

        function scrubToClientX(x) {
            const targetMin = computeMinuteFromPointer(x);
            actualizarAExactoMinuto(targetMin, true);
        }

        dom.timelineTrack.addEventListener('mousedown', function (e) {
            const dot = e.target.closest('.timeline-marker-dot');
            if (dot) {
                const dotMin = Number(dot.getAttribute('data-minute') || 0);
                actualizarAExactoMinuto(dotMin, true);
                return;
            }
            isDragging = true;
            scrubToClientX(e.clientX);
        });

        window.addEventListener('mousemove', function (e) {
            if (!isDragging) return;
            scrubToClientX(e.clientX);
        });

        window.addEventListener('mouseup', function () {
            isDragging = false;
        });

        dom.timelineTrack.addEventListener('touchstart', function (e) {
            if (!e.touches || !e.touches.length) return;
            isDragging = true;
            scrubToClientX(e.touches[0].clientX);
        }, { passive: true });

        window.addEventListener('touchmove', function (e) {
            if (!isDragging || !e.touches || !e.touches.length) return;
            scrubToClientX(e.touches[0].clientX);
        }, { passive: true });

        window.addEventListener('touchend', function () {
            isDragging = false;
        });
    }

    function handleWorkspaceAction(action, triggerEl) {
        switch (action) {
            case 'toggle-theme':
                toggleStudioTheme();
                break;
            case 'toggle-fullscreen':
                toggleFullscreenMode();
                break;
            case 'open-shortcuts':
                openShortcutsModal();
                break;
            case 'start-carrusel':
                iniciarCarruselEnVivo();
                break;
            case 'skip-final':
                irAlFinalDirecto();
                break;
            case 'go-latest-round':
                cambiarRondaCarrusel(findLatestAvailableRoundClave());
                break;
            case 'toggle-play':
                togglePlayPause();
                break;
            case 'step-minute': {
                const delta = Number(triggerEl.getAttribute('data-delta') || 0);
                actualizarAExactoMinuto(state.currentMinute + delta, true);
                break;
            }
            case 'next-goal':
                saltarAlSiguienteGol();
                break;
            case 'cycle-speed':
                cycleSpeed();
                break;
            case 'toggle-sound':
                toggleSound();
                break;
            case 'toggle-voice':
                toggleVoz();
                break;
            case 'test-voice':
                initAudioContext();
                populateVoiceSelector();
                if (!state.isMuted) {
                    playAudioWithFallback('gol', playGoalSynth, { duckForVoice: true, volume: 0.72 });
                }
                {
                    const tidTest = setTimeout(function () {
                        speakCarruselCommentary(
                            '¡Conexión de prueba en directo! Todo preparado para narrar los goles y marcadores con total claridad.',
                            true,
                            { forceSpeak: true, rate: 1.05, pitch: 1.03 }
                        );
                    }, state.isMuted ? 0 : 620);
                    state.activeTimers.push(tidTest);
                }
                break;
            case 'toggle-watch':
                toggleWatchMode();
                break;
            case 'toggle-compact':
                toggleCompactView();
                break;
            case 'copy-summary':
                copyJornadaSummary();
                break;
            case 'restart-carrusel':
                reiniciarCarrusel();
                break;
            case 'reset-stadium-filter':
                setStadiumFilter('ALL');
                break;
            case 'open-stats': {
                const pid = triggerEl.getAttribute('data-partido-id');
                if (pid) openMatchStatsModal(pid);
                break;
            }
            case 'reveal-full-stats':
                state.revealSpoilerStats = true;
                if (state.activeStatsMatchId) {
                    renderMatchStatsModalContent(state.activeStatsMatchId);
                }
                break;
            case 'close-modal':
                closeAnyOpenModal();
                break;
            case 'close-cinema':
                closeCinemaOverlay();
                break;
            default:
                break;
        }
    }

    function cacheDomReferences() {
        dom.workspace = $('carruselWorkspace');
        dom.heroCompIcon = $('heroCompIcon');
        dom.heroCompName = $('heroCompName');
        dom.heroRoundName = $('heroRoundName');
        dom.heroValMatches = $('heroValMatches');
        dom.heroValEvents = $('heroValEvents');
        dom.heroValGoals = $('heroValGoals');
        dom.btnToggleTheme = $('btnToggleTheme');
        dom.btnFullscreen = $('btnFullscreen');
        dom.btnHudFullscreen = $('btnHudFullscreen');
        dom.btnExitToLeague = $('btnExitToLeague');

        dom.selectCompeticion = $('selectCompeticion');
        dom.selectRonda = $('selectRonda');
        dom.btnPrevRonda = $('btnPrevRonda');
        dom.btnNextRonda = $('btnNextRonda');
        dom.selectMiClub = $('selectMiClub');
        dom.selectVoiceCarrusel = $('selectVoiceCarrusel');
        dom.voiceQualityBadge = $('voiceQualityBadge');

        dom.preCarruselScreen = $('preCarruselScreen');
        dom.preReadyBox = $('preReadyBox');
        dom.prePendingBox = $('prePendingBox');
        dom.preCompIcon = $('preCompIcon');
        dom.preTitle = $('preTitle');
        dom.preStatPartidos = $('preStatPartidos');
        dom.preStatEventos = $('preStatEventos');
        dom.preStatGoles = $('preStatGoles');

        dom.liveHudContainer = $('liveHudContainer');
        dom.minuteDisplay = $('minuteDisplay');
        dom.periodBadge = $('periodBadge');
        dom.hudStatusDesc = $('hudStatusDesc');
        dom.btnPlayPause = $('btnPlayPause');
        dom.btnSpeedToggle = $('btnSpeedToggle');
        dom.btnSonido = $('btnSonido');
        dom.btnVoz = $('btnVoz');
        dom.btnWatchMode = $('btnWatchMode');
        dom.btnCompactView = $('btnCompactView');

        dom.timelineTrack = $('timelineTrack');
        dom.timelineBar = $('timelineBar');
        dom.timelineFill = $('timelineFill');
        dom.timelineMarkers = $('timelineMarkers');

        dom.kpiTotalGoles = $('kpiTotalGoles');
        dom.kpiPromedioGoles = $('kpiPromedioGoles');
        dom.kpiPartidoTop = $('kpiPartidoTop');
        dom.kpiPichichi = $('kpiPichichi');

        dom.badgePartidosCount = $('badgePartidosCount');
        dom.stadiumsGrid = $('stadiumsGrid');
        dom.stadiumsFilterEmpty = $('stadiumsFilterEmpty');

        dom.tickerFeedBox = $('tickerFeedBox');
        dom.standingsPanelTitle = $('standingsPanelTitle');
        dom.compRoundBadge = $('compRoundBadge');
        dom.standingImpactAlert = $('standingImpactAlert');
        dom.virtualStandingsSection = $('virtualStandingsSection');
        dom.virtualStandingsBody = $('virtualStandingsBody');
        dom.cupTiesSection = $('cupTiesSection');
        dom.cupTiesContainer = $('cupTiesContainer');

        dom.goalToast = $('broadcastGoalToast');
        dom.uiToastContainer = $('carruselToastContainer');

        dom.cinemaOverlay = $('liveCinemaOverlay');
        dom.cinemaCardContainer = $('cinemaCardContainer');
        dom.cinemaTvTitle = $('cinemaTvTitle');
        dom.cinemaMinuteTag = $('cinemaMinuteTag');
        dom.cinemaIconStage = $('cinemaIconStage');
        dom.cinemaEventBadge = $('cinemaEventBadge');
        dom.cinemaEventMainTitle = $('cinemaEventMainTitle');
        dom.cinemaEventSubtitle = $('cinemaEventSubtitle');
        dom.cinemaActorsRow = $('cinemaActorsRow');
        dom.cinemaVideoPlayer = $('cinemaVideoPlayer');
        dom.cinemaTimerFill = $('cinemaTimerFill');

        dom.modalMatchStats = $('modalMatchStats');
        dom.modalMatchTitle = $('modalMatchTitle');
        dom.modalMatchScore = $('modalMatchScore');
        dom.modalMatchStatsBody = $('modalMatchStatsBody');
        dom.modalFullReportLink = $('modalFullReportLink');
        dom.modalShortcuts = $('modalShortcuts');
    }

    function attachEventListeners() {
        // Fallback seguro sin onerror inline para cualquier escudo roto dentro del ámbito de carrusel
        document.addEventListener('error', function (e) {
            const target = e.target;
            if (!target || target.tagName !== 'IMG') return;
            if (target.dataset && target.dataset.fallbackApplied === '1') return;
            if (
                target.closest('.carrusel-workspace') ||
                target.closest('.live-cinema-overlay') ||
                target.closest('.carrusel-modal-backdrop')
            ) {
                if (target.dataset) target.dataset.fallbackApplied = '1';
                target.src = DEFAULT_CREST_SVG;
            }
        }, true);

        // Eventos del reproductor multimedia en Modo Cine sin handlers inline
        if (dom.cinemaVideoPlayer) {
            dom.cinemaVideoPlayer.addEventListener('loadeddata', function () {
                dom.cinemaVideoPlayer.hidden = false;
                dom.cinemaVideoPlayer.play().catch(function () {});
            });
            dom.cinemaVideoPlayer.addEventListener('error', function () {
                dom.cinemaVideoPlayer.hidden = true;
            });
        }

        // Delegación central de clics para acciones, filtros y duración
        document.addEventListener('click', function (e) {
            // Cerrar modal al hacer clic en el backdrop
            if (e.target.classList && e.target.classList.contains('carrusel-modal-backdrop')) {
                closeAnyOpenModal();
                return;
            }
            if (dom.cinemaOverlay && e.target === dom.cinemaOverlay) {
                closeCinemaOverlay();
                return;
            }

            const durPill = e.target.closest('.dur-pill');
            if (durPill) {
                const pills = document.querySelectorAll('.dur-pill');
                for (let i = 0; i < pills.length; i++) pills[i].classList.remove('active');
                durPill.classList.add('active');
                state.targetDurationSec = Number(durPill.getAttribute('data-duration') || 120);
                return;
            }

            const sChip = e.target.closest('[data-stadium-filter]');
            if (sChip) {
                setStadiumFilter(sChip.getAttribute('data-stadium-filter'));
                return;
            }

            const fChip = e.target.closest('[data-feed-filter]');
            if (fChip) {
                setFeedFilter(fChip.getAttribute('data-feed-filter'));
                return;
            }

            const vChip = e.target.closest('[data-virtual-filter]');
            if (vChip) {
                setVirtualFilter(vChip.getAttribute('data-virtual-filter'));
                return;
            }

            const actionEl = e.target.closest('[data-action]');
            if (actionEl) {
                handleWorkspaceAction(actionEl.getAttribute('data-action'), actionEl);
            }
        });

        // Controles de selección de competición, ronda y Mi Club
        if (dom.selectCompeticion) {
            dom.selectCompeticion.addEventListener('change', function () {
                cambiarCompeticionCarrusel(dom.selectCompeticion.value);
            });
        }
        if (dom.selectRonda) {
            dom.selectRonda.addEventListener('change', function () {
                cambiarRondaCarrusel(dom.selectRonda.value);
            });
        }
        if (dom.btnPrevRonda) {
            dom.btnPrevRonda.addEventListener('click', function () {
                const prevKey = getAdjacentRoundClave(true);
                if (prevKey) cambiarRondaCarrusel(prevKey);
            });
        }
        if (dom.btnNextRonda) {
            dom.btnNextRonda.addEventListener('click', function () {
                const nextKey = getAdjacentRoundClave(false);
                if (nextKey) cambiarRondaCarrusel(nextKey);
            });
        }
        if (dom.selectMiClub) {
            dom.selectMiClub.addEventListener('change', function () {
                seleccionarMiClub(dom.selectMiClub.value);
            });
        }
        if (dom.selectVoiceCarrusel) {
            dom.selectVoiceCarrusel.addEventListener('change', function () {
                onVoiceSelectionChanged(dom.selectVoiceCarrusel.value);
            });
        }
        if ('speechSynthesis' in window && window.speechSynthesis) {
            if (typeof window.speechSynthesis.addEventListener === 'function') {
                window.speechSynthesis.addEventListener('voiceschanged', populateVoiceSelector);
            } else if ('onvoiceschanged' in window.speechSynthesis) {
                window.speechSynthesis.onvoiceschanged = populateVoiceSelector;
            }
        }

        // Atajos de teclado
        document.addEventListener('keydown', function (e) {
            const tag = (e.target && e.target.tagName || '').toLowerCase();
            if (tag === 'input' || tag === 'textarea' || tag === 'select') return;

            if (e.key === 'Escape') {
                closeCinemaOverlay();
                closeAnyOpenModal();
                if (!document.fullscreenElement && document.body.classList.contains('is-fullscreen')) {
                    document.body.classList.remove('is-fullscreen');
                    syncFullscreenUI();
                }
                return;
            }

            if (e.key === '?' || (e.shiftKey && e.key === '/')) {
                e.preventDefault();
                openShortcutsModal();
                return;
            }

            const hudVisible = dom.liveHudContainer && !dom.liveHudContainer.hidden;
            if (e.code === 'Space' && hudVisible) {
                e.preventDefault();
                togglePlayPause();
            } else if (e.key === 'ArrowRight' && hudVisible) {
                e.preventDefault();
                actualizarAExactoMinuto(state.currentMinute + 1, true);
            } else if (e.key === 'ArrowLeft' && hudVisible) {
                e.preventDefault();
                actualizarAExactoMinuto(state.currentMinute - 1, true);
            } else if ((e.key === 'g' || e.key === 'G') && hudVisible) {
                saltarAlSiguienteGol();
            } else if (e.key === 'c' || e.key === 'C') {
                toggleCompactView();
            } else if (e.key === 'm' || e.key === 'M') {
                toggleSound();
            } else if (e.key === 'v' || e.key === 'V') {
                toggleVoz();
            } else if (e.key === 't' || e.key === 'T') {
                toggleStudioTheme();
            } else if (e.key === 'f' || e.key === 'F') {
                toggleFullscreenMode();
            }
        });

        document.addEventListener('fullscreenchange', syncFullscreenUI);
        window.addEventListener('popstate', function (e) {
            if (e.state && e.state.comp) {
                fetchCarruselSPA(e.state.comp, e.state.ronda || 'default', true);
            }
        });

        bindTimelineScrubbing();
    }

    function bootstrap() {
        cacheDomReferences();
        loadInitialTheme();

        const jsonEl = $('carruselBootstrapData');
        if (jsonEl && jsonEl.textContent) {
            try {
                state.data = JSON.parse(jsonEl.textContent);
            } catch (e) {
                console.error('Error parseando JSON inicial del carrusel:', e);
            }
        }

        attachEventListeners();
        populateVoiceSelector();

        if (state.data) {
            reiniciarInterfazTrasCarga();
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', bootstrap);
    } else {
        bootstrap();
    }
})();
