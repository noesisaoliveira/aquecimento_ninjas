function selectedDashboardLanguage(config, hass) {
  const selected = config?.language;
  return selected === "pt" || selected === "en"
    ? selected
    : (hass?.language || "en").toLowerCase().startsWith("pt") ? "pt" : "en";
}

function selectedDashboardLocale(config, hass) {
  return selectedDashboardLanguage(config, hass) === "pt" ? "pt-PT" : "en";
}

class AquecimentoNinjasBetaRoom extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._controls = [];
    this._helpers = null;
    this._helpersPromise = null;
  }

  setConfig(config) {
    this._config = config || {};
    this._ensureHelpers();
    this._render();
  }

  set hass(value) {
    this._hass = value;
    for (const control of this._controls) control.hass = value;
    this._update();
  }

  get hass() {
    return this._hass;
  }

  getCardSize() {
    return 7;
  }

  connectedCallback() {
    this._ensureHelpers();
  }

  _text(key) {
    return COPY[selectedDashboardLanguage(this._config, this.hass)][key];
  }

  _escape(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    })[char]);
  }

  _ensureHelpers() {
    if (!this.isConnected || this._helpers || this._helpersPromise || typeof window.loadCardHelpers !== "function") return;
    this._helpersPromise = window.loadCardHelpers().then((helpers) => {
      this._helpers = helpers;
      this._render();
    }).catch(() => {
      this.shadowRoot.innerHTML = "";
    });
  }

  _render() {
    if (!this._helpers || !this._config) return;
    const cards = this._config.cards || {};
    this.shadowRoot.innerHTML = `
      <style>
        :host{display:block;min-width:0;color:var(--primary-text-color);--room-accent:#e47b4e;--room-line:#59666d}
        *{box-sizing:border-box}
        .room-card{position:relative;min-width:0;overflow:hidden;padding:13px 14px 14px 18px;border:1px solid color-mix(in srgb,var(--primary-text-color) 10%,transparent);border-radius:14px;background:color-mix(in srgb,var(--card-background-color,#202629) 92%,var(--primary-text-color));box-shadow:0 8px 20px rgba(0,0,0,.2);--ha-card-background:transparent;--ha-card-box-shadow:none;--ha-card-border-width:0;--ha-card-border-color:transparent;--ha-card-border-radius:9px}
        .room-card:before{content:"";position:absolute;left:6px;top:12px;bottom:12px;width:3px;border-radius:4px;background:var(--room-line);transition:background .2s ease,box-shadow .2s ease}
        .room-card[data-flow="true"]:before{background:linear-gradient(180deg,var(--room-accent),transparent 45%,var(--room-accent));background-size:100% 200%;animation:room-flow 1.4s linear infinite;box-shadow:0 0 9px color-mix(in srgb,var(--room-accent) 65%,transparent)}
        .room-card[data-wait="true"]:before{background:var(--room-accent)}
        .room-head{display:flex;align-items:center;gap:10px;min-width:0;margin-bottom:7px}
        .room-mark{width:32px;height:32px;display:grid;place-items:center;flex:none;border-radius:50%;background:color-mix(in srgb,var(--room-accent) 18%,transparent);color:var(--room-accent)}
        .room-mark ha-icon{--mdc-icon-size:18px}.room-copy{flex:1;min-width:0}.room-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:14px;font-weight:700;line-height:1.3}.room-state{margin-top:2px;color:var(--secondary-text-color);font-size:11px}
        .room-reading{flex:none;color:var(--primary-text-color);font-size:13px;font-weight:650;font-variant-numeric:tabular-nums}
        .thermostat{min-width:0;margin:0 -4px 4px;--ha-card-background:transparent;--ha-card-box-shadow:none;--ha-card-border-width:0;--ha-card-border-radius:9px}
        .controls{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px;align-items:stretch}
        .control{min-width:0;overflow:hidden;border:1px solid color-mix(in srgb,var(--primary-text-color) 7%,transparent);border-radius:10px;background:color-mix(in srgb,var(--primary-background-color,#111) 25%,var(--card-background-color,#202629));padding:2px;--ha-card-background:transparent;--ha-card-box-shadow:none;--ha-card-border-width:0;--ha-card-border-radius:8px}
        .control>*{width:100%;max-width:100%}
        @keyframes room-flow{to{background-position:0 -200%}}
        @media(prefers-reduced-motion:reduce){.room-card:before{animation:none!important}}
      </style>
      <article class="room-card" data-flow="false" data-wait="false">
        <header class="room-head">
          <span class="room-mark"><ha-icon icon="mdi:radiator"></ha-icon></span>
          <div class="room-copy"><div class="room-name">${this._escape(this._config.name || this._config.entity)}</div><div class="room-state"></div></div>
          <span class="room-reading"></span>
        </header>
        <div class="thermostat" data-control="climate"></div>
        <div class="controls">
          <div class="control" data-control="temperature"></div>
          <div class="control" data-control="use_for_boiler"></div>
          <div class="control" data-control="comfort"></div>
          <div class="control" data-control="eco"></div>
        </div>
      </article>`;

    this._controls = [];
    for (const key of ["climate", "temperature", "use_for_boiler", "comfort", "eco"]) {
      const cardConfig = cards[key];
      const host = this.shadowRoot.querySelector(`[data-control="${key}"]`);
      if (!cardConfig || !host) continue;
      const card = this._helpers.createCardElement(cardConfig);
      if (this.hass) card.hass = this.hass;
      host.append(card);
      this._controls.push(card);
    }
    this._update();
  }

  _update() {
    if (!this.shadowRoot || !this.hass || !this._config) return;
    const states = this.hass.states || {};
    const climate = states[this._config.entity];
    const sensor = states[this._config.sensor];
    const boiler = states[this._config.boiler_entity];
    const valveOpen = (this._config.valves || []).some((entity) => {
      const valve = states[entity];
      if (!valve || ["unknown", "unavailable"].includes(valve.state)) return false;
      const position = Number(valve.attributes?.current_position);
      const percent = Number(valve.attributes?.valve_open_percent);
      return ["on", "open", "opening", "heating", "true"].includes(valve.state)
        || Number.isFinite(position) && position > 0
        || Number.isFinite(percent) && percent > 0;
    });
    const wants = climate?.attributes?.hvac_action === "heating" || valveOpen;
    const flow = boiler?.attributes?.hvac_action === "heating" && wants;
    const waiting = !flow && wants;
    const roomCard = this.shadowRoot.querySelector(".room-card");
    if (roomCard) {
      roomCard.dataset.flow = String(flow);
      roomCard.dataset.wait = String(waiting);
    }
    const state = this.shadowRoot.querySelector(".room-state");
    if (state) state.textContent = this._text(flow ? "flowActive" : waiting ? "flowWaiting" : "flowClosed");
    const reading = this.shadowRoot.querySelector(".room-reading");
    if (reading) {
      const unit = sensor?.attributes?.unit_of_measurement || "°C";
      const value = Number(sensor?.state);
      const formatted = sensor && !["unknown", "unavailable"].includes(sensor.state)
        && Number.isFinite(value)
        ? new Intl.NumberFormat(selectedDashboardLocale(this._config, this.hass), {
          minimumFractionDigits: 2,
          maximumFractionDigits: 2,
        }).format(value)
        : "--";
      reading.textContent = formatted === "--" ? "--" : `${formatted} ${unit}`;
    }
  }
}

class AquecimentoNinjasBetaGroup extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._controls = [];
    this._helpers = null;
    this._helpersPromise = null;
  }

  setConfig(config) {
    this._config = config || {};
    this._ensureHelpers();
    this._render();
  }

  set hass(value) {
    this._hass = value;
    for (const control of this._controls) control.hass = value;
  }

  get hass() {
    return this._hass;
  }

  connectedCallback() {
    this._ensureHelpers();
  }

  _escape(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    })[char]);
  }

  _ensureHelpers() {
    if (!this.isConnected || this._helpers || this._helpersPromise || typeof window.loadCardHelpers !== "function") return;
    this._helpersPromise = window.loadCardHelpers().then((helpers) => {
      this._helpers = helpers;
      this._render();
    }).catch(() => {
      this.shadowRoot.innerHTML = "";
    });
  }

  _render() {
    if (!this._helpers || !this._config) return;
    const cards = Array.isArray(this._config.cards) ? this._config.cards : [];
    this.shadowRoot.innerHTML = `
      <style>
        :host{display:block;min-width:0;color:var(--primary-text-color);--group-accent:#e47b4e}
        *{box-sizing:border-box}
        .group-card{min-width:0;overflow:hidden;padding:13px 14px 14px 18px;border:1px solid color-mix(in srgb,var(--primary-text-color) 10%,transparent);border-radius:14px;background:color-mix(in srgb,var(--card-background-color,#202629) 92%,var(--primary-text-color));box-shadow:0 8px 20px rgba(0,0,0,.2);--ha-card-background:transparent;--ha-card-box-shadow:none;--ha-card-border-width:0;--ha-card-border-color:transparent;--ha-card-border-radius:9px}
        .group-head{display:flex;align-items:center;gap:10px;min-width:0;margin-bottom:9px}
        .group-mark{width:32px;height:32px;display:grid;place-items:center;flex:none;border-radius:50%;background:color-mix(in srgb,var(--group-accent) 18%,transparent);color:var(--group-accent)}
        .group-mark ha-icon{--mdc-icon-size:18px}.group-title{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:14px;font-weight:700;line-height:1.3}
        .group-controls{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px;align-items:stretch}
        .control{min-width:0;overflow:hidden;border:1px solid color-mix(in srgb,var(--primary-text-color) 7%,transparent);border-radius:10px;background:color-mix(in srgb,var(--primary-background-color,#111) 25%,var(--card-background-color,#202629));padding:2px;--ha-card-background:transparent;--ha-card-box-shadow:none;--ha-card-border-width:0;--ha-card-border-radius:8px}
        .control.wide{grid-column:1/-1}.control>*{width:100%;max-width:100%}
        @media(max-width:540px){.group-card{padding:11px 10px 12px 14px}}
      </style>
      <article class="group-card">
        <header class="group-head">
          <span class="group-mark"><ha-icon icon="${this._escape(this._config.icon || "mdi:tune-variant")}"></ha-icon></span>
          <div class="group-title">${this._escape(this._config.title)}</div>
        </header>
        <div class="group-controls">${cards.map((card, index) => {
          const wide = card.type === "entities" || card.type === "button" || card.grid_options?.columns === 12;
          return `<div class="control${wide ? " wide" : ""}" data-control="${index}"></div>`;
        }).join("")}</div>
      </article>`;

    this._controls = [];
    cards.forEach((cardConfig, index) => {
      const host = this.shadowRoot.querySelector(`[data-control="${index}"]`);
      if (!host) return;
      const card = this._helpers.createCardElement(cardConfig);
      if (this.hass) card.hass = this.hass;
      host.append(card);
      this._controls.push(card);
    });
  }
}

const COPY = {
  en: {
    loading: "Loading dashboard...",
    unavailable: "This dashboard view is unavailable.",
    controls: "Home controls",
    manual: "Manual",
    scheduleOn: "Schedule enabled",
    scheduleOff: "Schedule disabled",
    scheduleToggleError: "Could not change schedule control",
    boilerHeating: "Heating",
    boilerStandby: "Standby",
    boilerReference: "Temperature read by the boiler",
    boilerTargetDecrease: "Decrease boiler target",
    boilerTargetIncrease: "Increase boiler target",
    boilerTargetError: "Could not update boiler target",
    flowActive: "Flow active",
    flowWaiting: "Waiting for boiler",
    flowClosed: "Circuit closed",
  },
  pt: {
    loading: "A carregar o painel...",
    unavailable: "Esta vista do painel não está disponível.",
    controls: "Controlos da casa",
    manual: "Manual",
    scheduleOn: "Horário ativado",
    scheduleOff: "Horário desativado",
    scheduleToggleError: "Não foi possível alterar o controlo do horário",
    boilerHeating: "A aquecer",
    boilerStandby: "Em espera",
    boilerReference: "Temperatura lida pela caldeira",
    boilerTargetDecrease: "Diminuir temperatura alvo da caldeira",
    boilerTargetIncrease: "Aumentar temperatura alvo da caldeira",
    boilerTargetError: "Não foi possível alterar a temperatura alvo da caldeira",
    flowActive: "Circuito ativo",
    flowWaiting: "A aguardar caldeira",
    flowClosed: "Circuito fechado",
  },
};

class AquecimentoNinjasBetaDashboard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._views = [];
    this._cardElements = [];
    this._helpers = null;
    this._helpersPromise = null;
    this._activePath = "";
    this._error = "";
    this._scheduleEnabled = true;
    this._scheduleStateLoaded = false;
    this._scheduleStatePromise = null;
    this._scheduleToggleBusy = false;
    this._scheduleError = "";
  }

  setConfig(config) {
    this._config = config;
    this._views = Array.isArray(config.views) ? config.views : [];
    this._activePath = this._views[0]?.path || "";
    this._render();
  }

  set hass(value) {
    this._hass = value;
    if (!this._scheduleStateLoaded && !this._scheduleStatePromise) this._loadScheduleState();
    for (const card of this._cardElements) card.hass = value;
    const app = this.shadowRoot.querySelector(".app");
    if (app) app.dataset.dark = Boolean(value.themes?.darkMode);
    if (!this._helpers && !this._helpersPromise && typeof window.loadCardHelpers === "function") {
      this._helpersPromise = window.loadCardHelpers()
        .then((helpers) => {
          this._helpers = helpers;
          this._render();
        })
        .catch(() => {
          this._error = this._text("unavailable");
          this._render();
        });
    }
    if (!app) this._render();
  }

  get hass() {
    return this._hass;
  }

  getCardSize() {
    return 12;
  }

  async _loadScheduleState() {
    this._scheduleStatePromise = this.hass.callWS({ type: "aquecimento_ninjas/schedule/get" });
    try {
      const state = await this._scheduleStatePromise;
      this._scheduleEnabled = state.enabled !== false;
    } catch {
      this._scheduleError = this._text("scheduleToggleError");
    }
    this._scheduleStateLoaded = true;
    this._scheduleStatePromise = null;
    this._render();
  }

  async _toggleSchedule() {
    if (!this.hass.user?.is_admin || this._scheduleToggleBusy || !this._scheduleStateLoaded) return;
    this._scheduleToggleBusy = true;
    this._scheduleError = "";
    this._render();
    try {
      const state = await this.hass.callWS({
        type: "aquecimento_ninjas/schedule/set_enabled",
        enabled: !this._scheduleEnabled,
      });
      this._scheduleEnabled = state.enabled === true;
    } catch (error) {
      this._scheduleError = error.message || this._text("scheduleToggleError");
    }
    this._scheduleToggleBusy = false;
    this._render();
  }

  _text(key) {
    return COPY[selectedDashboardLanguage(this._config, this.hass)][key];
  }

  _render() {
    if (!this.shadowRoot || !this.hass) return;
    const manual = this._activePath === "manual";
    const activeView = this._views.find((view) => view.path === this._activePath);
    const dark = Boolean(this.hass.themes?.darkMode);
    const scheduleView = activeView?.path === "schedule";
    const isAdmin = this.hass.user?.is_admin === true;
    const tabs = this._views.map((view) => `
      <button class="tab" type="button" data-path="${this._escape(view.path)}" aria-current="${view.path === this._activePath}">
        <ha-icon icon="${this._escape(view.icon || "mdi:view-dashboard-outline")}"></ha-icon>
        <span>${this._escape(view.title || view.path)}</span>
      </button>`).join("") + `
      <button class="tab" type="button" data-path="manual" aria-current="${manual}">
        <ha-icon icon="mdi:book-open-variant"></ha-icon>
        <span>${this._text("manual")}</span>
      </button>`;

    this.shadowRoot.innerHTML = `
      <style>
        :host{display:block;min-height:100%;color:var(--primary-text-color);font-family:var(--paper-font-body1_-_font-family,inherit)}
        *{box-sizing:border-box}
        .app{--beta-bg:#e8edf0;--beta-surface:#edf1f3;--beta-ink:#29343a;--beta-muted:#6c7a80;--beta-accent:#178c7d;--beta-warm:#d47b46;--beta-hi:rgba(255,255,255,.92);--beta-lo:rgba(92,109,119,.19);min-height:100vh;padding:clamp(16px,3vw,38px);background-color:var(--beta-bg);background-image:radial-gradient(rgba(99,119,128,.09) .7px,transparent .7px);background-size:18px 18px;color:var(--beta-ink)}
        .app[data-dark="true"]{--beta-bg:#202629;--beta-surface:#252d31;--beta-ink:#e7edef;--beta-muted:#a5b1b5;--beta-accent:#77d6c3;--beta-warm:#f1a06c;--beta-hi:rgba(255,255,255,.045);--beta-lo:rgba(0,0,0,.4)}
        .frame{max-width:1600px;margin:0 auto}
        .nav{display:flex;gap:10px;overflow-x:auto;padding:8px 5px 16px;scrollbar-width:thin}
        .tab{display:flex;align-items:center;justify-content:center;gap:9px;min-height:46px;padding:0 16px;border:0;border-radius:15px;background:var(--beta-surface);box-shadow:6px 6px 13px var(--beta-lo),-6px -6px 13px var(--beta-hi);color:var(--beta-muted);font:inherit;font-size:13px;font-weight:600;white-space:nowrap;cursor:pointer;transition:box-shadow .16s ease,color .16s ease,transform .16s ease}
        .tab ha-icon{--mdc-icon-size:19px}.tab:hover{transform:translateY(-1px);color:var(--beta-ink)}
        .tab[aria-current="true"]{color:var(--beta-accent);box-shadow:inset 4px 4px 9px var(--beta-lo),inset -4px -4px 9px var(--beta-hi)}
        .manual-frame{display:block;width:100%;height:calc(100vh - 146px);min-height:480px;border:0;border-radius:12px;background:#fff}
        .view-head{display:flex;align-items:end;gap:12px;margin:10px 0 18px;padding:0 3px}
        .eyebrow{margin-bottom:5px;color:var(--beta-accent);font-size:11px;font-weight:800;text-transform:uppercase}
        h1{margin:0;font-size:30px;line-height:1.15;font-weight:700}
        .view-icon{width:46px;height:46px;display:grid;place-items:center;margin-left:auto;border:0;border-radius:15px;background:var(--beta-surface);box-shadow:6px 6px 13px var(--beta-lo),-6px -6px 13px var(--beta-hi);color:var(--beta-accent)}
        button.view-icon{padding:0;cursor:pointer;transition:box-shadow .16s ease,color .16s ease}button.view-icon[aria-pressed="false"]{color:var(--beta-muted);box-shadow:inset 4px 4px 9px var(--beta-lo),inset -4px -4px 9px var(--beta-hi)}button.view-icon:focus-visible{outline:2px solid var(--beta-accent);outline-offset:3px}button.view-icon:disabled{opacity:.6;cursor:progress}
        .view-icon ha-icon{--mdc-icon-size:24px}
        .view-actions{display:flex;align-items:center;gap:10px;margin-left:auto}.view-actions .view-icon{margin-left:0}.schedule-state{min-width:32px;color:var(--beta-muted);font-size:12px;font-weight:700;text-align:right}.schedule-state[data-enabled="true"]{color:var(--beta-accent)}
        .sections{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:18px;align-items:start}
        .section{grid-column:span 12;min-width:0}
        .cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:16px;align-items:start}
        .card-shell{min-width:0;overflow:hidden;padding:7px;border-radius:18px;background:var(--beta-surface);box-shadow:8px 8px 18px var(--beta-lo),-8px -8px 18px var(--beta-hi);--ha-card-background:transparent;--ha-card-box-shadow:none;--ha-card-border-width:0;--ha-card-border-radius:13px;--ha-card-border-color:transparent}
        .card-shell>*{width:100%;max-width:100%}
        .notice{padding:18px;border-radius:15px;color:var(--beta-muted);text-align:center}
        @media(max-width:700px){.app{padding:13px 11px 22px}.nav{gap:8px;margin:0 -4px;padding-bottom:14px}.tab{min-height:42px;padding:0 12px}.view-head{margin:8px 0 14px}h1{font-size:24px}.sections{gap:12px}.cards{grid-template-columns:1fr;gap:11px}.manual-frame{height:calc(100svh - 120px);min-height:420px}}
        @media(prefers-reduced-motion:reduce){.tab{transition:none}}
      </style>
      <main class="app" data-dark="${dark}"><div class="frame">
        <nav class="nav" aria-label="${this._text("controls")}">${tabs}</nav>
        ${manual ? `<iframe class="manual-frame" title="${this._text("manual")}" src="/aquecimento_ninjas/manual.html?theme=${dark ? "dark" : "light"}"></iframe>` : activeView && this._helpers ? `<div class="view-head"><div><div class="eyebrow">${this._text("controls")}</div><h1>${this._escape(activeView.title || "")}</h1></div>${scheduleView && isAdmin ? `<div class="view-actions"><span class="schedule-state" data-enabled="${this._scheduleEnabled}">${this._scheduleEnabled ? "ON" : "OFF"}</span><button type="button" class="view-icon schedule-toggle" aria-label="${this._text(this._scheduleEnabled ? "scheduleOn" : "scheduleOff")}" title="${this._text(this._scheduleEnabled ? "scheduleOn" : "scheduleOff")}" aria-pressed="${this._scheduleEnabled}" ${!this._scheduleStateLoaded || this._scheduleToggleBusy ? "disabled" : ""}><ha-icon icon="${this._scheduleEnabled ? "mdi:calendar-clock" : "mdi:calendar-remove"}"></ha-icon></button></div>` : `<div class="view-icon"><ha-icon icon="${this._escape(activeView.icon || "mdi:view-dashboard-outline")}"></ha-icon></div>`}</div>${this._scheduleError ? `<div class="schedule-error" role="alert">${this._escape(this._scheduleError)}</div>` : ""}<div class="sections${activeView.path === "charts" ? " charts-view" : ""}" id="sections"></div>` : `<div class="notice">${this._escape(this._error || this._text(activeView ? "loading" : "unavailable"))}</div>`}
      </div></main>`;

    this.shadowRoot.querySelectorAll(".tab").forEach((tab) => tab.addEventListener("click", () => {
      this._activePath = tab.dataset.path;
      this._render();
    }));
    this.shadowRoot.querySelector(".schedule-toggle")?.addEventListener("click", () => void this._toggleSchedule());

    this._cardElements = [];
    if (!activeView || !this._helpers) return;
    const container = this.shadowRoot.querySelector("#sections");
    const sections = activeView.sections || [{ cards: activeView.cards || [] }];
    for (const sectionConfig of sections) {
      const section = document.createElement("section");
      section.className = "section";
      const grid = document.createElement("div");
      grid.className = "cards";
      for (const cardConfig of sectionConfig.cards || []) {
        try {
          const effectiveConfig = scheduleView && cardConfig.type === "custom:aquecimento-ninjas-schedule-card"
            ? { ...cardConfig, hide_schedule_toggle: true }
            : cardConfig;
          const card = this._helpers.createCardElement(effectiveConfig);
          card.hass = this.hass;
          if (["custom:aquecimento-ninjas-beta-heating", "custom:aquecimento-ninjas-beta-room", "custom:aquecimento-ninjas-beta-group"].includes(cardConfig.type)) {
            if (activeView.path === "charts" && cardConfig.type === "custom:aquecimento-ninjas-beta-group") {
              card.style.gridColumn = "1 / -1";
            }
            grid.append(card);
          } else {
            const shell = document.createElement("div");
            shell.className = "card-shell";
            if (activeView.path === "charts" && ["heading", "custom:mushroom-chips-card"].includes(cardConfig.type)) {
              shell.style.gridColumn = "1 / -1";
            }
            shell.append(card);
            grid.append(shell);
          }
          this._cardElements.push(card);
        } catch {
          continue;
        }
      }
      section.append(grid);
      container.append(section);
    }
  }

  _escape(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    })[char]);
  }
}

class AquecimentoNinjasBetaHeating extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._controls = [];
    this._helpersPromise = null;
  }

  setConfig(config) {
    this._config = config || {};
    this._ensureHelpers();
    this._render();
  }

  set hass(value) {
    this._hass = value;
    for (const control of this._controls) control.hass = value;
    this._update();
  }

  get hass() {
    return this._hass;
  }

  getCardSize() {
    return Math.max(6, (this._config?.rooms?.length || 0) * 3);
  }

  connectedCallback() {
    this._ensureHelpers();
  }

  _language() {
    return selectedDashboardLanguage(this._config, this.hass);
  }

  _text(key) {
    return COPY[this._language()][key];
  }

  _escape(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    })[char]);
  }

  _ensureHelpers() {
    if (!this.isConnected || this._helpers || this._helpersPromise || typeof window.loadCardHelpers !== "function") return;
    this._helpersPromise = window.loadCardHelpers().then((helpers) => {
      this._helpers = helpers;
      this._render();
    }).catch(() => {
      this.shadowRoot.innerHTML = "";
    });
  }

  _render() {
    if (!this._helpers || !this._config) return;
    const boiler = this._config.boiler || {};
    const rooms = Array.isArray(this._config.rooms) ? this._config.rooms : [];
    const displayOnly = this._config.display_only === true;
    const roomMarkup = rooms.map((room, index) => `
      <article class="room" data-room="${index}" data-flow="false" data-wait="false">
        <div class="room-copy"><span class="room-name">${this._escape(room.name || room.entity)}</span><span class="room-state"></span></div>
        <div class="room-control" data-control="room-${index}"></div>
      </article>`).join("");
    const circuitMarkup = rooms.map((room, index) => `
      <div class="circuit" data-circuit="${index}" data-flow="false" data-wait="false">
        <span class="circuit-pipe" aria-hidden="true"></span>
        <span class="circuit-name"><span class="circuit-room">${this._escape(room.name || room.entity)}</span><span class="circuit-reading"></span></span>
        <span class="circuit-state"></span>
      </div>`).join("");

    this.shadowRoot.innerHTML = `
      <style>
        :host{display:block;min-width:0;color:var(--primary-text-color);--heat-hot:#dd7448;--heat-cool:#178c7d;--heat-line:#aab8b9}
        *{box-sizing:border-box}
        .system{display:grid;grid-template-columns:minmax(245px,.8fr) minmax(0,1.35fr);gap:14px;align-items:start}
        .system.overview{display:block}
        .boiler,.rooms{min-width:0;border:1px solid color-mix(in srgb,var(--primary-text-color) 8%,transparent);border-radius:14px;background:color-mix(in srgb,var(--card-background-color,#fff) 78%,var(--primary-background-color,#f5f6f6));padding:16px}
        .boiler[data-heating="true"]{border-color:color-mix(in srgb,var(--heat-hot) 52%,transparent)}
        .boiler-head{display:flex;align-items:center;justify-content:space-between;gap:12px}.title{font-size:16px;font-weight:700}.boiler-state{font-size:12px;color:var(--secondary-text-color)}
        .boiler-scene{display:grid;grid-template-columns:104px minmax(0,1fr);align-items:center;gap:12px;margin:12px 0}
        .boiler-visual{display:flex;min-width:0;flex-direction:column;align-items:center}
        .boiler-art{display:block;width:104px;height:118px;color:var(--heat-line);overflow:visible}
        .boiler-target-controls{display:flex;align-items:center;justify-content:center;gap:5px;margin-top:3px}
        .boiler-target{min-width:38px;color:var(--primary-text-color);font-size:13px;font-weight:700;font-variant-numeric:tabular-nums;line-height:1.2;text-align:center}
        .boiler-target-button{width:26px;height:26px;display:grid;place-items:center;padding:0;border:1px solid color-mix(in srgb,var(--primary-text-color) 14%,transparent);border-radius:7px;background:var(--card-background-color,#fff);color:var(--primary-text-color);font:inherit;font-size:18px;line-height:1;cursor:pointer}
        .boiler-target-button:hover:not(:disabled){color:var(--heat-hot);border-color:var(--heat-hot)}.boiler-target-button:disabled{opacity:.4;cursor:not-allowed}.boiler-target-button:focus-visible{outline:2px solid var(--heat-hot);outline-offset:2px}
        .boiler-art .flame{fill:transparent;stroke:currentColor;transform-box:fill-box;transform-origin:50% 100%}
        .boiler[data-heating="true"] .boiler-art .flame{fill:var(--heat-hot);stroke:var(--heat-hot);filter:drop-shadow(0 0 5px var(--heat-hot));animation:flame .8s ease-in-out infinite alternate}
        .boiler-art .flow{stroke-dasharray:4 7;opacity:.34}
        .boiler[data-heating="true"] .boiler-art .flow{stroke:var(--heat-hot);opacity:1;animation:current .9s linear infinite}
        .boiler-art .pump{transform-box:fill-box;transform-origin:center}
        .boiler[data-heating="true"] .boiler-art .pump{animation:spin 1.5s linear infinite}
        .circuits{display:grid;gap:7px;min-width:0}.circuit{display:grid;grid-template-columns:38px minmax(0,1fr) auto;align-items:center;gap:8px;min-height:27px;font-size:12px}
        .circuit-pipe{height:3px;border-radius:4px;background:var(--heat-line);opacity:.5;position:relative;overflow:hidden}
        .circuit[data-flow="true"] .circuit-pipe{background:color-mix(in srgb,var(--heat-hot) 30%,var(--heat-line));opacity:1}
        .circuit[data-flow="true"] .circuit-pipe:after{content:"";position:absolute;inset:0;background:linear-gradient(90deg,transparent,var(--heat-hot),transparent);animation:current 1.1s linear infinite}
        .circuit[data-wait="true"] .circuit-pipe{background:var(--heat-hot);opacity:.7}
        .circuit-name{display:grid;grid-template-columns:5.5em minmax(0,1fr);align-items:baseline;justify-content:start;column-gap:.6em;min-width:0;overflow:hidden;white-space:nowrap}.circuit-room{min-width:0;overflow:hidden;text-overflow:ellipsis;font-weight:700}.circuit-reading{min-width:0;overflow:hidden;text-overflow:ellipsis;color:var(--secondary-text-color);font-size:10px;font-variant-numeric:tabular-nums;text-align:left}.circuit-state{color:var(--secondary-text-color);font-size:10px;text-align:right}
        .boiler-reference{padding-top:6px;border-top:1px solid color-mix(in srgb,var(--primary-text-color) 10%,transparent);color:var(--secondary-text-color);font-size:11px;line-height:1.4}
        .boiler-control{margin-top:12px}.boiler-control.hidden{display:none}.room-list{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
        .room{position:relative;min-width:0;overflow:hidden;border:1px solid color-mix(in srgb,var(--primary-text-color) 9%,transparent);border-radius:12px;background:var(--card-background-color,#fff);padding:11px 10px 10px 17px}
        .room:before{content:"";position:absolute;left:6px;top:12px;bottom:12px;width:3px;border-radius:4px;background:color-mix(in srgb,var(--primary-text-color) 22%,transparent)}
        .room[data-flow="true"]:before{background:linear-gradient(180deg,var(--heat-hot),transparent 45%,var(--heat-hot));background-size:100% 200%;animation:pipe 1.35s linear infinite;box-shadow:0 0 8px color-mix(in srgb,var(--heat-hot) 65%,transparent)}
        .room[data-wait="true"]:before{background:var(--heat-hot)}
        .room-copy{display:flex;align-items:baseline;justify-content:space-between;gap:8px;margin-bottom:5px}.room-name{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:13px;font-weight:700}.room-state{flex:none;color:var(--secondary-text-color);font-size:10px}
        .room-control{--ha-card-background:transparent;--ha-card-box-shadow:none;--ha-card-border-width:0;--ha-card-border-radius:8px}.room-control>*{width:100%;max-width:100%}
        .empty{color:var(--secondary-text-color);font-size:13px;padding:12px 2px}
        @keyframes flame{to{transform:scale(1.12,.86)}}@keyframes current{to{stroke-dashoffset:-22}}@keyframes pipe{to{background-position:0 -200%}}@keyframes spin{to{transform:rotate(360deg)}}
        @media(max-width:850px){.system{grid-template-columns:1fr}.boiler-scene{grid-template-columns:100px minmax(0,1fr)}}
        @media(max-width:540px){.room-list{grid-template-columns:1fr}.boiler,.rooms{padding:12px}.boiler-scene{grid-template-columns:82px minmax(0,1fr);gap:8px}.boiler-art{width:82px;height:105px}.circuit{grid-template-columns:28px minmax(0,1fr);grid-template-rows:auto auto;row-gap:2px}.circuit-pipe{grid-column:1;grid-row:1}.circuit-name{grid-column:2;grid-row:1}.circuit-state{grid-column:2;grid-row:2;justify-self:start;text-align:left}}
        @media(prefers-reduced-motion:reduce){.boiler-art .flame,.boiler-art .flow,.boiler-art .pump,.circuit[data-flow="true"] .circuit-pipe:after,.room[data-flow="true"]:before{animation:none!important}.boiler-art .flow{stroke-dashoffset:0}}
      </style>
      <div class="system ${displayOnly ? "overview" : ""}">
        <article class="boiler" data-heating="false">
          <div class="boiler-head"><span class="title">${this._escape(boiler.name || this._text("controls"))}</span><span class="boiler-state"></span></div>
          <div class="boiler-scene">
            <div class="boiler-visual">
              <svg class="boiler-art" viewBox="0 0 120 150" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <path d="M38 8h44a9 9 0 0 1 9 9v82H29V17a9 9 0 0 1 9-9Z"/><path d="M39 20h42v12H39zM43 40h34v42H43z"/>
                <circle cx="48" cy="26" r="2"/><path d="M54 26h20" opacity=".55"/><path class="flame" d="M60 75c-8-4-8-13-1-22 1 6 5 7 4 12 3-2 4-5 4-7 6 7 5 14-1 17-2 1-4 1-6 0Z"/>
                <path d="M38 100v22h19m25-22v22H63"/><path class="flow" d="M38 106v16h19m25-16v16H63"/><circle class="pump" cx="60" cy="122" r="8"/><path class="pump" d="M60 116v12m-6-6h12"/>
                <path d="M40 104h40M47 140h26" opacity=".6"/>
              </svg>
              <div class="boiler-target-controls">
                <button type="button" class="boiler-target-button" data-target-step="-1" aria-label="${this._text("boilerTargetDecrease")}">−</button>
                <div class="boiler-target" aria-live="polite"></div>
                <button type="button" class="boiler-target-button" data-target-step="1" aria-label="${this._text("boilerTargetIncrease")}">+</button>
              </div>
            </div>
            <div class="circuits">${circuitMarkup || `<div class="empty">${this._text("flowClosed")}</div>`}<div class="boiler-reference"></div></div>
          </div>
          <div class="boiler-control ${displayOnly ? "hidden" : ""}" data-control="boiler"></div>
        </article>
        ${displayOnly ? "" : `<section class="rooms"><div class="room-list">${roomMarkup || `<div class="empty">${this._text("flowClosed")}</div>`}</div></section>`}
      </div>`;

    this._controls = [];
    this._boilerTargetPending = false;
    this.shadowRoot.querySelectorAll("[data-target-step]").forEach((button) => {
      button.addEventListener("click", () => {
        void this._adjustBoilerTarget(Number(button.dataset.targetStep));
      });
    });
    const createControl = (host, entity, name) => {
      if (!entity || !host) return;
      const card = this._helpers.createCardElement({ type: "thermostat", entity, name });
      card.hass = this.hass;
      host.append(card);
      this._controls.push(card);
    };
    if (!displayOnly) {
      createControl(this.shadowRoot.querySelector('[data-control="boiler"]'), boiler.entity, boiler.name);
      rooms.forEach((room, index) => {
        createControl(this.shadowRoot.querySelector(`[data-control="room-${index}"]`), room.entity, room.name);
      });
    }
    this._update();
  }

  async _adjustBoilerTarget(direction) {
    if (this._boilerTargetPending || !Number.isFinite(direction) || !this.hass) return;
    const boiler = this._config.boiler || {};
    const boilerState = this.hass.states?.[boiler.entity];
    const attributes = boilerState?.attributes || {};
    const current = Number(attributes.temperature);
    if (!boiler.entity || attributes.temperature == null || !Number.isFinite(current)) return;

    const rawStep = Number(attributes.target_temp_step);
    const step = Number.isFinite(rawStep) && rawStep > 0 ? rawStep : 0.1;
    const rawMin = Number(attributes.min_temp);
    const rawMax = Number(attributes.max_temp);
    const minimum = Number.isFinite(rawMin) ? rawMin : 5;
    const maximum = Number.isFinite(rawMax) ? rawMax : 30;
    const precision = Math.min(3, (String(step).split(".")[1] || "").length);
    const target = Math.min(maximum, Math.max(minimum, Number((current + direction * step).toFixed(precision))));
    if (target === current) return;

    this._boilerTargetPending = true;
    const controls = this.shadowRoot.querySelector(".boiler-target-controls");
    controls?.removeAttribute("title");
    this._update();
    try {
      await this.hass.callService("climate", "set_temperature", {
        entity_id: boiler.entity,
        temperature: target,
      });
    } catch (error) {
      if (controls) controls.title = error.message || this._text("boilerTargetError");
    } finally {
      this._boilerTargetPending = false;
      this._update();
    }
  }

  _update() {
    if (!this.shadowRoot || !this.hass || !this._config) return;
    const states = this.hass.states || {};
    const boiler = this._config.boiler || {};
    const boilerState = states[boiler.entity];
    const heating = boilerState?.attributes?.hvac_action === "heating";
    const boilerElement = this.shadowRoot.querySelector(".boiler");
    if (boilerElement) {
      boilerElement.dataset.heating = String(heating);
      const status = boilerElement.querySelector(".boiler-state");
      status.textContent = !boilerState || ["unknown", "unavailable"].includes(boilerState.state)
        ? this._text("flowClosed")
        : this._text(heating ? "boilerHeating" : "boilerStandby");
      const target = boilerElement.querySelector(".boiler-target");
      if (target) {
        const setpoint = boilerState?.attributes?.temperature;
        const value = Number(setpoint);
        target.textContent = setpoint != null && Number.isFinite(value)
          ? new Intl.NumberFormat(selectedDashboardLocale(this._config, this.hass), {
            minimumFractionDigits: 1,
            maximumFractionDigits: 1,
          }).format(value)
          : "--";
      }
      const targetButtons = boilerElement.querySelectorAll("[data-target-step]");
      const hasTarget = boilerState?.attributes?.temperature != null
        && Number.isFinite(Number(boilerState.attributes.temperature));
      const targetValue = Number(boilerState?.attributes?.temperature);
      const rawStep = Number(boilerState?.attributes?.target_temp_step);
      const targetStep = Number.isFinite(rawStep) && rawStep > 0 ? rawStep : 0.1;
      const rawMinimum = Number(boilerState?.attributes?.min_temp);
      const rawMaximum = Number(boilerState?.attributes?.max_temp);
      const minimum = Number.isFinite(rawMinimum) ? rawMinimum : 5;
      const maximum = Number.isFinite(rawMaximum) ? rawMaximum : 30;
      targetButtons.forEach((button) => {
        const direction = Number(button.dataset.targetStep);
        button.disabled = !hasTarget || this._boilerTargetPending
          || direction < 0 && targetValue <= minimum
          || direction > 0 && targetValue >= maximum
          || !boiler.entity;
      });
    }
    const reference = states[boiler.reference_entity];
    const referenceReading = this.shadowRoot.querySelector(".boiler-reference");
    if (referenceReading) {
      const value = reference && !["unknown", "unavailable"].includes(reference.state)
        ? reference.state
        : "--";
      const unit = reference?.attributes?.unit_of_measurement || "°C";
      const configuredRooms = Array.isArray(this._config.rooms) ? this._config.rooms : [];
      const selectedRoomNames = configuredRooms
        .filter((room) => states[room.use_for_boiler]?.state === "on")
        .map((room) => room.name)
        .filter(Boolean);
      const referenceRooms = reference?.attributes?.rooms;
      const selectedRooms = selectedRoomNames.length
        ? selectedRoomNames.join(", ")
        : Array.isArray(referenceRooms)
          ? referenceRooms.filter(Boolean).join(", ")
          : typeof referenceRooms === "string" ? referenceRooms : "";
      referenceReading.textContent = `${this._text("boilerReference")}: ${value} ${unit}${selectedRooms ? ` - ${selectedRooms}` : ""}`;
    }
    const rooms = Array.isArray(this._config.rooms) ? this._config.rooms : [];
    rooms.forEach((room, index) => {
      const climate = states[room.entity];
      const sensor = states[room.sensor];
      const valveOpen = (room.valves || []).some((entity) => {
        const valve = states[entity];
        if (!valve || ["unknown", "unavailable"].includes(valve.state)) return false;
        const position = Number(valve.attributes?.current_position);
        const percent = Number(valve.attributes?.valve_open_percent);
        return ["on", "open", "opening", "heating", "true"].includes(valve.state)
          || Number.isFinite(position) && position > 0
          || Number.isFinite(percent) && percent > 0;
      });
      const wants = climate?.attributes?.hvac_action === "heating" || valveOpen;
      const flow = heating && wants;
      const waiting = !flow && wants;
      const roomElement = this.shadowRoot.querySelector(`.room[data-room="${index}"]`);
      const circuit = this.shadowRoot.querySelector(`.circuit[data-circuit="${index}"]`);
      for (const element of [roomElement, circuit]) {
        if (!element) continue;
        element.dataset.flow = String(flow);
        element.dataset.wait = String(waiting);
      }
      if (roomElement) {
        roomElement.querySelector(".room-state").textContent = this._text(
          flow ? "flowActive" : waiting ? "flowWaiting" : "flowClosed",
        );
      }
      if (circuit) {
        circuit.querySelector(".circuit-state").textContent = this._text(
          flow ? "flowActive" : waiting ? "flowWaiting" : "flowClosed",
        );
        const reading = circuit.querySelector(".circuit-reading");
        if (reading) {
          const value = Number(sensor?.state);
          const formatted = Number.isFinite(value)
            ? new Intl.NumberFormat(selectedDashboardLocale(this._config, this.hass), {
              minimumFractionDigits: 2,
              maximumFractionDigits: 2,
            }).format(value)
            : "--";
          const unit = sensor?.attributes?.unit_of_measurement || "°C";
          const target = Number(climate?.attributes?.temperature);
          const targetText = wants && Number.isFinite(target)
            ? ` → ${new Intl.NumberFormat(selectedDashboardLocale(this._config, this.hass), {
              maximumFractionDigits: 1,
            }).format(target)} ${climate.attributes.unit_of_measurement || unit}`
            : "";
          reading.textContent = `Temp: ${formatted} ${unit}${targetText}`;
        }
      }
    });
  }
}

if (!customElements.get("aquecimento-ninjas-beta-heating")) {
  customElements.define("aquecimento-ninjas-beta-heating", AquecimentoNinjasBetaHeating);
}

if (!customElements.get("aquecimento-ninjas-beta-room")) {
  customElements.define("aquecimento-ninjas-beta-room", AquecimentoNinjasBetaRoom);
}

if (!customElements.get("aquecimento-ninjas-beta-group")) {
  customElements.define("aquecimento-ninjas-beta-group", AquecimentoNinjasBetaGroup);
}

customElements.define("aquecimento-ninjas-beta-dashboard", AquecimentoNinjasBetaDashboard);