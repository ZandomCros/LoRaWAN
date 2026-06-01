/**
 * Dashboard LoRaWAN – auto-refresh via fetch('/api/latest') sin recarga de página.
 * Indicador visual: verde (<2 min), amarillo (2-5 min), rojo (>5 min).
 */
const Dashboard = (() => {
    let _intervalId = null;

    function statusClass(minutesAgo) {
        if (minutesAgo === null || minutesAgo === undefined) return 'status-red';
        if (minutesAgo < 2)  return 'status-green';
        if (minutesAgo < 5)  return 'status-yellow';
        return 'status-red';
    }

    function formatMinutesAgo(m) {
        if (m === null || m === undefined) return 'Sin datos';
        if (m < 1)  return 'Hace <1 min';
        if (m < 60) return `Hace ${Math.round(m)} min`;
        return `Hace ${(m / 60).toFixed(1)} h`;
    }

    function buildCard(node) {
        const cls  = statusClass(node.minutes_ago);
        const temp = node.temperature !== null ? node.temperature?.toFixed(1) : '—';
        const hum  = node.humidity    !== null ? node.humidity?.toFixed(1)    : '—';
        const rssi = node.rssi        !== null ? `${node.rssi} dBm`           : '—';

        return `
            <div class="node-card">
                <div class="node-card-header">
                    <div>
                        <div class="node-name">${escHtml(node.name)}</div>
                        <div class="node-id">${escHtml(node.node_id)}</div>
                    </div>
                    <div class="node-status ${cls}"></div>
                </div>
                <div class="node-metrics">
                    <div class="metric">
                        <div class="metric-value metric-temp">${temp}</div>
                        <div class="metric-label">°C</div>
                    </div>
                    <div class="metric">
                        <div class="metric-value metric-hum">${hum}</div>
                        <div class="metric-label">% HR</div>
                    </div>
                </div>
                <div class="node-footer">
                    <span>RSSI: ${rssi}</span>
                    <span>${formatMinutesAgo(node.minutes_ago)}</span>
                </div>
            </div>`;
    }

    function escHtml(str) {
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;');
    }

    async function refresh() {
        const indicator = document.getElementById('updateIndicator');
        try {
            const res   = await fetch('/api/latest');
            const nodes = await res.json();
            const grid  = document.getElementById('nodesGrid');

            if (!nodes.length) {
                grid.innerHTML = '<div class="loading-msg">No hay nodos activos registrados.</div>';
            } else {
                grid.innerHTML = nodes.map(buildCard).join('');
            }

            if (indicator) {
                indicator.textContent = `Última actualización: ${new Date().toLocaleTimeString('es-MX')}`;
            }
        } catch (err) {
            console.error('Error actualizando dashboard:', err);
            if (indicator) indicator.textContent = 'Error de conexión';
        }
    }

    function init({ refreshInterval = 30000 } = {}) {
        refresh();
        _intervalId = setInterval(refresh, refreshInterval);
    }

    function stop() {
        if (_intervalId) clearInterval(_intervalId);
    }

    return { init, stop, refresh };
})();
