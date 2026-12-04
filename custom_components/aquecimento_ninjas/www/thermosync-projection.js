class ThermoSyncProjectionCard extends HTMLElement {
  setConfig(config) {
    if (!config.entity) throw new Error("ThermoSync projection card requires an entity");
    this._config = config;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  getCardSize() {
    return 4;
  }

  _render() {
    if (!this._config || !this._hass) return;
    const state = this._hass.states[this._config.entity];
    const attributes = state?.attributes || {};
    const points = (attributes.projection || [])
      .map((point) => ({
        at: Date.parse(point.at),
        temperature: Number(point.temperature_c),
      }))
      .filter((point) => Number.isFinite(point.at) && Number.isFinite(point.temperature));

    if (points.length < 2) {
      this._showEmpty();
      return;
    }

    const width = 640;
    const height = 250;
    const margin = { top: 26, right: 24, bottom: 42, left: 48 };
    const plotWidth = width - margin.left - margin.right;
    const plotHeight = height - margin.top - margin.bottom;
    const fahrenheit = this._hass.config.unit_system.temperature === "°F";
    const displayTemperature = (value) => fahrenheit ? value * 9 / 5 + 32 : value;
    for (const point of points) point.temperature = displayTemperature(point.temperature);
    const target = displayTemperature(Number(attributes.target_c));
    const unit = fahrenheit ? "°F" : "°C";
    const values = points.map((point) => point.temperature);
    if (Number.isFinite(target)) values.push(target);
    const range = Math.max(1, Math.max(...values) - Math.min(...values));
    const minimum = Math.min(...values) - range * 0.12;
    const maximum = Math.max(...values) + range * 0.12;
    const firstAt = points[0].at;
    const lastAt = points[points.length - 1].at;
    const x = (at) => margin.left + ((at - firstAt) / (lastAt - firstAt)) * plotWidth;
    const y = (value) => margin.top + ((maximum - value) / (maximum - minimum)) * plotHeight;
    const line = points.map((point) => `${x(point.at).toFixed(1)},${y(point.temperature).toFixed(1)}`).join(" ");
    const startAt = Date.parse(attributes.start_at);
    const comfortAt = Date.parse(attributes.comfort_at);
    const startX = Number.isFinite(startAt) ? x(startAt) : null;
    const comfortX = Number.isFinite(comfortAt) ? x(comfortAt) : null;
    const formatTime = (timestamp) => new Date(timestamp).toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
    });
    const title = this._escape(this._config.title || "Projected room temperature");
    const targetLine = Number.isFinite(target)
      ? `<line class="target" x1="${margin.left}" x2="${width - margin.right}" y1="${y(target)}" y2="${y(target)}" />
        <text class="target-label" x="${width - margin.right}" y="${y(target) - 7}" text-anchor="end">${target.toFixed(1)} ${unit}</text>`
      : "";
    const markers = [
      [startX, this._config.startLabel || "Start"],
      [comfortX, this._config.comfortLabel || "Comfort"],
    ].filter(([position]) => position !== null);
    const markerMarkup = markers.map(([position, label], index) => `
      <line class="marker marker-${index}" x1="${position}" x2="${position}" y1="${margin.top}" y2="${height - margin.bottom}" />
      <text class="marker-label" x="${position}" y="${height - 12}" text-anchor="middle">${this._escape(label)}</text>
    `).join("");
    const grid = [0, 0.5, 1].map((fraction) => {
      const value = maximum - fraction * (maximum - minimum);
      const position = margin.top + fraction * plotHeight;
      return `<line class="grid" x1="${margin.left}" x2="${width - margin.right}" y1="${position}" y2="${position}" />
        <text class="axis-label" x="${margin.left - 8}" y="${position + 4}" text-anchor="end">${value.toFixed(1)}°</text>`;
    }).join("");

    this._ensureRoot();
    this.shadowRoot.innerHTML = `
      <ha-card header="${title}">
        <div class="chart-wrap">
          <svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${title}">
            ${grid}${targetLine}${markerMarkup}
            <polyline class="temperature" points="${line}" />
            <text class="axis-label" x="${margin.left}" y="${height - 2}">${formatTime(firstAt)}</text>
            <text class="axis-label" x="${width - margin.right}" y="${height - 2}" text-anchor="end">${formatTime(lastAt)}</text>
          </svg>
        </div>
      </ha-card>
      <style>
        :host{display:block;color:var(--primary-text-color)}
        .chart-wrap{padding:8px 14px 12px}
        svg{display:block;width:100%;height:auto;overflow:visible;font:12px var(--paper-font-body1_-_font-family, sans-serif)}
        .grid{stroke:var(--divider-color);stroke-width:1}
        .axis-label{fill:var(--secondary-text-color);font-size:11px}
        .temperature{fill:none;stroke:var(--success-color,#4b9b74);stroke-width:3;stroke-linecap:round;stroke-linejoin:round}
        .target{stroke:var(--warning-color,#d39a3c);stroke-width:2;stroke-dasharray:6 5}
        .target-label{fill:var(--warning-color,#d39a3c);font-size:11px}
        .marker{stroke:var(--primary-color);stroke-width:1.5;stroke-dasharray:3 4}
        .marker-1{stroke:var(--warning-color,#d39a3c)}
        .marker-label{fill:var(--secondary-text-color);font-size:10px}
        .empty{padding:18px 16px;color:var(--secondary-text-color)}
      </style>`;
  }

  _showEmpty() {
    this._ensureRoot();
    const title = this._escape(this._config.title || "Projected room temperature");
    const message = this._escape(this._config.emptyMessage || "Projection unavailable");
    this.shadowRoot.innerHTML = `
      <ha-card header="${title}"><div class="empty">${message}</div></ha-card>
      <style>.empty{padding:18px 16px;color:var(--secondary-text-color)}</style>`;
  }

  _ensureRoot() {
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
  }

  _escape(value) {
    return String(value).replace(/[&<>"']/g, (character) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    })[character]);
  }
}

customElements.define("aquecimento-ninjas-thermosync-projection", ThermoSyncProjectionCard);

window.customCards = window.customCards || [];
window.customCards.push({
  type: "aquecimento-ninjas-thermosync-projection",
  name: "ThermoSync projection",
  description: "Projected room temperature and recommended heating start.",
});