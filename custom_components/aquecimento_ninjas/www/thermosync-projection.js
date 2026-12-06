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
    const report = attributes.analysis || {};
    const language = (this._config.language || this._hass.locale?.language || this._hass.language || "en").toLowerCase();
    const locale = language.startsWith("pt") ? "pt-PT" : "en-GB";
    const portuguese = locale === "pt-PT";
    const fahrenheit = this._hass.config.unit_system.temperature === "°F";
    const points = (attributes.projection || [])
      .map((point) => ({
        at: Date.parse(point.at),
        temperature: Number(point.temperature_c),
      }))
      .filter((point) => Number.isFinite(point.at) && Number.isFinite(point.temperature));
    const reportMarkup = this._buildReport(attributes, report, locale, portuguese, fahrenheit);
    const chartTitle = this._escape(this._config.title || (portuguese ? "Projeção térmica" : "Temperature projection"));
    if (points.length < 2) {
      this._showEmpty(reportMarkup, chartTitle);
      return;
    }

    const width = 640;
    const height = 250;
    const margin = { top: 26, right: 24, bottom: 42, left: 48 };
    const plotWidth = width - margin.left - margin.right;
    const plotHeight = height - margin.top - margin.bottom;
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
      <ha-card>
        ${reportMarkup}
        <section class="chart-section">
          <h3>${chartTitle}</h3>
          <div class="chart-wrap">
          <svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${chartTitle}">
            ${grid}${targetLine}${markerMarkup}
            <polyline class="temperature" points="${line}" />
            <text class="axis-label" x="${margin.left}" y="${height - 2}">${formatTime(firstAt)}</text>
            <text class="axis-label" x="${width - margin.right}" y="${height - 2}" text-anchor="end">${formatTime(lastAt)}</text>
          </svg>
          </div>
        </section>
      </ha-card>
      <style>
        :host{display:block;color:var(--primary-text-color)}
        .report{padding:18px 20px 16px}
        .report-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;border-bottom:1px solid var(--divider-color);padding-bottom:12px}
        .kicker{margin:0 0 4px;color:var(--secondary-text-color);font-size:11px;font-weight:600;text-transform:uppercase}
        h2{margin:0;font-size:20px;font-weight:600}
        .status{flex:none;padding:5px 9px;border-radius:4px;background:var(--success-color,#4b9b74);color:var(--text-primary-color,#fff);font-size:11px;font-weight:600}
        .status.waiting{background:var(--warning-color,#d39a3c)}
        .status.no-heat{background:var(--success-color,#4b9b74)}
        .conclusion{margin:14px 0;color:var(--primary-text-color);line-height:1.55}
        .summary{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border-block:1px solid var(--divider-color)}
        .summary-item{min-width:0;padding:11px 12px;border-right:1px solid var(--divider-color)}
        .summary-item:last-child{border-right:0}
        .summary-label,.input-label{display:block;color:var(--secondary-text-color);font-size:11px}
        .summary-value{display:block;margin-top:4px;font-size:15px;font-weight:600;overflow-wrap:anywhere}
        .report-section{margin-top:16px}
        .report-section h3,.chart-section h3{margin:0 0 8px;font-size:14px;font-weight:600}
        .inputs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px 18px}
        .input{min-width:0;line-height:1.4;overflow-wrap:anywhere}
        .room-list{border-top:1px solid var(--divider-color)}
        .room-row{padding:10px 0;border-bottom:1px solid var(--divider-color)}
        .room-head{display:flex;align-items:baseline;justify-content:space-between;gap:12px}
        .room-head strong{font-size:13px}
        .confidence{color:var(--secondary-text-color);font-size:11px}
        .room-stats,.model-stats{display:flex;flex-wrap:wrap;gap:5px 16px;margin-top:5px;color:var(--secondary-text-color);font-size:12px}
        .room-stats strong,.model-stats strong{color:var(--primary-text-color);font-weight:500}
        .method{margin:12px 0 0;color:var(--secondary-text-color);font-size:12px;line-height:1.5}
        .chart-section{border-top:1px solid var(--divider-color);padding-top:14px}
        .chart-wrap{padding:4px 14px 12px}
        svg{display:block;width:100%;height:auto;overflow:visible;font:12px var(--paper-font-body1_-_font-family, sans-serif)}
        .grid{stroke:var(--divider-color);stroke-width:1}
        .axis-label{fill:var(--secondary-text-color);font-size:11px}
        .temperature{fill:none;stroke:var(--success-color,#4b9b74);stroke-width:3;stroke-linecap:round;stroke-linejoin:round}
        .target{stroke:var(--warning-color,#d39a3c);stroke-width:2;stroke-dasharray:6 5}
        .target-label{fill:var(--warning-color,#d39a3c);font-size:11px}
        .marker{stroke:var(--primary-color);stroke-width:1.5;stroke-dasharray:3 4}
        .marker-1{stroke:var(--warning-color,#d39a3c)}
        .marker-label{fill:var(--secondary-text-color);font-size:10px}
        .empty{padding:12px 14px 18px;color:var(--secondary-text-color)}
        @media(max-width:600px){.report{padding:15px}.summary{grid-template-columns:repeat(2,minmax(0,1fr))}.summary-item:nth-child(2){border-right:0}.summary-item:nth-child(-n+2){border-bottom:1px solid var(--divider-color)}.inputs{grid-template-columns:1fr}.status{max-width:45%;text-align:center}}
      </style>`;
  }

  _buildReport(attributes, report, locale, portuguese, fahrenheit) {
    const t = portuguese ? {
      title: "Último relatório",
      complete: "Análise concluída",
      waiting: "Análise sem recomendação",
      noHeating: "Aquecimento não recomendado",
      noHeatingAction: "Não ligar",
      noHeatingConclusion: "Para o próximo bloco de conforto, às {comfort}, a temperatura projetada da divisão {room}, sem aquecimento, é {projected}, igual ou acima do objetivo de {target}. Não é aconselhável ligar o aquecimento neste bloco.",
      unavailable: "Relatório detalhado indisponível nesta versão da integração.",
      completedAt: "Concluído",
      comfort: "Próximo conforto",
      start: "Início recomendado",
      reference: "Divisão de referência",
      projected: "Temperatura projetada no conforto",
      conclusion: "Para o próximo período de conforto de {comfort}, os dados da divisão {room} indicam iniciar o aquecimento às {start}. O objetivo configurado é {target}; {projected}.",
      noRecommendation: "A análise foi executada, mas ainda não existe uma recomendação calculável para o próximo período.",
      sources: "Dados considerados",
      history: "Histórico interior/exterior e aquecimento",
      forecast: "Pontos meteorológicos usados",
      weather: "Entidade meteorológica",
      outdoor: "Fonte de temperatura exterior",
      schedule: "Horário semanal",
      boiler: "Estado do aquecimento",
      rooms: "Ajuste do modelo por divisão",
      method: "Método",
      methodText: "O modelo térmico é ajustado com amostras sincronizadas de temperatura interior e exterior, estado do aquecimento e janelas fechadas. A projeção combina o modelo com a previsão horária e procura o início mais tardio, em passos de 5 minutos, que prevê atingir o objetivo configurado no horário de conforto.",
      days: "dias",
      points: "pontos",
      until: "até",
      current: "Interior",
      target: "Meta conforto",
      samples: "amostras sincronizadas",
      pairs: "pares ajustados",
      heatingPairs: "aquecimento ligado",
      coolingPairs: "aquecimento desligado",
      calibrations: "calibrações usadas",
      heatRate: "ganho térmico",
      lossRate: "coef. perda",
      fitError: "erro do ajuste",
      noModel: "Sem modelo térmico disponível",
      passive: "sem aquecimento",
      noProjection: "Projeção indisponível: aguardam-se dados e previsão suficientes.",
      projection: "Projeção térmica",
    } : {
      title: "Latest report",
      complete: "Analysis complete",
      waiting: "Analysis without recommendation",
      noHeating: "Heating not recommended",
      noHeatingAction: "Do not turn on",
      noHeatingConclusion: "For the next comfort block at {comfort}, the room {room} is projected to be {projected} without heating, at or above the {target} target. Heating is not recommended for this block.",
      unavailable: "Detailed report unavailable in this integration version.",
      completedAt: "Completed",
      comfort: "Next comfort period",
      start: "Recommended start",
      reference: "Reference room",
      projected: "Projected temperature at comfort",
      conclusion: "For the next comfort period at {comfort}, the data for {room} indicate starting heating at {start}. The configured target is {target}; {projected}.",
      noRecommendation: "The analysis ran, but a start recommendation cannot yet be calculated for the next period.",
      sources: "Data considered",
      history: "Indoor/outdoor and heating history",
      forecast: "Weather points used",
      weather: "Weather entity",
      outdoor: "Outdoor temperature source",
      schedule: "Weekly schedule",
      boiler: "Heating state",
      rooms: "Model fit by room",
      method: "Method",
      methodText: "The thermal model is fitted from synchronized indoor and outdoor temperature, heating-state, and closed-window observations. The projection combines the fitted model with the hourly forecast and finds the latest start in 5-minute steps that is projected to reach the configured target by the scheduled comfort time.",
      days: "days",
      points: "points",
      until: "through",
      current: "Indoor",
      target: "Comfort target",
      samples: "synchronized samples",
      pairs: "fitted pairs",
      heatingPairs: "heating on",
      coolingPairs: "heating off",
      calibrations: "calibrations used",
      heatRate: "heat gain",
      lossRate: "heat-loss coeff.",
      fitError: "fit error",
      noModel: "No thermal model available",
      passive: "without heating",
      noProjection: "Projection unavailable: waiting for sufficient history and forecast.",
      projection: "Temperature projection",
    };
    const formatDate = (value, options = { day: "numeric", month: "long", weekday: "long" }) => {
      const date = new Date(value);
      return Number.isNaN(date.getTime()) ? "—" : new Intl.DateTimeFormat(locale, options).format(date);
    };
    const formatTime = (value) => formatDate(value, { hour: "2-digit", minute: "2-digit" });
    const formatNumber = (value, digits = 1) => value === null || value === undefined || !Number.isFinite(Number(value))
      ? "—"
      : Number(value).toLocaleString(locale, { minimumFractionDigits: digits, maximumFractionDigits: digits });
    const formatCount = (value) => Number(value || 0).toLocaleString(locale);
    const temp = (value) => {
      if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
      const display = fahrenheit ? Number(value) * 9 / 5 + 32 : Number(value);
      return `${formatNumber(display)} ${fahrenheit ? "°F" : "°C"}`;
    };
    const safe = (value) => this._escape(value ?? "—");
    const comfortAt = report.comfort_at || attributes.comfort_at;
    const startAt = report.start_at || attributes.start_at;
    const ready = attributes.status === "ready" && comfortAt && startAt;
    const noHeating = attributes.status === "no_heating_needed" || report.decision === "do_not_heat";
    const status = noHeating ? t.noHeating : ready ? t.complete : t.waiting;
    const scheduleDate = comfortAt
      ? `${formatDate(comfortAt)} ${portuguese ? "às" : "at"} ${formatTime(comfortAt)}`
      : "—";
    const roomName = report.room_name || attributes.room || "—";
    const target = report.target_c ?? attributes.target_c;
    const predicted = report.predicted_at_comfort_c ?? attributes.predicted_at_comfort_c;
    const passiveProjection = report.projected_without_heating_c
      ?? attributes.projected_without_heating_c
      ?? predicted;
    const projectedText = predicted === null || predicted === undefined
      ? t.projected + ": —"
      : `${t.projected}: ${temp(predicted)}`;
    const conclusion = noHeating
      ? t.noHeatingConclusion
        .replace("{comfort}", safe(scheduleDate))
        .replace("{room}", safe(roomName))
        .replace("{projected}", safe(temp(passiveProjection)))
        .replace("{target}", safe(temp(target)))
      : ready
      ? t.conclusion
        .replace("{comfort}", safe(scheduleDate))
        .replace("{room}", safe(roomName))
        .replace("{start}", safe(formatTime(startAt)))
        .replace("{target}", safe(temp(target)))
        .replace("{projected}", safe(projectedText))
      : t.noRecommendation;
    const rooms = Array.isArray(report.rooms) ? report.rooms : [];
    const roomRows = rooms.map((room) => {
      const confidence = room.confidence === null || room.confidence === undefined
        ? t.noModel
        : `${Math.round(Number(room.confidence) * 100)}%`;
      const modelText = room.heat_gain_c_per_hour === null || room.heat_gain_c_per_hour === undefined
        ? `<div class="model-stats">${safe(t.noModel)}</div>`
        : `<div class="model-stats">
            <span>${safe(t.heatRate)} <strong>${formatNumber(room.heat_gain_c_per_hour)} °C/h</strong></span>
            <span>${safe(t.lossRate)} <strong>${formatNumber(room.heat_loss_per_hour, 3)} h⁻¹</strong></span>
            <span>${safe(t.fitError)} <strong>${formatNumber(room.fit_error_c_per_hour)} °C/h</strong></span>
          </div>`;
      return `<div class="room-row">
        <div class="room-head"><strong>${safe(room.name)}</strong><span class="confidence">${safe(confidence)}${room.confidence === null || room.confidence === undefined ? "" : portuguese ? " confiança" : " confidence"}</span></div>
        <div class="room-stats">
          <span>${safe(t.current)} <strong>${temp(room.current_c)}</strong></span>
          ${room.projected_without_heating_c === null || room.projected_without_heating_c === undefined ? "" : `<span>${safe(t.passive)} <strong>${temp(room.projected_without_heating_c)}</strong></span>`}
          <span>${safe(t.target)} <strong>${temp(room.target_c)}</strong></span>
          <span>${formatCount(room.sample_count)} ${safe(t.samples)}</span>
          <span>${formatCount(room.model_sample_count)} ${safe(t.pairs)} (${formatCount(room.heating_sample_count)} ${safe(t.heatingPairs)}, ${formatCount(room.cooling_sample_count)} ${safe(t.coolingPairs)})</span>
          ${room.calibration_count ? `<span><strong>${formatCount(room.calibration_count)}</strong> ${safe(t.calibrations)}</span>` : ""}
        </div>${modelText}
      </div>`;
    }).join("");
    const forecast = report.forecast_point_count === undefined
      ? "—"
      : `${formatCount(report.forecast_point_count)} ${t.points}${report.forecast_until ? ` · ${t.until} ${formatDate(report.forecast_until, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}` : ""}`;
    const completion = report.completed_at ? formatDate(report.completed_at, { day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "—";
    const history = report.history_days === undefined ? "—" : `${formatCount(report.history_days)} ${t.days}`;
    return `<section class="report">
      <div class="report-head"><div><p class="kicker">THERMOSYNC · ${safe(t.completedAt)} ${safe(completion)}</p><h2>${safe(t.title)}</h2></div><span class="status ${noHeating ? "no-heat" : ready ? "" : "waiting"}">${safe(status)}</span></div>
      <p class="conclusion">${conclusion}</p>
      <div class="summary">
        <div class="summary-item"><span class="summary-label">${safe(t.comfort)}</span><strong class="summary-value">${safe(scheduleDate)}</strong></div>
        <div class="summary-item"><span class="summary-label">${safe(t.start)}</span><strong class="summary-value">${safe(noHeating ? t.noHeatingAction : startAt ? formatTime(startAt) : "—")}</strong></div>
        <div class="summary-item"><span class="summary-label">${safe(t.reference)}</span><strong class="summary-value">${safe(roomName)}</strong></div>
        <div class="summary-item"><span class="summary-label">${safe(t.projected)}</span><strong class="summary-value">${safe(temp(predicted))}</strong></div>
      </div>
      <section class="report-section"><h3>${safe(t.sources)}</h3>
        <div class="inputs">
          <div class="input"><span class="input-label">${safe(t.history)}</span>${history}</div>
          <div class="input"><span class="input-label">${safe(t.forecast)}</span>${forecast}</div>
          <div class="input"><span class="input-label">${safe(t.weather)}</span>${safe(report.weather_entity)}</div>
          <div class="input"><span class="input-label">${safe(t.outdoor)}</span>${safe(report.outdoor_source)}</div>
          <div class="input"><span class="input-label">${safe(t.schedule)}</span>${safe(report.schedule_entity)}</div>
          <div class="input"><span class="input-label">${safe(t.boiler)}</span>${safe(report.boiler_entity)}</div>
        </div>
      </section>
      <section class="report-section"><h3>${safe(t.rooms)}</h3><div class="room-list">${roomRows || `<div class="room-row">${safe(t.noModel)}</div>`}</div></section>
      <p class="method"><strong>${safe(t.method)}:</strong> ${safe(t.methodText)}</p>
    </section>`;
  }

  _showEmpty(reportMarkup, chartTitle) {
    this._ensureRoot();
    const message = this._escape(this._config.emptyMessage || "Projection unavailable");
    this.shadowRoot.innerHTML = `
      <ha-card>${reportMarkup}<section class="chart-section"><h3>${chartTitle}</h3><div class="empty">${message}</div></section></ha-card>
      <style>
        :host{display:block;color:var(--primary-text-color)}.report{padding:18px 20px 16px}.report-head{display:flex;justify-content:space-between;gap:12px;border-bottom:1px solid var(--divider-color);padding-bottom:12px}.kicker{margin:0 0 4px;color:var(--secondary-text-color);font-size:11px;font-weight:600;text-transform:uppercase}h2{margin:0;font-size:20px}.status{padding:5px 9px;border-radius:4px;background:var(--warning-color,#d39a3c);font-size:11px;font-weight:600}.status.no-heat{background:var(--success-color,#4b9b74)}.conclusion{margin:14px 0;line-height:1.55}.summary{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border-block:1px solid var(--divider-color)}.summary-item{padding:11px 12px;border-right:1px solid var(--divider-color)}.summary-item:last-child{border:0}.summary-label,.input-label{display:block;color:var(--secondary-text-color);font-size:11px}.summary-value{display:block;margin-top:4px;font-size:15px;overflow-wrap:anywhere}.report-section{margin-top:16px}.report-section h3,.chart-section h3{margin:0 0 8px;font-size:14px}.inputs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px 18px}.input{overflow-wrap:anywhere}.room-row{padding:10px 0;border-top:1px solid var(--divider-color)}.room-stats,.model-stats{display:flex;flex-wrap:wrap;gap:5px 16px;margin-top:5px;color:var(--secondary-text-color);font-size:12px}.method{color:var(--secondary-text-color);font-size:12px;line-height:1.5}.chart-section{border-top:1px solid var(--divider-color);padding:14px 14px 0}.empty{padding:12px 0 18px;color:var(--secondary-text-color)}@media(max-width:600px){.report{padding:15px}.summary{grid-template-columns:repeat(2,minmax(0,1fr))}.summary-item:nth-child(2){border-right:0}.summary-item:nth-child(-n+2){border-bottom:1px solid var(--divider-color)}.inputs{grid-template-columns:1fr}}
      </style>`;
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

const CALIBRATION_TEXT = {
  pt: {
    title: "Calibração ThermoSync",
    subtitle: "Ensaio de resposta ao degrau (step-response test)",
    intro: "A caldeira liga com todas as válvulas abertas (degrau de aquecimento) e depois desliga para as divisões arrefecerem livremente. Os parâmetros térmicos medidos são guardados e complementam o histórico nos cálculos seguintes.",
    requirements: "Requisitos",
    reqs: [
      "Janelas e portas exteriores fechadas durante todo o ensaio.",
      "Divisões sem pessoas e sem outras fontes de calor (forno, lareira, aquecedores).",
      "De preferência à noite, sem sol direto.",
      "Sensores de temperatura a reportar normalmente.",
      "As regras normais de aquecimento (horário, modos, Boost) ficam suspensas até terminar.",
    ],
    duration: "Duração estimada",
    maximum: "máximo",
    start: "Iniciar calibração",
    cancel: "Cancelar",
    confirm: "Iniciar a calibração? A caldeira vai ligar com todas as válvulas abertas e as regras normais ficam suspensas durante várias horas.",
    confirmCancel: "Cancelar a calibração em curso? Os dados recolhidos serão descartados.",
    heating: "1/2 · Degrau de aquecimento",
    cooling: "2/2 · Arrefecimento livre",
    remaining: "Tempo restante estimado",
    finishing: "A terminar",
    latest: "Termina o mais tardar às",
    change: "variação",
    cap: "limite",
    successful: "Calibrações bem-sucedidas",
    history: "Histórico",
    noRuns: "Ainda não foi feita nenhuma calibração.",
    status: { success: "Concluída", rejected: "Rejeitada", aborted: "Cancelada" },
    reasons: {
      user: "pelo utilizador", window: "janela aberta", sensor: "sensor sem leitura",
      heating_off: "aquecimento desligado", emergency: "emergência", restart: "reinício do Home Assistant",
      unload: "integração recarregada", insufficient_response: "resposta insuficiente",
    },
    gain: "ganho", loss: "perda", tau: "τ", fit: "erro", rejectedRoom: "rejeitada",
    room: "Divisão", confidence: "Confiança", samples: "Amostras (aq./arr.)", finished: "Terminou",
    outdoor: "Exterior no início", heatingTime: "Aquecimento", coolingTime: "Arrefecimento",
    gainHead: "Ganho (°C/h)", lossHead: "Perda (h⁻¹)", tauHead: "τ (h)", fitHead: "Erro (°C/h)",
  },
  en: {
    title: "ThermoSync calibration",
    subtitle: "Step-response test",
    intro: "The boiler fires with every valve open (heating step), then stops so the rooms cool freely. The measured thermal parameters are stored and complement the history in later calculations.",
    requirements: "Requirements",
    reqs: [
      "Windows and outside doors closed for the whole test.",
      "Rooms unoccupied and without other heat sources (oven, fireplace, heaters).",
      "Preferably at night, without direct sun.",
      "Temperature sensors reporting normally.",
      "Normal heating rules (schedule, modes, Boost) are suspended until it ends.",
    ],
    duration: "Estimated duration",
    maximum: "maximum",
    start: "Start calibration",
    cancel: "Cancel",
    confirm: "Start the calibration? The boiler will fire with every valve open and the normal rules are suspended for several hours.",
    confirmCancel: "Cancel the running calibration? The collected data will be discarded.",
    heating: "1/2 · Heating step",
    cooling: "2/2 · Free cooling",
    remaining: "Estimated time remaining",
    finishing: "Finishing",
    latest: "Ends at the latest at",
    change: "change",
    cap: "cap",
    successful: "Successful calibrations",
    history: "History",
    noRuns: "No calibration has been run yet.",
    status: { success: "Completed", rejected: "Rejected", aborted: "Cancelled" },
    reasons: {
      user: "by the user", window: "window open", sensor: "sensor not reporting",
      heating_off: "heating turned off", emergency: "emergency", restart: "Home Assistant restart",
      unload: "integration reloaded", insufficient_response: "insufficient response",
    },
    gain: "gain", loss: "loss", tau: "τ", fit: "error", rejectedRoom: "rejected",
    room: "Room", confidence: "Confidence", samples: "Samples (heat/cool)", finished: "Finished",
    outdoor: "Outdoor at start", heatingTime: "Heating", coolingTime: "Cooling",
    gainHead: "Gain (°C/h)", lossHead: "Loss (h⁻¹)", tauHead: "τ (h)", fitHead: "Error (°C/h)",
  },
};

class ThermoSyncCalibrationCard extends HTMLElement {
  setConfig(config) {
    if (!config.entity) throw new Error("ThermoSync calibration card requires an entity");
    this._config = config;
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  connectedCallback() {
    this._timer = setInterval(() => this._tickCountdown(), 1000);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
  }

  getCardSize() {
    return 5;
  }

  _text() {
    const language = (this._config.language || this._hass.locale?.language || this._hass.language || "en").toLowerCase();
    return language.startsWith("pt") ? [CALIBRATION_TEXT.pt, "pt-PT"] : [CALIBRATION_TEXT.en, "en-GB"];
  }

  _duration(minutes) {
    const total = Math.max(0, Math.round(minutes));
    const hours = Math.floor(total / 60);
    return hours ? `${hours} h ${String(total % 60).padStart(2, "0")} min` : `${total} min`;
  }

  _countdown(ms) {
    const total = Math.max(0, Math.floor(ms / 1000));
    const pad = (value) => String(value).padStart(2, "0");
    return `${pad(Math.floor(total / 3600))}:${pad(Math.floor((total % 3600) / 60))}:${pad(total % 60)}`;
  }

  _tickCountdown() {
    const element = this.shadowRoot?.querySelector(".countdown");
    if (!element || !this._estimatedEnd) return;
    const remaining = this._estimatedEnd - Date.now();
    const [t] = this._text();
    element.textContent = remaining > 0 ? this._countdown(remaining) : t.finishing;
  }

  async _call(service, question) {
    if (!window.confirm(question)) return;
    try {
      await this._hass.callService("aquecimento_ninjas", service, {});
    } catch (error) {
      window.alert(error?.message || String(error));
    }
  }

  _render() {
    if (!this._config || !this._hass) return;
    const state = this._hass.states[this._config.entity];
    const attributes = state?.attributes || {};
    const phase = state?.state || "idle";
    const [t, locale] = this._text();
    const safe = (value) => this._escape(value ?? "—");
    const number = (value, digits = 2) => Number.isFinite(Number(value))
      ? new Intl.NumberFormat(locale, { maximumFractionDigits: digits }).format(Number(value))
      : "—";
    const time = (value) => {
      const parsed = Date.parse(value);
      return Number.isFinite(parsed)
        ? new Date(parsed).toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" })
        : "—";
    };
    const date = (value) => {
      const parsed = Date.parse(value);
      return Number.isFinite(parsed)
        ? new Date(parsed).toLocaleString(locale, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })
        : "—";
    };
    const running = phase === "heating" || phase === "cooling";
    this._estimatedEnd = running ? Date.parse(attributes.estimated_end) : null;
    const runs = Array.isArray(attributes.runs) ? attributes.runs : [];
    const history = runs.length
      ? runs.map((run) => {
        const roomRows = Object.values(run.rooms || {}).map((room) => room.accepted
          ? `<tr><td>${safe(room.name)}</td><td>${number(room.heat_gain_c_per_hour)}</td><td>${number(room.heat_loss_per_hour, 3)}</td><td>${number(room.time_constant_h, 1)}</td><td>${number(room.rmse_c_per_hour)}</td><td>${Math.round(Number(room.confidence) * 100)}%</td><td>${safe(room.heating_sample_count)} / ${safe(room.cooling_sample_count)}</td></tr>`
          : `<tr><td>${safe(room.name)}</td><td colspan="6" class="muted">${safe(t.rejectedRoom)} · ${safe(room.sample_count)} ${safe(t.samples.split(" ")[0].toLowerCase())}</td></tr>`).join("");
        const table = roomRows
          ? `<div class="table-wrap"><table><thead><tr><th>${safe(t.room)}</th><th>${safe(t.gainHead)}</th><th>${safe(t.lossHead)}</th><th>${safe(t.tauHead)}</th><th>${safe(t.fitHead)}</th><th>${safe(t.confidence)}</th><th>${safe(t.samples)}</th></tr></thead><tbody>${roomRows}</tbody></table></div>`
          : "";
        const reason = run.reason ? ` · ${safe(t.reasons[run.reason] || run.reason)}${run.detail ? ` – ${safe(run.detail)}` : ""}` : "";
        const meta = `<div class="run-meta muted">${safe(t.finished)} ${safe(date(run.finished_at))} · ${safe(t.heatingTime)} ${safe(this._duration(run.heating_minutes))} · ${safe(t.coolingTime)} ${safe(this._duration(run.cooling_minutes))} · ${safe(t.outdoor)} ${number(run.outdoor_start_c, 1)} °C</div>`;
        const open = this._openRuns?.has(run.started_at) ? " open" : "";
        return `<details class="run" data-run="${safe(run.started_at)}"${open}><summary class="run-head"><span>${safe(date(run.started_at))}</span><span class="badge ${safe(run.status)}">${safe(t.status[run.status] || run.status)}${reason}</span></summary>${meta}${table}</details>`;
      }).join("")
      : `<p class="muted">${safe(t.noRuns)}</p>`;
    const live = running
      ? `<div class="live">
          <div class="phase">${safe(phase === "heating" ? t.heating : t.cooling)}</div>
          <div class="countdown-label">${safe(t.remaining)}</div>
          <div class="countdown">—</div>
          <div class="muted">${safe(t.latest)} ${safe(time(attributes.latest_end))}</div>
          <div class="rooms">${(attributes.rooms || []).map((room) => `<div class="room"><strong>${safe(room.name)}</strong><span>${number(room.current_c, 1)} °C</span><span class="muted">${safe(t.change)} ${Number(room.change_c) >= 0 ? "+" : ""}${number(room.change_c, 1)} °C · ${safe(t.cap)} ${number(room.cap_c, 1)} °C</span></div>`).join("")}</div>
          <button class="cancel">${safe(t.cancel)}</button>
        </div>`
      : `<div class="prep">
          <h3>${safe(t.requirements)}</h3>
          <ul>${t.reqs.map((item) => `<li>${safe(item)}</li>`).join("")}</ul>
          <div class="duration"><span class="muted">${safe(t.duration)}</span><strong>${safe(this._duration(attributes.estimated_minutes))}</strong><span class="muted">(${safe(t.maximum)} ${safe(this._duration(attributes.maximum_minutes))})</span></div>
          <button class="start">${safe(t.start)}</button>
        </div>`;

    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `
      <ha-card>
        <section class="head">
          <div><h2>${safe(t.title)}</h2><p class="muted">${safe(t.subtitle)}</p></div>
          <div class="count"><strong>${safe(attributes.successful_runs ?? 0)}</strong><span class="muted">${safe(t.successful)}</span></div>
        </section>
        <p class="intro">${safe(t.intro)}</p>
        ${live}
        <section class="history"><h3>${safe(t.history)}</h3>${history}</section>
      </ha-card>
      <style>
        :host{display:block;color:var(--primary-text-color)}
        ha-card{padding:18px 20px}
        .head{display:flex;justify-content:space-between;gap:12px;align-items:flex-start;border-bottom:1px solid var(--divider-color);padding-bottom:12px}
        h2{margin:0;font-size:20px;font-weight:600} h3{margin:0 0 8px;font-size:14px;font-weight:600}
        .muted{color:var(--secondary-text-color);font-size:12px;margin:2px 0 0}
        .count{text-align:right;display:flex;flex-direction:column}.count strong{font-size:24px}
        .intro{line-height:1.5;margin:12px 0}
        ul{margin:0 0 12px;padding-left:20px;line-height:1.6}
        .duration{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap;margin-bottom:14px}.duration strong{font-size:16px}
        button{border:0;border-radius:6px;padding:10px 16px;font-size:14px;font-weight:600;cursor:pointer;color:var(--text-primary-color,#fff)}
        .start{background:var(--primary-color)} .cancel{background:var(--error-color,#c0392b);margin-top:12px}
        .live{border:1px solid var(--divider-color);border-radius:8px;padding:14px;text-align:center}
        .phase{font-weight:600;color:var(--warning-color,#d39a3c)}
        .countdown-label{margin-top:8px;color:var(--secondary-text-color);font-size:12px}
        .countdown{font-size:34px;font-weight:600;font-variant-numeric:tabular-nums;letter-spacing:1px}
        .rooms{display:grid;gap:6px;margin-top:12px;text-align:left}
        .room{display:flex;gap:10px;flex-wrap:wrap;align-items:baseline;border-top:1px solid var(--divider-color);padding-top:6px}
        .history{margin-top:16px;border-top:1px solid var(--divider-color);padding-top:12px}
        .run{padding:8px 0;border-bottom:1px solid var(--divider-color)}
        .run-head{display:flex;justify-content:space-between;gap:10px;font-size:13px;cursor:pointer}
        .run-meta{margin:8px 0}
        .table-wrap{overflow-x:auto}
        table{width:100%;border-collapse:collapse;font-size:12px;font-variant-numeric:tabular-nums}
        th,td{padding:4px 8px;text-align:right;white-space:nowrap} th:first-child,td:first-child{text-align:left}
        th{color:var(--secondary-text-color);font-weight:500;border-bottom:1px solid var(--divider-color)}
        .badge{font-size:11px;font-weight:600;padding:2px 7px;border-radius:4px;color:var(--text-primary-color,#fff);background:var(--secondary-text-color)}
        .badge.success{background:var(--success-color,#4b9b74)} .badge.aborted{background:var(--warning-color,#d39a3c)} .badge.rejected{background:var(--error-color,#c0392b)}
      </style>`;
    this.shadowRoot.querySelectorAll("details.run").forEach((element) => element.addEventListener("toggle", () => {
      this._openRuns = this._openRuns || new Set();
      if (element.open) this._openRuns.add(element.dataset.run);
      else this._openRuns.delete(element.dataset.run);
    }));
    this.shadowRoot.querySelector(".start")?.addEventListener("click", () => this._call("start_calibration", t.confirm));
    this.shadowRoot.querySelector(".cancel")?.addEventListener("click", () => this._call("cancel_calibration", t.confirmCancel));
    this._tickCountdown();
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

customElements.define("aquecimento-ninjas-thermosync-calibration", ThermoSyncCalibrationCard);

window.customCards = window.customCards || [];
window.customCards.push({
  type: "aquecimento-ninjas-thermosync-projection",
  name: "ThermoSync projection",
  description: "Projected room temperature and recommended heating start.",
});
window.customCards.push({
  type: "aquecimento-ninjas-thermosync-calibration",
  name: "ThermoSync calibration",
  description: "Step-response test that measures each room's thermal parameters.",
});