/**
 * Dashboard Analítico — Comunidad Virtual
 * Integra Chart.js para visualizaciones (barras, dona, mapa de calor, tendencia)
 * y WebSockets para actualización en tiempo real ante mutaciones (POST/PUT/PATCH/DELETE).
 *
 * SECCIÓN A: Indicadores dinámicos mediante WebSockets
 *   - KPIs actualizados en tiempo real
 *   - Gráficas reconstruidas con datos recalculados del servidor
 *   - Mapa de calor regenerado en cada mutación
 *
 * SECCIÓN B: Visualizaciones históricas mediante REST
 *   - Tabla paginada con filtros consumida desde /api/interacciones
 *   - Datos reales de la base de datos en la nube (no simulados)
 */

let paginaActual = 1;
let totalPaginas = 1;
let wsClient = null;
let pingStartTime = 0;
let totalEventosRecibidos = 0;

// Referencias a instancias de Chart.js para destruirlas y recrearlas
let chartTemasBarras = null;
let chartPolaridadDona = null;
let chartCanalesBarras = null;
let chartTendenciaTemporal = null;

document.addEventListener('DOMContentLoaded', () => {
    console.log('[*] Dashboard Analítico inicializado.');

    // Cargar datos analíticos iniciales inyectados por el servidor
    const dataEl = document.getElementById('analytics-data');
    if (dataEl) {
        try {
            const analitica = JSON.parse(dataEl.textContent);
            renderizarGraficas(analitica);
            renderizarMapaCalor(analitica.mapa_calor);
        } catch (e) {
            console.error('[!] Error parseando datos analíticos:', e);
        }
    }

    cargarInteracciones(1);
    iniciarWebSocket();
});

// ============================================================
// 1. CHART.JS — GRÁFICAS DINÁMICAS
// ============================================================

const CHART_COLORS = {
    positivo: 'rgba(52, 211, 153, 0.85)',
    neutro: 'rgba(148, 163, 184, 0.85)',
    negativo: 'rgba(248, 113, 113, 0.85)',
    barras: [
        'rgba(99, 102, 241, 0.8)',
        'rgba(139, 92, 246, 0.8)',
        'rgba(236, 72, 153, 0.8)',
        'rgba(244, 114, 182, 0.8)',
        'rgba(56, 189, 248, 0.8)',
        'rgba(52, 211, 153, 0.8)',
        'rgba(251, 191, 36, 0.8)',
        'rgba(248, 113, 113, 0.8)',
    ],
    canales: {
        'facebook': 'rgba(59, 130, 246, 0.8)',
        'instagram': 'rgba(236, 72, 153, 0.8)',
        'twitter/x': 'rgba(56, 189, 248, 0.8)',
        'telegram': 'rgba(34, 211, 238, 0.8)',
        'tiktok': 'rgba(248, 113, 113, 0.8)',
        'discord': 'rgba(139, 92, 246, 0.8)',
    },
};

const CHART_DEFAULTS = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
        legend: {
            labels: { color: '#94a3b8', font: { size: 10 } }
        }
    },
    scales: {
        x: { ticks: { color: '#64748b', font: { size: 9 } }, grid: { color: 'rgba(51, 65, 85, 0.3)' } },
        y: { ticks: { color: '#64748b', font: { size: 9 } }, grid: { color: 'rgba(51, 65, 85, 0.3)' } },
    }
};

function renderizarGraficas(data) {
    renderizarBarrasTemas(data.top_temas || []);
    renderizarDonaPoaleridad(data.distribucion_polaridad || {});
    renderizarBarrasCanales(data.top_canales || []);
    renderizarTendenciaTemporal(data.tendencia_historica || []);
}

/**
 * Gráfica de Barras Verticales — Interacciones por Tema
 */
function renderizarBarrasTemas(temas) {
    const ctx = document.getElementById('chart-temas-barras');
    if (!ctx) return;

    if (chartTemasBarras) chartTemasBarras.destroy();

    const labels = temas.map(t => t.tema.replace(/_/g, ' '));
    const valores = temas.map(t => t.conteo);
    const colores = temas.map((_, i) => CHART_COLORS.barras[i % CHART_COLORS.barras.length]);

    chartTemasBarras = new Chart(ctx, {
        type: 'bar',
        data: {
            labels,
            datasets: [{
                label: 'Interacciones',
                data: valores,
                backgroundColor: colores,
                borderColor: colores.map(c => c.replace('0.8', '1')),
                borderWidth: 1,
                borderRadius: 4,
            }]
        },
        options: {
            ...CHART_DEFAULTS,
            plugins: {
                ...CHART_DEFAULTS.plugins,
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        afterLabel: (ctx) => {
                            const t = temas[ctx.dataIndex];
                            return `Sentimiento: ${t.sentimiento_promedio > 0 ? '+' : ''}${t.sentimiento_promedio}\nReacciones: ${t.reacciones_totales}\n${t.porcentaje}% del total`;
                        }
                    }
                }
            },
        }
    });
}

/**
 * Gráfica de Dona — Distribución de Polaridad Emocional
 */
function renderizarDonaPoaleridad(polaridad) {
    const ctx = document.getElementById('chart-polaridad-dona');
    if (!ctx) return;

    if (chartPolaridadDona) chartPolaridadDona.destroy();

    const valores = polaridad.valores || [0, 0, 0];
    const porcentajes = polaridad.porcentajes || [0, 0, 0];

    chartPolaridadDona = new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: ['Positivo (> +0.1)', 'Neutro (-0.1 a +0.1)', 'Negativo (< -0.1)'],
            datasets: [{
                data: valores,
                backgroundColor: [CHART_COLORS.positivo, CHART_COLORS.neutro, CHART_COLORS.negativo],
                borderColor: ['rgba(52, 211, 153, 1)', 'rgba(148, 163, 184, 1)', 'rgba(248, 113, 113, 1)'],
                borderWidth: 2,
                hoverOffset: 8,
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: '55%',
            plugins: {
                legend: {
                    position: 'bottom',
                    labels: { color: '#94a3b8', font: { size: 10 }, padding: 12, usePointStyle: true, pointStyleWidth: 8 }
                },
                tooltip: {
                    callbacks: {
                        label: (ctx) => `${ctx.label}: ${ctx.raw} (${porcentajes[ctx.dataIndex]}%)`
                    }
                }
            }
        }
    });
}

/**
 * Gráfica de Barras Horizontales — Interacciones por Canal
 */
function renderizarBarrasCanales(canales) {
    const ctx = document.getElementById('chart-canales-barras');
    if (!ctx) return;

    if (chartCanalesBarras) chartCanalesBarras.destroy();

    const labels = canales.map(c => c.canal);
    const valores = canales.map(c => c.conteo);
    const colores = canales.map(c => CHART_COLORS.canales[c.canal.toLowerCase()] || 'rgba(148, 163, 184, 0.8)');

    chartCanalesBarras = new Chart(ctx, {
        type: 'bar',
        data: {
            labels,
            datasets: [{
                label: 'Interacciones',
                data: valores,
                backgroundColor: colores,
                borderColor: colores.map(c => c.replace('0.8', '1')),
                borderWidth: 1,
                borderRadius: 4,
            }]
        },
        options: {
            ...CHART_DEFAULTS,
            indexAxis: 'y',
            plugins: {
                ...CHART_DEFAULTS.plugins,
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        afterLabel: (ctx) => {
                            const c = canales[ctx.dataIndex];
                            return `Sentimiento: ${c.sentimiento_promedio > 0 ? '+' : ''}${c.sentimiento_promedio}\n${c.porcentaje}% del total`;
                        }
                    }
                }
            },
        }
    });
}

/**
 * Gráfica de Línea + Área — Tendencia Temporal Histórica
 */
function renderizarTendenciaTemporal(tendencia) {
    const ctx = document.getElementById('chart-tendencia-temporal');
    if (!ctx) return;

    if (chartTendenciaTemporal) chartTendenciaTemporal.destroy();

    const labels = tendencia.map(t => t.periodo);
    const interacciones = tendencia.map(t => t.total_interacciones);
    const sentimientos = tendencia.map(t => t.sentimiento_promedio);

    chartTendenciaTemporal = new Chart(ctx, {
        type: 'line',
        data: {
            labels,
            datasets: [
                {
                    label: 'Interacciones',
                    data: interacciones,
                    borderColor: 'rgba(99, 102, 241, 1)',
                    backgroundColor: 'rgba(99, 102, 241, 0.1)',
                    fill: true,
                    tension: 0.3,
                    pointRadius: 3,
                    pointBackgroundColor: 'rgba(99, 102, 241, 1)',
                    yAxisID: 'y',
                },
                {
                    label: 'Sentimiento Prom.',
                    data: sentimientos,
                    borderColor: 'rgba(52, 211, 153, 1)',
                    backgroundColor: 'rgba(52, 211, 153, 0.08)',
                    fill: true,
                    tension: 0.3,
                    pointRadius: 3,
                    pointBackgroundColor: 'rgba(52, 211, 153, 1)',
                    yAxisID: 'y1',
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: {
                legend: {
                    labels: { color: '#94a3b8', font: { size: 10 }, usePointStyle: true, pointStyleWidth: 8 }
                }
            },
            scales: {
                x: {
                    ticks: { color: '#64748b', font: { size: 8 }, maxRotation: 45 },
                    grid: { color: 'rgba(51, 65, 85, 0.3)' }
                },
                y: {
                    type: 'linear', position: 'left',
                    title: { display: true, text: 'Interacciones', color: '#6366f1', font: { size: 9 } },
                    ticks: { color: '#6366f1', font: { size: 9 } },
                    grid: { color: 'rgba(51, 65, 85, 0.3)' },
                },
                y1: {
                    type: 'linear', position: 'right',
                    title: { display: true, text: 'Sentimiento', color: '#34d399', font: { size: 9 } },
                    ticks: { color: '#34d399', font: { size: 9 } },
                    grid: { drawOnChartArea: false },
                    min: -1, max: 1,
                }
            }
        }
    });
}

/**
 * Mapa de Calor — Construido con celdas HTML con colores de intensidad
 */
function renderizarMapaCalor(mapaCalor) {
    const container = document.getElementById('heatmap-container');
    if (!container || !mapaCalor) return;

    const canales = mapaCalor.canales || [];
    const temas = mapaCalor.temas || [];
    const celdas = mapaCalor.celdas || [];

    if (canales.length === 0 || temas.length === 0) {
        container.innerHTML = '<div class="text-slate-500 text-xs text-center py-8">No hay datos suficientes para el mapa de calor.</div>';
        return;
    }

    // Indexar celdas
    const lookup = {};
    celdas.forEach(c => { lookup[`${c.canal}|${c.tema}`] = c; });

    let html = '<table class="w-full border-collapse text-[10px]">';
    // Header
    html += '<thead><tr><th class="p-2 text-slate-500 text-left font-medium">Canal \\ Tema</th>';
    temas.forEach(t => {
        html += `<th class="p-2 text-slate-400 font-medium text-center" style="min-width:80px">${t.replace(/_/g, ' ')}</th>`;
    });
    html += '</tr></thead><tbody>';

    canales.forEach(canal => {
        html += `<tr><td class="p-2 text-slate-300 font-semibold whitespace-nowrap">${canal}</td>`;
        temas.forEach(tema => {
            const cell = lookup[`${canal}|${tema}`] || { conteo: 0, intensidad: 0, sentimiento_promedio: 0 };
            const intensity = cell.intensidad;
            const color = intensityToColor(intensity);
            const sent = cell.sentimiento_promedio;
            const sentSign = sent > 0 ? '+' : '';

            html += `<td class="p-1 text-center">
                <div class="heatmap-cell rounded-md px-2 py-2.5 cursor-default transition-all"
                     style="background-color: ${color}"
                     title="${canal} × ${tema}\nConteo: ${cell.conteo}\nIntensidad: ${intensity}\nSentimiento: ${sentSign}${sent}">
                    <span class="font-mono font-bold ${cell.conteo > 0 ? 'text-white' : 'text-slate-600'}">${cell.conteo}</span>
                </div>
            </td>`;
        });
        html += '</tr>';
    });

    html += '</tbody></table>';
    container.innerHTML = html;
}

function intensityToColor(intensity) {
    if (intensity <= 0) return 'rgba(30, 41, 59, 0.6)';
    if (intensity < 0.2) return 'rgba(49, 46, 129, 0.6)';
    if (intensity < 0.4) return 'rgba(67, 56, 202, 0.6)';
    if (intensity < 0.6) return 'rgba(79, 70, 229, 0.7)';
    if (intensity < 0.8) return 'rgba(34, 211, 238, 0.6)';
    return 'rgba(52, 211, 153, 0.7)';
}

// ============================================================
// 2. WEBSOCKET — COMUNICACIÓN BIDIRECCIONAL EN TIEMPO REAL
// ============================================================

function iniciarWebSocket() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws/dashboard`;
    console.log(`[*] Conectando WebSocket a ${wsUrl}...`);
    actualizarEstadoWS('conectando');

    try {
        wsClient = new WebSocket(wsUrl);

        wsClient.onopen = () => {
            console.log('[✓] WebSocket conectado.');
            actualizarEstadoWS('conectado');
            enviarPing();
        };

        wsClient.onmessage = (event) => {
            try {
                procesarMensajeWebSocket(JSON.parse(event.data));
            } catch (err) {
                console.error('[!] Error parseando mensaje WS:', err);
            }
        };

        wsClient.onclose = () => {
            actualizarEstadoWS('desconectado');
            setTimeout(iniciarWebSocket, 3000);
        };

        wsClient.onerror = () => {
            actualizarEstadoWS('error');
        };
    } catch (e) {
        actualizarEstadoWS('error');
        setTimeout(iniciarWebSocket, 4000);
    }
}

function actualizarEstadoWS(estado) {
    const badge = document.getElementById('ws-status-badge');
    const dot = document.getElementById('ws-status-dot');
    const text = document.getElementById('ws-status-text');
    if (!badge || !dot || !text) return;

    if (estado === 'conectado') {
        badge.className = 'hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-emerald-950/80 text-emerald-400 border border-emerald-800 transition-colors shadow-sm';
        dot.className = 'w-2.5 h-2.5 rounded-full bg-emerald-400 animate-pulse';
        text.textContent = 'En Vivo';
    } else if (estado === 'conectando') {
        badge.className = 'hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-amber-950/80 text-amber-400 border border-amber-800 transition-colors shadow-sm';
        dot.className = 'w-2.5 h-2.5 rounded-full bg-amber-400 animate-ping';
        text.textContent = 'Conectando...';
    } else {
        badge.className = 'hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-red-950/80 text-red-400 border border-red-800 transition-colors shadow-sm';
        dot.className = 'w-2.5 h-2.5 rounded-full bg-red-400';
        text.textContent = 'Reconectando...';
    }
}

function enviarPing() {
    if (wsClient && wsClient.readyState === WebSocket.OPEN) {
        pingStartTime = performance.now();
        wsClient.send(JSON.stringify({ action: 'ping' }));
    }
    setTimeout(enviarPing, 25000);
}

function procesarMensajeWebSocket(msg) {
    const eventType = msg.event;

    if (eventType === 'pong') {
        const latency = Math.round(performance.now() - pingStartTime);
        const el = document.getElementById('ws-latency-badge');
        if (el) el.textContent = `Ping: ${latency} ms`;
        return;
    }

    if (eventType === 'conexion_establecida') {
        registrarEventoFeed('INFO', 'Conexión WebSocket establecida con el servidor.', 'text-cyan-400');
        if (msg.metricas) {
            actualizarMetricasKPI(msg.metricas);
            renderizarGraficas(msg.metricas);
            if (msg.metricas.mapa_calor) renderizarMapaCalor(msg.metricas.mapa_calor);
        }
        return;
    }

    totalEventosRecibidos++;
    const counter = document.getElementById('ws-event-counter');
    if (counter) counter.textContent = `${totalEventosRecibidos} evento(s) recibido(s)`;

    // Actualizar KPIs y gráficas con métricas recalculadas
    if (msg.metricas) {
        actualizarMetricasKPI(msg.metricas);
        renderizarGraficas(msg.metricas);
        if (msg.metricas.mapa_calor) renderizarMapaCalor(msg.metricas.mapa_calor);
    }

    switch (eventType) {
        case 'interaccion_creada':
            registrarEventoFeed('POST 201', msg.mensaje, 'text-emerald-400');
            resaltarMetrica('stat-interacciones');
            cargarInteracciones(1, msg.id_interaccion);
            break;
        case 'interaccion_actualizada':
            registrarEventoFeed(`${msg.tipo_operacion || 'PUT/PATCH'} 200`, msg.mensaje, 'text-amber-400');
            cargarInteracciones(paginaActual, msg.id_interaccion);
            break;
        case 'interaccion_eliminada':
            registrarEventoFeed('DELETE 200', msg.mensaje, 'text-red-400');
            resaltarMetrica('stat-interacciones');
            cargarInteracciones(paginaActual);
            break;
        case 'stats_update':
            break;
        default:
            registrarEventoFeed('EVENT', msg.mensaje || JSON.stringify(msg), 'text-slate-300');
    }
}

function registrarEventoFeed(tipo, texto, colorClase) {
    const feed = document.getElementById('ws-events-feed');
    const placeholder = document.getElementById('ws-feed-placeholder');
    if (!feed) return;
    if (placeholder) placeholder.remove();

    const ahora = new Date().toLocaleTimeString();
    const item = document.createElement('div');
    item.className = 'flex items-start gap-2 py-1 px-2 rounded bg-slate-900/90 border border-slate-800/80 animate-fade-in text-[11px]';
    item.innerHTML = `
        <span class="text-slate-500 font-mono flex-shrink-0">[${ahora}]</span>
        <span class="px-1.5 py-0.2 rounded font-bold font-mono text-[10px] bg-slate-800 ${colorClase} flex-shrink-0">${tipo}</span>
        <span class="text-slate-200 truncate flex-1">${escapeHtml(texto)}</span>
    `;
    feed.insertBefore(item, feed.firstChild);
    while (feed.children.length > 15) feed.removeChild(feed.lastChild);
}

/**
 * Actualiza TODOS los indicadores KPI con los datos recalculados del servidor
 */
function actualizarMetricasKPI(m) {
    if (!m) return;

    setTexto('stat-total-usuarios', m.total_usuarios);
    setTexto('stat-usuarios-activos', m.usuarios_activos);
    setTexto('stat-usuarios-riesgo', m.usuarios_en_riesgo);
    setTexto('stat-usuarios-inactivos', m.usuarios_inactivos);
    setTexto('stat-interacciones', m.total_interacciones);

    if (m.sentimiento_promedio !== undefined) {
        const v = m.sentimiento_promedio;
        setTexto('stat-sentimiento', `${v > 0 ? '+' : ''}${v.toFixed(2)}`);
    }
    if (m.indice_salud_comunidad !== undefined) {
        setTexto('stat-indice-salud', m.indice_salud_comunidad.toFixed(1));
    }
    if (m.desviacion_sentimiento !== undefined) {
        setTexto('stat-desviacion', m.desviacion_sentimiento.toFixed(3));
    }
    if (m.reacciones_promedio !== undefined) {
        setTexto('stat-reacciones-promedio', m.reacciones_promedio.toFixed(2));
    }
    if (m.tasa_riesgo_pct !== undefined) {
        setTexto('stat-tasa-riesgo', m.tasa_riesgo_pct.toFixed(1) + '%');
    }
}

function setTexto(id, valor) {
    const el = document.getElementById(id);
    if (el && valor !== undefined && valor !== null) {
        el.textContent = valor;
        el.classList.add('animate-metric-flash');
        setTimeout(() => el.classList.remove('animate-metric-flash'), 800);
    }
}

function resaltarMetrica(id) {
    const el = document.getElementById(id);
    if (!el) return;
    el.classList.add('text-cyan-300', 'scale-110');
    setTimeout(() => el.classList.remove('text-cyan-300', 'scale-110'), 600);
}

// ============================================================
// 3. CONSULTA HISTÓRICA DE INTERACCIONES (REST)
// ============================================================

async function cargarInteracciones(page = 1, idResaltar = null) {
    paginaActual = page;
    const tbody = document.getElementById('interacciones-tbody');
    if (!tbody) return;

    const busqueda = document.getElementById('filtro-busqueda')?.value.trim() || '';
    const canal = document.getElementById('filtro-canal')?.value || '';
    const tema = document.getElementById('filtro-tema')?.value || '';
    const sentimientoFiltro = document.getElementById('filtro-sentimiento')?.value || '';

    const params = new URLSearchParams({ page, page_size: 10, ordenar_por: 'timestamp', direccion: 'desc' });
    if (busqueda) params.append('busqueda', busqueda);
    if (canal) params.append('canal', canal);
    if (tema) params.append('tema', tema);
    if (sentimientoFiltro === 'positivo') params.append('sentimiento_min', '0.2');
    else if (sentimientoFiltro === 'negativo') params.append('sentimiento_max', '-0.2');
    else if (sentimientoFiltro === 'neutro') { params.append('sentimiento_min', '-0.2'); params.append('sentimiento_max', '0.2'); }

    try {
        const resp = await fetch(`/api/interacciones?${params.toString()}`);
        if (!resp.ok) {
            tbody.innerHTML = `<tr><td colspan="8" class="py-6 text-center text-red-400">Error ${resp.status} ${resp.statusText}</td></tr>`;
            return;
        }
        renderizarInteracciones(await resp.json(), idResaltar);
    } catch (err) {
        console.error('Error cargando interacciones:', err);
    }
}

function renderizarInteracciones(data, idResaltar = null) {
    const tbody = document.getElementById('interacciones-tbody');
    const info = document.getElementById('paginacion-info');
    const act = document.getElementById('paginacion-actual');
    const btnPrev = document.getElementById('btn-prev-page');
    const btnNext = document.getElementById('btn-next-page');

    totalPaginas = data.total_paginas || 1;
    if (info) info.textContent = `Página ${data.page} de ${totalPaginas} (${data.total} registros)`;
    if (act) act.textContent = data.page;
    if (btnPrev) btnPrev.disabled = data.page <= 1;
    if (btnNext) btnNext.disabled = data.page >= totalPaginas;

    if (!data.items || data.items.length === 0) {
        tbody.innerHTML = '<tr><td colspan="8" class="py-8 text-center text-slate-500">Sin resultados con los filtros seleccionados.</td></tr>';
        return;
    }

    tbody.innerHTML = data.items.map(it => {
        let sentBadge = '<span class="text-slate-500">N/D</span>';
        if (it.sentimiento !== null && it.sentimiento !== undefined) {
            const val = parseFloat(it.sentimiento);
            const color = val > 0.1 ? 'text-emerald-400 bg-emerald-950/60 border-emerald-800' :
                          val < -0.1 ? 'text-red-400 bg-red-950/60 border-red-800' :
                          'text-slate-300 bg-slate-800 border-slate-700';
            sentBadge = `<span class="px-2 py-0.5 rounded font-mono text-[10px] font-semibold border ${color}">${val > 0 ? '+' : ''}${val.toFixed(2)}</span>`;
        }

        const textoCorto = it.texto ? (it.texto.length > 50 ? it.texto.substring(0, 47) + '...' : it.texto) : '<em class="text-slate-600">Sin texto</em>';
        const canalBadge = it.canal ? `<span class="px-1.5 py-0.5 rounded text-[10px] bg-slate-800 border border-slate-700 uppercase font-mono text-indigo-300">${it.canal}</span>` : '-';
        const tipoBadge = it.tipo ? `<span class="text-[10px] text-slate-400 block">${it.tipo}</span>` : '';
        const esResaltado = idResaltar && it.id_interaccion === idResaltar;
        const rowClass = esResaltado ? 'bg-cyan-950/40 border-l-4 border-l-cyan-400 transition-all duration-700' : 'hover:bg-slate-800/40 transition-colors';

        return `<tr class="${rowClass}">
            <td class="py-3 px-4 font-mono font-semibold text-indigo-400">
                ${it.id_interaccion}
                ${esResaltado ? '<span class="ml-1 text-[9px] px-1 bg-cyan-500/20 text-cyan-300 rounded font-sans">NUEVO</span>' : ''}
            </td>
            <td class="py-3 px-4 font-mono text-slate-300">
                <button onclick="verUsuarioInteracciones('${it.id_usuario}')" class="hover:text-indigo-400 underline decoration-dotted">${it.id_usuario}</button>
            </td>
            <td class="py-3 px-4">${canalBadge}${tipoBadge}</td>
            <td class="py-3 px-4 text-slate-300">${it.tema || 'general'}</td>
            <td class="py-3 px-4 text-slate-200" title="${escapeHtml(it.texto || '')}">${escapeHtml(textoCorto)}</td>
            <td class="py-3 px-4 text-center">${sentBadge}</td>
            <td class="py-3 px-4 text-center font-mono text-slate-300">${it.reacciones_recibidas || 0}</td>
            <td class="py-3 px-4 text-right">
                <button onclick="verDetalleInteraccion('${it.id_interaccion}')" class="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white text-[11px] font-medium transition-colors">JSON</button>
            </td>
        </tr>`;
    }).join('');
}

function cambiarPagina(delta) {
    const nueva = paginaActual + delta;
    if (nueva >= 1 && nueva <= totalPaginas) cargarInteracciones(nueva);
}

function verDetalleInteraccion(id) { testRestEndpoint(`/api/interacciones/${id}`); }
function verUsuarioInteracciones(idUsuario) { testRestEndpoint(`/api/usuarios/${idUsuario}/interacciones`); }

function escapeHtml(str) {
    if (!str) return '';
    return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#039;');
}
