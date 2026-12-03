const DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];
const DAY_MINUTES = 1440;
const LABELS = {
  en: {
    heading: "Weekly schedule", scheduleOn: "Schedule: On", scheduleOff: "Schedule: Off", scheduleToggleError: "Could not change schedule control", select: "Select a schedule", name: "Schedule name", newName: "New schedule name", create: "Create", to: "to",
    saving: "Saving…", saved: "Saved", yaml: "This YAML schedule is read-only. Create or select a Home Assistant storage schedule to edit it here.",
    admin: "Only administrators can edit Home Assistant schedules.", noSelected: "No schedule helper selected. Select one above or create a new schedule.",
    noBlocks: "No time blocks", add: "+ Add time", remove: "Remove time block", end: "End",
    delete: "Delete schedule", confirmDelete: 'Delete schedule "{name}"?', deleteError: "Could not delete schedule",
    createName: "Enter a schedule name", entityReady: "Schedule helper was created but its entity is not ready yet", entityMissing: "Schedule entity is not registered yet",
    loadError: "Could not load schedules", selectError: "Could not select schedule", createError: "Could not create schedule",
    saveError: "Could not save schedule", noGap: "This day has no free 15-minute interval",
    endAfterStart: "End time must be after start time", overlap: "Schedule blocks cannot overlap",
  },
  pt: {
    heading: "Horário semanal", scheduleOn: "Horário: Ligado", scheduleOff: "Horário: Desligado", scheduleToggleError: "Não foi possível alterar o controlo do horário", select: "Selecionar horário", name: "Nome do horário", newName: "Nome do novo horário", create: "Criar", to: "a",
    saving: "A guardar…", saved: "Guardado", yaml: "Este horário YAML é só de leitura. Cria ou seleciona um horário de armazenamento do Home Assistant para o editar aqui.",
    admin: "Só administradores podem editar horários do Home Assistant.", noSelected: "Nenhum horário selecionado. Seleciona um acima ou cria um novo.",
    noBlocks: "Sem blocos horários", add: "+ Adicionar hora", remove: "Remover bloco horário", end: "Fim",
    delete: "Apagar horário", confirmDelete: 'Apagar o horário "{name}"?', deleteError: "Não foi possível apagar o horário",
    createName: "Introduz um nome para o horário", entityReady: "O helper foi criado, mas a entidade ainda não está disponível", entityMissing: "A entidade do horário ainda não está registada",
    loadError: "Não foi possível carregar os horários", selectError: "Não foi possível selecionar o horário", createError: "Não foi possível criar o horário",
    saveError: "Não foi possível guardar o horário", noGap: "Este dia não tem um intervalo livre de 15 minutos",
    endAfterStart: "A hora de fim tem de ser posterior à hora de início", overlap: "Os blocos horários não podem sobrepor-se",
  },
};

class AquecimentoNinjasScheduleCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._loaded = false;
    this._saving = false;
    this._saveAgain = false;
    this._saveTimer = null;
    this._revision = 0;
    this._savedRevision = 0;
    this._savePromise = null;
    this._item = null;
    this._selectedEntity = "";
    this._scheduleEnabled = true;
    this._scheduleToggleBusy = false;
    this._readOnlyWeek = null;
    this._items = [];
    this._entityIds = new Map();
  }

  set hass(value) {
    const previousLanguage = this._hass?.language;
    const previousAdmin = this._hass?.user?.is_admin;
    this._hass = value;
    if (!this._loaded && value) void this._load();
    else if (previousLanguage !== value.language || previousAdmin !== value.user?.is_admin) this._render();
  }

  get hass() {
    return this._hass;
  }

  setConfig(config) {
    this._config = config;
  }

  getCardSize() {
    return 8;
  }

  _language() {
    const selected = this._config?.language;
    return selected === "pt" || selected === "en"
      ? selected
      : (this.hass?.language || "en").toLowerCase().startsWith("pt") ? "pt" : "en";
  }

  _locale() {
    return this._language() === "pt" ? "pt-PT" : "en";
  }

  _text(key) {
    return LABELS[this._language()][key];
  }

  async _load() {
    this._loaded = true;
    this._render();
    try {
      const [items, registry, selected] = await Promise.all([
        this.hass.callWS({ type: "schedule/list" }),
        this.hass.callWS({ type: "config/entity_registry/list" }),
        this.hass.callWS({ type: "aquecimento_ninjas/schedule/get" }),
      ]);
      this._items = items;
      this._entityIds = new Map(
        registry.filter((entry) => entry.platform === "schedule")
          .map((entry) => [entry.unique_id, entry.entity_id]),
      );
      this._selectedEntity = selected.entity_id || "";
      this._scheduleEnabled = selected.enabled !== false;
      this._item = items.find((item) => this._entityIds.get(item.id) === this._selectedEntity) || null;
      if (!this._item && this._selectedEntity.startsWith("schedule.")) {
        const result = await this.hass.callWS({
          type: "call_service",
          domain: "schedule",
          service: "get_schedule",
          target: { entity_id: this._selectedEntity },
          return_response: true,
        });
        this._readOnlyWeek = result.response?.[this._selectedEntity] || null;
      }
    } catch (error) {
      this._error = error.message || this._text("loadError");
    }
    this._render();
  }

  async _select(item, persist = true) {
    if (persist && !(await this._flush())) return;
    this._item = item;
    this._readOnlyWeek = null;
    this._error = "";
    this._render();
    if (persist) {
      try {
        const entityId = this._entityIds.get(item.id);
        if (!entityId) throw new Error(this._text("entityMissing"));
        await this.hass.callWS({
          type: "aquecimento_ninjas/schedule/select",
          entity_id: entityId,
        });
        this._selectedEntity = entityId;
      } catch (error) {
        this._error = error.message || this._text("selectError");
        this._render();
      }
    }
  }

  async _create() {
    const name = this.shadowRoot.querySelector("#new-name").value.trim();
    if (!name) {
      this._error = this._text("createName");
      this._render();
      return;
    }
    const week = Object.fromEntries(DAYS.map((day) => [day, []]));
    try {
      const item = await this.hass.callWS({
        type: "schedule/create",
        name,
        icon: "mdi:calendar-clock",
        ...week,
      });
      this._items.push(item);
      let entityId;
      for (let attempt = 0; attempt < 10 && !entityId; attempt += 1) {
        const registry = await this.hass.callWS({ type: "config/entity_registry/list" });
        entityId = registry.find((entry) => entry.platform === "schedule" && entry.unique_id === item.id)?.entity_id;
        if (!entityId) await new Promise((resolve) => setTimeout(resolve, 300));
      }
      if (!entityId) throw new Error(this._text("entityReady"));
      this._entityIds.set(item.id, entityId);
      await this._select(item);
    } catch (error) {
      this._error = error.message || this._text("createError");
      this._render();
    }
  }

  async _delete() {
    const item = this._item;
    if (!item || !this.hass.user?.is_admin) return;
    const confirmation = this._text("confirmDelete").replace("{name}", item.name);
    if (!window.confirm(confirmation) || !(await this._flush())) return;

    const entityId = this._entityIds.get(item.id);
    const isSelected = entityId && this._selectedEntity === entityId;
    const nextItem = this._items.find((candidate) => candidate.id !== item.id && this._entityIds.has(candidate.id)) || null;
    const nextEntity = nextItem ? this._entityIds.get(nextItem.id) : "";
    this._error = "";
    try {
      if (isSelected) {
        await this.hass.callWS({
          type: "aquecimento_ninjas/schedule/select",
          entity_id: nextEntity,
        });
        this._selectedEntity = nextEntity;
        this._item = nextItem;
        this._readOnlyWeek = null;
      }
      await this.hass.callWS({ type: "schedule/delete", schedule_id: item.id });
      this._items = this._items.filter((candidate) => candidate.id !== item.id);
      this._entityIds.delete(item.id);
      this._item = isSelected
        ? nextItem
        : this._items.find((candidate) => this._entityIds.get(candidate.id) === this._selectedEntity) || null;
      this._readOnlyWeek = null;
      this._revision = this._savedRevision;
    } catch (error) {
      this._error = error.message || this._text("deleteError");
    }
    this._render();
  }

  _week() {
    const source = this._item || this._readOnlyWeek;
    return Object.fromEntries(DAYS.map((day) => [
      day,
      (Array.isArray(source?.[day]) ? source[day] : []).map((range) => ({
        from: range.from,
        to: range.to,
        ...(range.data ? { data: { ...range.data } } : {}),
      })).sort((a, b) => this._minutes(a.from) - this._minutes(b.from)),
    ]));
  }

  _minutes(value) {
    const [hour = 0, minute = 0, second = 0] = String(value || "00:00").split(":").map(Number);
    const seconds = hour * 3600 + minute * 60 + second;
    if (seconds >= DAY_MINUTES * 60 - 1) return DAY_MINUTES;
    return Math.max(0, Math.min(DAY_MINUTES, Math.round(seconds / 60)));
  }

  _time(minutes) {
    const hour = Math.floor(minutes / 60);
    const minute = minutes % 60;
    return `${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}:00`;
  }

  _suggest(blocks) {
    if (!blocks.length) return { from: this._time(480), to: this._time(600) };
    let cursor = 0;
    for (const block of blocks) {
      const start = this._minutes(block.from);
      const end = this._minutes(block.to);
      if (start - cursor >= 15) return { from: this._time(cursor), to: this._time(Math.min(start, cursor + 120)) };
      cursor = Math.max(cursor, end);
    }
    return DAY_MINUTES - cursor >= 15
      ? { from: this._time(cursor), to: this._time(Math.min(DAY_MINUTES, cursor + 120)) }
      : null;
  }

  _scheduleSave() {
    clearTimeout(this._saveTimer);
    this._revision += 1;
    this._saveTimer = setTimeout(() => {
      this._saveTimer = null;
      void this._save();
    }, 500);
  }

  async _flush() {
    clearTimeout(this._saveTimer);
    this._saveTimer = null;
    while (true) {
      if (this._saving) {
        try {
          await this._savePromise;
        } catch {
          // _save records the error and releases the in-flight state.
        }
        continue;
      }
      if (!this._item || (this._revision === this._savedRevision && !this._saveAgain)) return true;
      if (this._error && this._revision !== this._savedRevision) return false;
      this._saveAgain = false;
      if (!(await this._save())) return false;
    }
  }

  async _save() {
    if (!this._item) return true;
    if (this._saving) {
      this._saveAgain = true;
      return false;
    }
    if (this._revision === this._savedRevision) return true;
    this._saving = true;
    const revision = this._revision;
    const draft = this._item;
    this._error = "";
    this._render();
    try {
      const request = this.hass.callWS({
        type: "schedule/update",
        schedule_id: draft.id,
        name: draft.name,
        ...(draft.icon ? { icon: draft.icon } : {}),
        ...Object.fromEntries(DAYS.map((day) => [day, draft[day] || []])),
      });
      this._savePromise = request;
      const result = await request;
      this._items = this._items.map((item) => item.id === result.id ? result : item);
      this._savedRevision = revision;
      if (this._revision === revision) this._item = result;
      else this._saveAgain = true;
      this._savedAt = new Date();
      return true;
    } catch (error) {
      this._error = error.message || this._text("saveError");
      return false;
    } finally {
      this._saving = false;
      this._savePromise = null;
      this._render();
      if (this._saveAgain) {
        this._saveAgain = false;
        void this._save();
      }
    }
  }

  _changeBlock(day, index, field, value) {
    const week = this._week();
    const block = week[day][index];
    if (!block) return;
    block[field] = value.length === 5 ? `${value}:00` : value;
    if (this._minutes(block.from) >= this._minutes(block.to)) {
      this._error = this._text("endAfterStart");
      this._render();
      return;
    }
    const sorted = week[day].sort((a, b) => this._minutes(a.from) - this._minutes(b.from));
    if (sorted.some((entry, i) => i > 0 && this._minutes(sorted[i - 1].to) > this._minutes(entry.from))) {
      this._error = this._text("overlap");
      this._render();
      return;
    }
    this._item = { ...this._item, ...week };
    this._error = "";
    this._scheduleSave();
    this._render();
  }

  _render() {
    if (!this.shadowRoot || !this.hass) return;
    const isAdmin = this.hass.user?.is_admin === true;
    const showScheduleToggle = this._config?.hide_schedule_toggle !== true;
    const week = this._week();
    const days = new Intl.DateTimeFormat(this._locale(), { weekday: "long", timeZone: "UTC" });
    const dayNames = DAYS.map((_, index) => days.format(new Date(Date.UTC(2024, 0, 1 + index))));
    const options = this._items.map((item) => {
      const selected = item.id === this._item?.id ? "selected" : "";
      return `<option value="${this._escape(item.id)}" ${selected}>${this._escape(item.name)}</option>`;
    }).join("");
    const content = (this._item || this._readOnlyWeek) ? DAYS.map((day, dayIndex) => {
      const blocks = week[day];
      const timeline = blocks.map((block, index) => {
        const start = this._minutes(block.from);
        const end = this._minutes(block.to);
        return `<button type="button" class="block" style="left:${start / DAY_MINUTES * 100}%;width:${(end - start) / DAY_MINUTES * 100}%" data-day="${day}" data-index="${index}" aria-label="${this._escape(dayNames[DAYS.indexOf(day)])} ${this._escape(block.from.slice(0, 5))} to ${this._escape(block.to.slice(0, 5))}" title="${this._escape(block.from.slice(0, 5))}–${this._escape(block.to.slice(0, 5))}" ${isAdmin && this._item ? "" : "disabled"}><span class="edge start" data-edge="start" aria-hidden="true"></span><span class="edge end" data-edge="end" aria-hidden="true"></span></button>`;
      }).join("");
      const fields = blocks.map((block, index) => `<div class="block-fields">
        <label><span>${this._escape(block.from.slice(0, 5))}</span><input type="time" value="${this._escape(block.from.slice(0, 5))}" data-day="${day}" data-index="${index}" data-field="from" ${isAdmin && this._item ? "" : "disabled"}></label>
        <span class="dash">${this._text("to")}</span>
        <label><span class="sr-only">${this._text("end")}</span><input type="time" value="${this._escape(block.to.slice(0, 5))}" data-day="${day}" data-index="${index}" data-field="to" ${isAdmin && this._item ? "" : "disabled"}></label>
        ${isAdmin && this._item ? `<button class="icon-button remove" data-action="remove" data-day="${day}" data-index="${index}" aria-label="${this._text("remove")}" title="${this._text("remove")}">×</button>` : ""}
      </div>`).join("");
      return `<section class="day-row">
        <div class="day-name">${this._escape(dayNames[dayIndex])}</div>
        <div class="track" data-day="${day}"><span class="gridline" style="left:25%"></span><span class="gridline" style="left:50%"></span><span class="gridline" style="left:75%"></span>${timeline}</div>
        <div class="block-list">${fields || `<span class="empty">${this._text("noBlocks")}</span>`}${isAdmin && this._item ? `<button class="add-button" data-action="add" data-day="${day}">${this._text("add")}</button>` : ""}</div>
      </section>`;
    }).join("") : "";
    this.shadowRoot.innerHTML = `<style>
      :host{display:block;color:var(--primary-text-color);font:inherit;--line:var(--divider-color,#d8dadd);--surface:var(--card-background-color,#fff);--fill:var(--secondary-background-color,#f3f5f6);--accent:var(--primary-color,#168c82)}
      .schedule-toggle{min-height:38px;border:1px solid var(--accent);border-radius:5px;background:${this._scheduleEnabled ? "var(--accent)" : "transparent"};color:${this._scheduleEnabled ? "#fff" : "var(--accent)"};padding:6px 10px;font-weight:600}.schedule-toggle:disabled{opacity:.6;cursor:progress}.schedule-state{color:var(--secondary-text-color);font-size:13px}
      *{box-sizing:border-box}.panel{padding:18px 20px;background:var(--surface);border:1px solid var(--line);border-radius:8px}.head{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:16px}.heading{font-size:18px;font-weight:600;flex:1;min-width:170px}.controls{display:flex;align-items:center;gap:8px;flex-wrap:wrap}select,input,button{font:inherit;color:inherit}select,input{min-height:38px;border:1px solid var(--line);border-radius:5px;background:var(--surface);padding:6px 9px}button{cursor:pointer}.create{display:flex;gap:6px}.primary,.add-button{border:1px solid var(--accent);border-radius:5px;background:var(--accent);color:#fff;padding:8px 12px}.add-button{background:transparent;color:var(--accent);padding:5px 9px;font-size:13px}.axis,.day-row{display:grid;grid-template-columns:116px minmax(180px,1fr);column-gap:12px}.axis{margin:0 36px 8px 0;color:var(--secondary-text-color);font-size:12px}.axis-scale{display:flex;justify-content:space-between}.day-row{padding:12px 0;border-top:1px solid var(--line);align-items:center;row-gap:8px}.day-name{text-transform:capitalize;font-weight:500}.track{height:34px;position:relative;border-radius:4px;background:var(--fill);overflow:hidden;background-image:repeating-linear-gradient(to right,transparent 0 calc(12.5% - 1px),var(--line) calc(12.5% - 1px) 12.5%)}.gridline{position:absolute;top:0;bottom:0;border-left:1px solid var(--line)}.block{position:absolute;top:4px;bottom:4px;min-width:3px;border:1px solid color-mix(in srgb,var(--accent) 70%,transparent);border-radius:4px;background:color-mix(in srgb,var(--accent) 32%,var(--surface))}.block-list{grid-column:2;display:flex;align-items:center;gap:7px;flex-wrap:wrap}.block-fields{display:flex;align-items:center;gap:5px;background:var(--fill);padding:4px;border-radius:5px}.block-fields label{position:relative}.block-fields label span:not(.sr-only){display:none}.block-fields input{width:112px;min-height:32px;padding:4px 6px;font-size:13px}.dash,.empty,.status{font-size:13px;color:var(--secondary-text-color)}.icon-button{width:30px;height:30px;border:0;border-radius:4px;background:transparent;font-size:20px}.icon-button:hover{background:var(--line)}.remove{color:var(--error-color,#b3261e)}.notice{margin:8px 0;color:var(--error-color,#b3261e);font-size:14px}.status{margin-left:auto}.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
      .block{touch-action:none;cursor:grab}.block:focus-visible{outline:2px solid var(--primary-color);outline-offset:1px;z-index:2}.block .edge{position:absolute;top:0;bottom:0;width:9px;cursor:ew-resize}.block .edge.start{left:0}.block .edge.end{right:0}.block.preview{pointer-events:none;opacity:.65}
      @media(max-width:620px){.panel{padding:14px 12px}.axis,.day-row{grid-template-columns:1fr;gap:7px}.axis{margin:4px 0 6px 0}.day-row{padding:10px 0}.day-name{font-size:14px}.track{height:30px}.block-list{grid-column:1}.block-fields{flex:1}.block-fields input{width:100%;min-width:0}.block-fields label{flex:1}.head{align-items:flex-start}.heading{flex-basis:100%}.controls{width:100%}.controls select{flex:1;min-width:120px}.create{width:100%}.create input{flex:1;min-width:0}}
    </style>
    <div class="panel">
      <div class="head"><div class="heading">${this._text("heading")}</div>
        <div class="controls">${showScheduleToggle ? isAdmin ? `<button type="button" class="schedule-toggle" data-action="toggle-schedule" aria-pressed="${this._scheduleEnabled}" ${this._scheduleToggleBusy ? "disabled" : ""}>${this._text(this._scheduleEnabled ? "scheduleOn" : "scheduleOff")}</button>` : `<span class="schedule-state">${this._text(this._scheduleEnabled ? "scheduleOn" : "scheduleOff")}</span>` : ""}
          ${this._items.length ? `<select id="schedule-select" aria-label="${this._text("select")}"><option value="">${this._text("select")}</option>${options}</select>` : ""}
          ${this._item && isAdmin ? `<input class="schedule-name" id="schedule-name" value="${this._escape(this._item.name)}" aria-label="${this._text("name")}">` : ""}
          ${isAdmin ? `<div class="create"><input id="new-name" placeholder="${this._text("newName")}" aria-label="${this._text("newName")}"><button type="button" class="primary" data-action="create">${this._text("create")}</button></div>` : ""}
          ${this._item && isAdmin ? `<button type="button" class="primary" data-action="delete" style="border-color:var(--error-color,#c62828);background:transparent;color:var(--error-color,#c62828)">${this._text("delete")}</button>` : ""}
        </div>
        <span class="status">${this._saving ? this._text("saving") : this._savedAt ? this._text("saved") : ""}</span>
      </div>
      ${this._error ? `<div class="notice" role="alert">${this._escape(this._error)}</div>` : ""}
      ${this._readOnlyWeek ? `<p class="notice">${this._text("yaml")}</p>` : ""}
      ${!isAdmin ? `<p class="notice">${this._text("admin")}</p>` : ""}
      ${(this._item || this._readOnlyWeek) ? `<div class="axis"><span></span><div class="axis-scale"><span>00:00</span><span>06:00</span><span>12:00</span><span>18:00</span><span>24:00</span></div></div>${content}` : `<p class="empty">${this._text("noSelected")}</p>`}
    </div>`;
    this.shadowRoot.querySelector("#schedule-select")?.addEventListener("change", (event) => {
      const item = this._items.find((entry) => entry.id === event.target.value);
      if (item) void this._select(item);
    });
    this.shadowRoot.querySelector("#schedule-name")?.addEventListener("change", (event) => {
      const name = event.currentTarget.value.trim();
      if (!name) {
        this._error = this._text("createName");
        this._render();
        return;
      }
      this._item = { ...this._item, name };
      this._scheduleSave();
      this._render();
    });
    this.shadowRoot.querySelectorAll("[data-action]").forEach((button) => button.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      this._onAction(event.currentTarget);
    }));
    this.shadowRoot.querySelectorAll("input[data-field]").forEach((input) => input.addEventListener("change", (event) => {
      const target = event.currentTarget;
      this._changeBlock(target.dataset.day, Number(target.dataset.index), target.dataset.field, target.value);
    }));
    this.shadowRoot.querySelectorAll(".track").forEach((track) => {
      track.addEventListener("pointerdown", (event) => this._onPointerDown(event));
      track.addEventListener("pointermove", (event) => this._onPointerMove(event));
      track.addEventListener("pointerup", (event) => this._onPointerUp(event));
      track.addEventListener("pointercancel", () => this._cancelPointer());
    });
    this.shadowRoot.querySelectorAll(".block").forEach((block) => {
      block.addEventListener("keydown", (event) => this._onBlockKey(event));
    });
  }

  _minuteAt(track, clientX) {
    const rect = track.getBoundingClientRect();
    const raw = Math.max(0, Math.min(DAY_MINUTES, ((clientX - rect.left) / Math.max(1, rect.width)) * DAY_MINUTES));
    return Math.max(0, Math.min(DAY_MINUTES, Math.round(raw / 15) * 15));
  }

  _onPointerDown(event) {
    if (!this._item || this.hass.user?.is_admin !== true || event.button !== 0 || this._drag) return;
    const track = event.currentTarget;
    const day = track.closest(".day-row").querySelector(".track").dataset.day;
    const blockElement = event.target.closest(".block");
    const index = blockElement ? Number(blockElement.dataset.index) : -1;
    const mode = blockElement ? (event.target.dataset.edge || "move") : "create";
    const week = this._week();
    const block = week[day][index];
    const originMinute = this._minuteAt(track, event.clientX);
    const otherBlocks = week[day].filter((_, blockIndex) => blockIndex !== index);
    const previousEnd = Math.max(0, ...otherBlocks.filter((entry) => this._minutes(entry.to) <= (block ? this._minutes(block.from) : originMinute)).map((entry) => this._minutes(entry.to)));
    const nextStart = Math.min(DAY_MINUTES, ...otherBlocks.filter((entry) => this._minutes(entry.from) >= (block ? this._minutes(block.to) : originMinute)).map((entry) => this._minutes(entry.from)));
    if (mode === "create" && nextStart - previousEnd < 15) return;
    this._drag = {
      day,
      index,
      mode,
      track,
      pointerId: event.pointerId,
      originX: event.clientX,
      moved: false,
      originMinute,
      originalStart: block ? this._minutes(block.from) : 0,
      originalEnd: block ? this._minutes(block.to) : 0,
      previousEnd,
      nextStart,
      target: blockElement,
      previewElement: null,
      preview: null,
    };
    track.setPointerCapture(event.pointerId);
    event.preventDefault();
  }

  _onPointerMove(event) {
    const drag = this._drag;
    if (!drag || drag.pointerId !== event.pointerId) return;
    if (!drag.moved && Math.abs(event.clientX - drag.originX) < 4) return;
    drag.moved = true;
    const minute = this._minuteAt(drag.track, event.clientX);
    let start;
    let end;
    if (drag.mode === "create") {
      start = Math.max(drag.previousEnd, Math.min(drag.originMinute, minute));
      end = Math.min(drag.nextStart, Math.max(drag.originMinute, minute));
      if (end - start < 15) {
        if (minute >= drag.originMinute) end = Math.min(drag.nextStart, start + 15);
        else start = Math.max(drag.previousEnd, end - 15);
      }
    } else if (drag.mode === "move") {
      const length = drag.originalEnd - drag.originalStart;
      start = Math.max(drag.previousEnd, Math.min(drag.nextStart - length, drag.originalStart + minute - drag.originMinute));
      end = start + length;
    } else if (drag.mode === "start") {
      start = Math.max(drag.previousEnd, Math.min(minute, drag.originalEnd - 15));
      end = drag.originalEnd;
    } else {
      start = drag.originalStart;
      end = Math.min(drag.nextStart, Math.max(minute, drag.originalStart + 15));
    }
    drag.preview = { start, end };
    if (drag.mode === "create" && !drag.previewElement) {
      drag.previewElement = document.createElement("button");
      drag.previewElement.type = "button";
      drag.previewElement.className = "block preview";
      drag.track.append(drag.previewElement);
    }
    const element = drag.previewElement || drag.target;
    if (element && drag.preview) {
      element.style.left = `${start / DAY_MINUTES * 100}%`;
      element.style.width = `${(end - start) / DAY_MINUTES * 100}%`;
    }
    event.preventDefault();
  }

  _onPointerUp(event) {
    const drag = this._drag;
    if (!drag || drag.pointerId !== event.pointerId) return;
    this._drag = null;
    if (!drag.moved) return;
    if (!drag.preview || drag.preview.end - drag.preview.start < 15) {
      drag.previewElement?.remove();
      return;
    }
    const week = this._week();
    const range = { from: this._time(drag.preview.start), to: this._time(drag.preview.end) };
    if (drag.mode === "create") week[drag.day].push(range);
    else week[drag.day][drag.index] = { ...week[drag.day][drag.index], ...range };
    week[drag.day].sort((a, b) => this._minutes(a.from) - this._minutes(b.from));
    this._item = { ...this._item, ...week };
    this._error = "";
    this._scheduleSave();
    this._render();
  }

  _cancelPointer() {
    this._drag?.previewElement?.remove();
    this._drag = null;
  }

  _onBlockKey(event) {
    const blockElement = event.currentTarget;
    const day = blockElement.dataset.day;
    const index = Number(blockElement.dataset.index);
    if (event.key === "Delete" || event.key === "Backspace") {
      event.preventDefault();
      this._onAction({ dataset: { action: "remove", day, index: String(index) } });
      return;
    }
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    const week = this._week();
    const block = week[day][index];
    if (!block) return;
    const delta = event.key === "ArrowRight" ? 15 : -15;
    if (event.shiftKey) {
      const next = week[day][index + 1] ? this._minutes(week[day][index + 1].from) : DAY_MINUTES;
      const end = Math.min(next, Math.max(this._minutes(block.from) + 15, this._minutes(block.to) + delta));
      block.to = this._time(end);
    } else {
      const length = this._minutes(block.to) - this._minutes(block.from);
      const previous = index > 0 ? this._minutes(week[day][index - 1].to) : 0;
      const next = week[day][index + 1] ? this._minutes(week[day][index + 1].from) : DAY_MINUTES;
      const start = Math.max(previous, Math.min(next - length, this._minutes(block.from) + delta));
      block.from = this._time(start);
      block.to = this._time(start + length);
    }
    this._item = { ...this._item, ...week };
    this._scheduleSave();
    this._render();
  }

  _onAction(button) {
    const { action, day, index } = button.dataset;
    if (action === "toggle-schedule") return void this._toggleSchedule();
    if (action === "create") return void this._create();
    if (action === "delete") return void this._delete();
    const week = this._week();
    if (action === "remove") week[day].splice(Number(index), 1);
    if (action === "add") {
      const block = this._suggest(week[day]);
      if (!block) {
        this._error = this._text("noGap");
        this._render();
        return;
      }
      week[day].push(block);
    }
    this._item = { ...this._item, ...week };
    this._error = "";
    this._scheduleSave();
    this._render();
  }

  async _toggleSchedule() {
    if (!this.hass.user?.is_admin || this._scheduleToggleBusy) return;
    this._scheduleToggleBusy = true;
    this._render();
    try {
      const result = await this.hass.callWS({
        type: "aquecimento_ninjas/schedule/set_enabled",
        enabled: !this._scheduleEnabled,
      });
      this._scheduleEnabled = result.enabled === true;
      this._error = "";
    } catch (error) {
      this._error = error.message || this._text("scheduleToggleError");
    }
    this._scheduleToggleBusy = false;
    this._render();
  }

  _escape(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
  }
}

customElements.define("aquecimento-ninjas-schedule-card", AquecimentoNinjasScheduleCard);
