/* Adjustable Sofa 0.12.8. No libraries or extracted companion-app code. */
(() => {
  class HoldGesture {
    constructor(request, options = {}) {
      this.request = request;
      this.onChange = options.onChange || (() => {});
      this.onError = options.onError || (() => {});
      this.setInterval = options.setInterval || ((fn, ms) => globalThis.setInterval(fn, ms));
      this.clearInterval = options.clearInterval || ((id) => globalThis.clearInterval(id));
      this.active = null;
    }
    async begin(section, direction) {
      if (this.active) return false;
      const intent = { token: null, ended: false, timer: null, sequence: 0, renewing: false };
      this.active = intent;
      this.onChange();
      try {
        const result = await this.request("prepare", { section, direction });
        intent.token = result.token;
        if (this.active !== intent || intent.ended) {
          await this._release(intent);
          return false;
        }
        await this.request("start", { token: intent.token });
        if (this.active !== intent || intent.ended) {
          await this._release(intent);
          return false;
        }
        intent.timer = this.setInterval(() => this._renew(intent), 250);
        this._renew(intent);
        return true;
      } catch (error) {
        if (!intent.ended) this.onError(error);
        if (this.active === intent) await this.end();
        return false;
      }
    }
    async _renew(intent) {
      if (this.active !== intent || intent.ended || intent.renewing) return;
      intent.renewing = true;
      try {
        await this.request("renew", { token: intent.token, sequence: ++intent.sequence });
      } catch (error) {
        if (this.active === intent && !intent.ended) {
          this.onError(error);
          await this.end();
        }
      } finally {
        intent.renewing = false;
      }
    }
    async _release(intent) {
      if (intent.token) {
        try { await this.request("release", { token: intent.token }); }
        catch (_) { /* Server lease and connection-close cleanup remain authoritative. */ }
      }
    }
    async end() {
      const intent = this.active;
      if (!intent) return;
      this.active = null;
      intent.ended = true;
      if (intent.timer !== null) this.clearInterval(intent.timer);
      this.onChange();
      await this._release(intent);
    }
  }
  globalThis.AdjustableSofaHoldGesture = HoldGesture;

  class CalibrationGuide {
    constructor(request, options = {}) {
      this.request = request;
      this.onChange = options.onChange || (() => {});
      this.onError = options.onError || (() => {});
      this.setInterval = options.setInterval || ((fn, ms) => globalThis.setInterval(fn, ms));
      this.clearInterval = options.clearInterval || ((id) => globalThis.clearInterval(id));
      this.active = null;
      this.lastStatus = null;
    }
    _accept(intent, result) {
      if (this.active !== intent) return;
      if (!intent.status || result.revision >= intent.status.revision) intent.status = result;
      this.onChange();
    }
    async begin(section) {
      if (this.active) return;
      const intent = { section, token: null, status: null, pending: true, sequence: 0, timer: null, renewing: false, finishing: false };
      this.active = intent; this.lastStatus = null; this.onChange();
      try {
        const result = await this.request("begin", { section });
        intent.token = result.token;
        if (this.active !== intent) { await this._release(intent); return; }
        this._accept(intent, result);
        intent.timer = this.setInterval(() => this._renew(intent), 250);
        void this._renew(intent);
      } catch (error) {
        if (this.active === intent) { this.onError(error); await this.cancel(); }
      } finally {
        intent.pending = false; this.onChange();
      }
    }
    async _renew(intent) {
      if (this.active !== intent || intent.renewing || intent.finishing) return;
      intent.renewing = true;
      try {
        this._accept(intent, await this.request("renew", { token: intent.token, sequence: ++intent.sequence }));
      } catch (error) {
        if (this.active === intent && !intent.finishing) { this.onError(error); await this.cancel(); }
      } finally { intent.renewing = false; }
    }
    async action(action) {
      const intent = this.active;
      if (!intent?.status || intent.pending) return;
      intent.pending = true;
      if (action === "save") {
        intent.finishing = true;
        if (intent.timer !== null) this.clearInterval(intent.timer);
        intent.timer = null;
      }
      this.onChange();
      try {
        const result = await this.request(action, { token: intent.token, phase: intent.status.stage });
        if (this.active !== intent) return;
        if (action === "save") {
          this.lastStatus = result; this.active = null;
        } else this._accept(intent, result);
      } catch (error) {
        if (this.active === intent) { this.onError(error); await this.cancel(); }
      } finally { intent.pending = false; this.onChange(); }
    }
    async _release(intent) {
      if (!intent.token) return;
      try { await this.request("cancel", { token: intent.token }); }
      catch (_) { /* The server lease and connection-close handler remain authoritative. */ }
    }
    async cancel() {
      const intent = this.active;
      this.active = null;
      this.lastStatus = intent?.status?.mode === "one_touch"
        ? { ...intent.status, stage: "cancelled", revision: intent.status.revision + 1, can_reach: false } : null;
      if (intent?.timer !== null && intent?.timer !== undefined) this.clearInterval(intent.timer);
      this.onChange();
      if (intent) await this._release(intent);
    }
  }
  globalThis.AdjustableSofaCalibrationGuide = CalibrationGuide;

  class SofaCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this._config = {};
      this._registry = null;
      this._resolving = false;
      this._rowsCount = -1;
      this._layoutKey = "";
      this._selected = new Set();
      this._pending = false;
      this._stopping = false;
      this._error = "";
      this._gesture = new HoldGesture((action, data) => this._holdRequest(action, data), {
        onChange: () => this._update(),
        onError: (error) => { this._error = error.message || String(error); this._update(); },
      });
      this._guide = new CalibrationGuide((action, data) => this._calibrationRequest(action, data), {
        onChange: () => this._update(),
        onError: (error) => { this._error = error.message || String(error); this._update(); },
      });
      this._end = () => {
        this._pointerId = null;
        this._key = null;
        void this._gesture.end();
        if (this._guide.active) void this._guide.cancel();
      };
      this._pointerEnd = (event) => {
        if (event.pointerId === this._pointerId) this._end();
      };
      this._keyEnd = (event) => {
        if (event.key === this._key) this._end();
        if (event.key === "Escape") this._end();
      };
      this._hidden = () => { if (document.hidden) this._end(); };
      this.shadowRoot.innerHTML = [
        "<style>",
        ":host{display:block;color:var(--primary-text-color);font-family:var(--ha-font-family-body,var(--primary-font-family,inherit))}ha-card{display:block;padding:16px}",
        "h2{font:inherit;font-size:18px;font-weight:500;margin:0 0 8px}",
        ".tools{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}.tools button{font-size:14px}",
        "button,select{border:1px solid var(--outline-color,var(--divider-color));border-radius:var(--ha-border-radius-md,8px);",
        "background:var(--input-fill-color,var(--secondary-background-color));color:var(--primary-text-color);padding:8px 10px;font:inherit}",
        "button{cursor:pointer;min-height:44px}button:disabled,select:disabled{opacity:.45;cursor:default}",
        ".seats{display:flex;gap:6px;flex-wrap:wrap;border:0;padding:0;margin:8px 0}.seats legend{padding:0;margin-bottom:4px;font-size:14px}.seats label{display:flex;align-items:center;gap:6px;min-height:44px;padding:0 8px;border:1px solid var(--divider-color);border-radius:8px;cursor:pointer}.seats input{width:18px;height:18px;accent-color:var(--primary-color)}",
        ".position-seat{border-top:1px solid var(--divider-color);margin-top:8px;padding-top:8px}.position-seat h3{font:inherit;font-size:14px;font-weight:500;margin:0}.position-heading{display:flex;justify-content:space-between;align-items:baseline;gap:8px}.position-heading p{margin:0;color:var(--secondary-text-color);font-size:13px}.position-seat input[type=range]{width:100%;min-height:36px;accent-color:var(--primary-color)}",
        ".calibration{display:flex;flex-wrap:wrap;gap:8px;align-items:end;margin:8px 0}.calibration label{font-size:13px;display:grid;gap:4px}.calibration input{width:100px;padding:8px;font:inherit;color:var(--primary-text-color);background:var(--input-fill-color,var(--secondary-background-color));border:1px solid var(--divider-color);border-radius:6px}",
        ".settings{border-top:1px solid var(--divider-color);margin-top:8px}.settings summary{cursor:pointer;min-height:44px;align-content:center;font-size:14px}.settings summary span{color:var(--secondary-text-color)}.settings details{padding-left:8px}.mode{display:flex;align-items:center;gap:8px;font-size:14px;padding-bottom:8px}",
        "#favorites-input{width:200px;max-width:100%;box-sizing:border-box}",
        ".selection-tools{display:flex;gap:8px}.selection-tools button{font-size:13px;min-height:36px;padding:4px 10px}",
        ".row{display:grid;grid-template-columns:1fr 1fr;gap:8px;align-items:center;margin:8px 0}.row>span{display:none}",
        ".row button{touch-action:none;user-select:none;-webkit-user-select:none;-webkit-touch-callout:none}",
        ".row button:active,.row button.held{background:var(--primary-color);color:var(--text-primary-color)}",
        "button.stop{color:var(--error-color)}p{margin:6px 0;font-size:13px;line-height:1.4;color:var(--secondary-text-color)}p:empty{display:none}",
        ".error{color:var(--error-color)}#selection{font-size:12px}",
        "@media(max-width:360px){ha-card{padding:12px}.position-heading{flex-wrap:wrap;gap:2px}.row{gap:5px}}",
        "</style><ha-card><h2>Adjustable Sofa</h2>",
        "<div class='tools'><button id='enable'>Connect</button><button id='stop' class='stop'>Stop</button></div>",
        "<fieldset class='seats'><legend>Choose seats</legend><div id='seats' class='seats'></div></fieldset>",
        "<div class='selection-tools'><button id='all-seats'>All seats</button><button id='clear-seats'>Clear</button></div>",
        "<p id='selection' role='status' aria-live='polite'></p><div id='rows'></div><p id='help'></p>",
        "<div id='calibration-guide' class='position-seat'><h3 id='guide-title'></h3><p id='guide-instructions'></p><p id='guide-status' role='status' aria-live='polite'></p><div class='tools'><button id='guide-next'></button><button id='guide-closed'>Already fully closed</button><button id='guide-cancel'>Cancel calibration</button></div></div><div id='positions'></div>",
        "<details id='mode-settings' class='settings'><summary>Operation mode <span id='mode-summary'></span></summary><div class='mode'><label for='mode'>Mode</label>",
        "<select id='mode' aria-label='Operation mode'><option value=''>Connect to read mode</option>",
        "<option value='jog'>Jog</option><option value='one_touch'>One-touch</option></select></div></details>",
        "<details id='calibration-settings' class='settings'><summary>Calibration &amp; position setup</summary><div id='calibration-forms'></div><div class='tools'><button id='confirm-positions'>Confirm estimates unchanged</button><button id='invalidate-positions'>Remote / app used</button></div><p id='position-help'>Positions use travel-time estimates and assume saved positions stay unchanged while disconnected. Native covers connect automatically when needed. A full native cover Open/Close run restores an estimated 100%/0%; intermediate targets need a known estimate. Extra time applies only to full 0%/100% runs, not calibration or intermediate targets. Sliders remain Jog-only. One-touch endpoint taps only record time; cancelling does not stop travel.</p></details><details id='mapping-settings' class='settings'><summary>Seat mapping</summary><p>Assign each section once using your preferred physical seat labels. Stop the sofa and Disconnect before saving. Labels and covers update together; calibration stays with its original section.</p><div id='mapping-form' class='calibration'></div><button id='mapping-save'>Save seat mapping</button><p id='mapping-status' role='status' aria-live='polite'></p></details><details id='favorites-settings' class='settings'><summary>Favorite positions</summary><p>Preset positions shown on the covers' more-info dialogs and on the Quick controls card. Enter 1 to 6 whole percentages from 0 to 100, separated by commas.</p><div class='calibration'><label><span>Positions (%)</span><input id='favorites-input' type='text' inputmode='numeric' autocomplete='off' placeholder='0, 25, 75, 100' aria-label='Favorite positions in percent, separated by commas'></label><button id='favorites-save'>Save favorites</button></div><p id='favorites-status' role='status' aria-live='polite'></p></details><p id='error' class='error' role='status' aria-live='polite'></p>",
        "</ha-card>",
      ].join("");
      this.shadowRoot.getElementById("mode-settings").open = false;
      this.shadowRoot.getElementById("calibration-settings").open = false;
      this.shadowRoot.getElementById("mapping-settings").open = false;
      this.shadowRoot.getElementById("favorites-settings").open = false;
      this.shadowRoot.getElementById("favorites-save").onclick = () => this._saveFavorites();
      this.shadowRoot.getElementById("favorites-input").oninput = () => {
        this._favoritesDirty = true;
        this._favoritesMessage = "";
        this._updateFavorites();
      };
      this.shadowRoot.getElementById("mapping-save").onclick = () => this._saveMapping();
      this.shadowRoot.getElementById("all-seats").onclick = () => {
        if (this._selectionBusy()) return;
        this._selected = new Set(Array.from({ length: this._rowsCount }, (_, i) => String(i + 1)));
        this._update();
      };
      this.shadowRoot.getElementById("clear-seats").onclick = () => {
        if (this._selectionBusy()) return;
        this._selected.clear();
        this._update();
      };
      this.shadowRoot.getElementById("guide-next").onclick = () => {
        const phase = this._guide.active?.status?.stage;
        if (["ready_home", "ready_open", "ready_close"].includes(phase)) return this._guide.action("start");
        if (["homing", "opening", "closing"].includes(phase)) return this._guide.action("reached");
        if (phase === "review") return this._guide.action("save");
      };
      this.shadowRoot.getElementById("guide-closed").onclick = () => this._guide.action("confirm_closed");
      this.shadowRoot.getElementById("guide-cancel").onclick = () => this._guide.cancel();
      this.shadowRoot.getElementById("enable").onclick = () => this._toggleControls();
      this.shadowRoot.getElementById("stop").onclick = () => this._stopMotion();
      this.shadowRoot.getElementById("confirm-positions").onclick = () => this._perform("confirm_positions", {});
      this.shadowRoot.getElementById("invalidate-positions").onclick = () => this._perform("invalidate_positions", {});
      this.shadowRoot.getElementById("mode").onchange = (event) => {
        if (event.target.value) void this._perform("set_operation_mode", { mode: event.target.value });
      };
    }
    static getConfigElement() { return document.createElement("adjustable-sofa-card-editor"); }
    static getStubConfig() { return { device_id: "", name: "Adjustable Sofa" }; }
    getCardSize() { return 5 + (this._config.show_positions === false ? 0 : Math.max(0, this._rowsCount)); }
    getGridOptions() { return { columns: 12, rows: "auto" }; }
    setConfig(config) {
      this._end();
      this._config = { ...config };
      this._registry = null;
      this._motionEntity = null;
      this._modeEntity = null;
      this._rowsCount = -1;
      this._layoutKey = "";
      this._selected = new Set();
      this._favoritesDirty = false;
      this._favoritesKey = null;
      this._favoritesMessage = "";
      this._update();
      void this._resolveEntities();
    }
    set hass(hass) {
      if (this._hass && this._hass.connection !== hass.connection) this._end();
      this._hass = hass;
      if (hass.connected === false || hass.connection?.connected === false) this._end();
      this._findEntities();
      this._update();
      void this._resolveEntities();
    }
    connectedCallback() {
      window.addEventListener("pointerup", this._pointerEnd);
      window.addEventListener("pointercancel", this._pointerEnd);
      window.addEventListener("keyup", this._keyEnd);
      window.addEventListener("blur", this._end);
      window.addEventListener("pagehide", this._end);
      window.addEventListener("offline", this._end);
      document.addEventListener("visibilitychange", this._hidden);
    }
    disconnectedCallback() {
      this._end();
      window.removeEventListener("pointerup", this._pointerEnd);
      window.removeEventListener("pointercancel", this._pointerEnd);
      window.removeEventListener("keyup", this._keyEnd);
      window.removeEventListener("blur", this._end);
      window.removeEventListener("pagehide", this._end);
      window.removeEventListener("offline", this._end);
      document.removeEventListener("visibilitychange", this._hidden);
    }
    async _resolveEntities() {
      if (!this._hass || !this._config.device_id || this._registry || this._resolving) return;
      this._resolving = true;
      const device = this._config.device_id;
      try {
        const entries = await this._hass.callWS({ type: "adjustable_sofa/hold", device_id: device, action: "info" });
        if (this._config.device_id !== device) return;
        this._registry = entries;
        this._findEntities();
      } catch (error) {
        this._error = error.message || "Could not load the sofa. Check the selected device.";
      } finally {
        this._resolving = false;
        this._update();
        if (this._config.device_id !== device) void this._resolveEntities();
      }
    }
    _findEntities() {
      if (!this._registry || !this._hass) return;
      this._motionEntity = this._registry.motion_entity;
      this._modeEntity = this._registry.mode_entity;
    }
    _state() { return this._hass?.states[this._motionEntity]; }
    _mode() { return this._state()?.attributes.operation_mode; }
    _ready() {
      return this._state()?.state === "on" && ["jog", "one_touch"].includes(this._mode());
    }
    _selection() { return [...this._selected].sort(); }
    _selectionBusy() {
      return this._stopping || this._pending || !!this._gesture.active || !!this._guide.active || !!this._state()?.attributes.calibration_active || !!this._state()?.attributes.hold_active || !!this._state()?.attributes.motion_busy;
    }
    _canMove() { return this._ready() && this._selected.size > 0 && !this._selectionBusy(); }
    _seatLayout(count) {
      const layout = this._state()?.attributes.seat_layout;
      const expected = Array.from({ length: count }, (_, i) => String(i + 1));
      if (Array.isArray(layout) && layout.length === count &&
          layout.every((seat) => seat && typeof seat.section === "string" &&
            expected.includes(seat.section) && typeof seat.name === "string" && seat.name.trim()) &&
          new Set(layout.map((seat) => seat.section)).size === count) {
        return layout.map((seat) => ({ section: seat.section, name: seat.name }));
      }
      return expected.map((section) => ({ section, name: "Seat " + section }));
    }
    _buildRows(count) {
      const layout = this._seatLayout(count);
      const key = JSON.stringify(layout);
      if (key === this._layoutKey) return;
      this._layoutKey = key;
      const changedMapping = count === this._rowsCount;
      this._layout = layout;
      this._end();
      this._rowsCount = count;
      this._selected = changedMapping ? new Set() : new Set(this._selection().filter((seat) => Number(seat) <= count));
      const seats = this.shadowRoot.getElementById("seats");
      seats.replaceChildren();
      this._buildMapping(layout);
      this._seatInputs = [];
      for (const { section: seat, name } of layout) {
        const label = document.createElement("label");
        const input = document.createElement("input");
        input.type = "checkbox";
        input.setAttribute("aria-label", name);
        input.title = "Section " + seat;
        input.onchange = () => {
          if (!this._selectionBusy()) {
            if (input.checked) this._selected.add(seat);
            else this._selected.delete(seat);
          }
          this._update();
        };
        const text = document.createElement("span");
        text.textContent = name;
        label.append(input, text);
        seats.append(label);
        this._seatInputs.push({ seat, input, text });
      }
      const rows = this.shadowRoot.getElementById("rows");
      rows.replaceChildren();
      if (!count) { this._buildPositions([]); return; }
      const row = document.createElement("div");
      row.className = "row";
      const label = document.createElement("span");
      label.textContent = "Selected seats";
      row.append(label);
      for (const direction of ["extend", "retract"]) {
        const button = document.createElement("button");
        button.textContent = direction === "extend" ? "Extend" : "Retract";
        button.setAttribute("aria-label", direction === "extend" ? "Extend selected seats" : "Retract selected seats");
        button.oncontextmenu = (event) => event.preventDefault();
        button.onpointerdown = (event) => {
          if (this._mode() !== "jog") return;
          if (!this._canMove() || event.button !== 0 || event.isPrimary === false) return;
          event.preventDefault();
          this._pointerId = event.pointerId;
          this._heldButton = button;
          button.setPointerCapture(event.pointerId);
          this._error = "";
          void this._gesture.begin(this._selection(), direction);
        };
        button.onlostpointercapture = this._pointerEnd;
        button.onkeydown = (event) => {
          if (![" ", "Enter"].includes(event.key)) return;
          if (event.repeat) { event.preventDefault(); return; }
          if (this._mode() !== "jog") return;
          event.preventDefault();
          if (!this._canMove()) return;
          this._key = event.key;
          this._heldButton = button;
          void this._gesture.begin(this._selection(), direction);
        };
        button.onkeyup = (event) => {
          if (this._mode() === "jog" && [" ", "Enter"].includes(event.key)) event.preventDefault();
          this._keyEnd(event);
        };
        button.onclick = () => {
          if (this._mode() === "one_touch" && this._canMove()) {
            void this._perform("press", { section: this._selection(), direction });
          }
        };
        row.append(button);
      }
      rows.append(row);
      this._buildPositions(layout);
    }
    _buildMapping(layout) {
      const positions = {
        1: [["single", "Seat"]],
        2: [["left", "Left"], ["right", "Right"]],
        3: [["left", "Left"], ["middle", "Middle"], ["right", "Right"]],
        4: [["left", "Left"], ["middle_left", "Middle left"], ["middle_right", "Middle right"], ["right", "Right"]],
      }[layout.length] || [];
      const form = this.shadowRoot.getElementById("mapping-form"); form.replaceChildren();
      this._mappingRows = [];
      for (const [key, name] of positions) {
        const label = document.createElement("label"), text = document.createElement("span"), select = document.createElement("select");
        text.textContent = name;
        select.setAttribute("aria-label", name + " controller section");
        for (const [value, caption] of [["", "Choose section"], ...layout.map((_, i) => [String(i + 1), "Section " + (i + 1)])]) {
          const option = document.createElement("option"); option.value = value; option.textContent = caption; select.append(option);
        }
        select.value = layout.find(seat => seat.name === name)?.section || "";
        select.onchange = () => this._updateMapping();
        label.append(text, select); form.append(label); this._mappingRows.push({key, select});
      }
    }
    _canMap() {
      const attributes = this._state()?.attributes || {};
      return !!this._hass?.user?.is_admin && !!this._registry?.config_entry_id && !!this._state() &&
        this._state().state === "off" && !["connected", "connecting"].includes(attributes.connection_state) &&
        !this._selectionBusy() && this._hass.connected !== false && this._hass.connection?.connected !== false;
    }
    _mappingValid() {
      const values = (this._mappingRows || []).map(row => row.select.value);
      return values.length > 0 && new Set(values).size === values.length &&
        values.every(value => Array.from({length:values.length}, (_, i) => String(i + 1)).includes(value));
    }
    _updateMapping() {
      const allowed = this._canMap();
      for (const row of this._mappingRows || []) row.select.disabled = !allowed;
      this.shadowRoot.getElementById("mapping-save").disabled = !allowed || !this._mappingValid();
      this.shadowRoot.getElementById("mapping-status").textContent = !this._hass?.user?.is_admin
        ? "An administrator can save the seat mapping."
        : this._pending ? "Please wait…" : !allowed ? "Stop the sofa and Disconnect before saving."
          : !this._mappingValid() ? "Choose a different section for every seat." : "Changes apply to all sofa controls after saving.";
    }
    async _saveMapping() {
      if (!this._canMap() || !this._mappingValid()) return;
      const device = this._config.device_id, entry = this._registry.config_entry_id;
      const mapping = Object.fromEntries(this._mappingRows.map(row => [row.key, row.select.value]));
      this._pending = true; this._error = ""; this._update();
      try {
        const flow = await this._hass.callApi("POST", "config/config_entries/options/flow", {handler:entry});
        if (this._config.device_id !== device) return;
        if (flow.type !== "form" || !flow.flow_id) throw new Error("Could not open the seat mapping settings.");
        const result = await this._hass.callApi("POST", "config/config_entries/options/flow/" + flow.flow_id, mapping);
        if (result.type !== "create_entry") throw new Error(result.errors?.base === "controls_enabled"
          ? "Stop the sofa and Disconnect before saving the mapping." : "Seat mapping was not saved. Choose each section exactly once and try again.");
        if (this._config.device_id === device) {
          this.shadowRoot.getElementById("mapping-settings").open = false;
        }
      } catch (error) { if (this._config.device_id === device) this._error = error.message || String(error); }
      finally { this._pending = false; this._update(); }
    }
    _favoritesEntity() {
      const entity = this._registry?.all_seats_entity;
      return entity && this._hass?.states[entity] ? entity : null;
    }
    // Parse "0, 25 75" into whole percentages. Returns { positions } or { error }.
    _parseFavorites(text) {
      const items = String(text).split(/[\s,;]+/).filter(Boolean);
      const positions = [];
      for (const item of items) {
        const number = /^\d+$/.test(item) ? Number(item) : NaN;
        if (!Number.isInteger(number) || number > 100) return { error: "Use whole percentages from 0 to 100." };
        if (!positions.includes(number)) positions.push(number);
      }
      if (!positions.length || positions.length > 6) return { error: "Enter between 1 and 6 different positions." };
      return { positions };
    }
    _updateFavorites() {
      const input = this.shadowRoot.getElementById("favorites-input");
      const save = this.shadowRoot.getElementById("favorites-save");
      const status = this.shadowRoot.getElementById("favorites-status");
      const entity = this._favoritesEntity();
      const stored = entity ? this._hass.states[entity].attributes.favorite_positions : undefined;
      const key = JSON.stringify(stored ?? null);
      if (!this._favoritesDirty && key !== this._favoritesKey) {
        input.value = (favoritePresets(stored) || QUICK_DEFAULT_PRESETS).join(", ");
        this._favoritesKey = key;
      }
      const admin = !!this._hass?.user?.is_admin;
      const online = this._hass?.connected !== false && this._hass?.connection?.connected !== false;
      const parsed = this._parseFavorites(input.value);
      const allowed = admin && !!entity && online && !this._pending;
      input.disabled = !admin || !entity;
      save.disabled = !allowed || !!parsed.error;
      status.textContent = !admin ? "An administrator can change favorite positions."
        : !entity ? "Calibrate a seat first so the covers exist."
          : parsed.error ? parsed.error
            : this._favoritesMessage || "Saved to the All seats cover and every calibrated seat cover.";
    }
    async _saveFavorites() {
      const input = this.shadowRoot.getElementById("favorites-input");
      const parsed = this._parseFavorites(input.value);
      if (parsed.error || !this._favoritesEntity() || this._pending || !this._hass?.user?.is_admin) return;
      const device = this._config.device_id;
      if (await this._perform("set_favorite_positions", { positions: parsed.positions })) {
        if (this._config.device_id !== device) return;
        this._favoritesDirty = false;
        input.value = parsed.positions.join(", ");
        // Leave _favoritesKey alone: the cover's attribute catches up on its own and then
        // re-syncs the field to the same values.
        this._favoritesMessage = "Saved: " + parsed.positions.map((value) => value + "%").join(", ");
        this._update();
      }
    }
    _canPosition(section) {
      return this._ready() && this._mode() === "jog" && !this._selectionBusy() &&
        this._hass?.connected !== false && this._hass?.connection?.connected !== false &&
        this._state()?.attributes.positions?.[section]?.estimate_state === "tracking";
    }
    _canConfigure() {
      return !!this._state() && !this._selectionBusy() &&
        this._hass?.connected !== false && this._hass?.connection?.connected !== false;
    }
    _buildPositions(layout) {
      const root = this.shadowRoot.getElementById("positions");
      root.replaceChildren();
      const forms = this.shadowRoot.getElementById("calibration-forms");
      forms.replaceChildren();
      this._positionRows = new Map();
      for (const { section, name } of layout) {
        const row = document.createElement("div"); row.className = "position-seat";
        const title = document.createElement("h3"); title.textContent = name;
        const value = document.createElement("p"); value.setAttribute("aria-live", "polite");
        const slider = document.createElement("input");
        slider.type = "range"; slider.min = "0"; slider.max = "100"; slider.step = "1";
        slider.setAttribute("aria-label", name + " estimated opening");
        const reference = document.createElement("button"); reference.textContent = "Confirm fully closed (0%)";
        const details = document.createElement("details"), summary = document.createElement("summary");
        details.open = false;
        summary.textContent = name; details.append(summary);
        const form = document.createElement("div"); form.className = "calibration";
        const inputs = [];
        for (const caption of ["Full opening (seconds)", "Full closing (seconds)"]) {
          const label = document.createElement("label"), text = document.createElement("span"), input = document.createElement("input");
          text.textContent = caption; input.type = "number"; input.min = "1"; input.max = "60"; input.step = "0.1";
          input.setAttribute("aria-label", name + " " + caption);
          label.append(text, input); form.append(label); inputs.push(input);
        }
        const save = document.createElement("button"); save.textContent = "Save times"; form.append(save);
        const guide = document.createElement("button"); guide.textContent = "Guided calibration";
        guide.onclick = () => {
          if (this._positionRows.get(section)?.guide === guide && this._ready() && !this._selectionBusy()) {
            this._error = "";
            return this._guide.begin(section);
          }
        };
        const bufferForm = document.createElement("div"); bufferForm.className = "calibration";
        const buffers = [];
        for (const caption of ["Extra opening (seconds)", "Extra closing (seconds)"]) {
          const label = document.createElement("label"), text = document.createElement("span"), input = document.createElement("input");
          text.textContent = caption; input.type = "number"; input.min = "0"; input.max = "10"; input.step = "0.1";
          input.setAttribute("aria-label", name + " " + caption);
          label.append(text, input); bufferForm.append(label); buffers.push(input);
        }
        const saveBuffers = document.createElement("button"); saveBuffers.textContent = "Save extra time"; bufferForm.append(saveBuffers);
        details.append(guide, reference, form, bufferForm); forms.append(details);
        const heading = document.createElement("div"); heading.className = "position-heading"; heading.append(title, value);
        row.append(heading, slider); root.append(row);
        const entry = { section, details, slider, value, reference, opening: inputs[0], closing: inputs[1], save, guide, openingBuffer: buffers[0], closingBuffer: buffers[1], saveBuffers, bufferDirty: false, bufferKey: null, dirty: false, editing: false, calibrationKey: null };
        this._positionRows.set(section, entry);
        slider.oninput = () => { entry.editing = true; value.textContent = "Target " + slider.value + "% (estimated)"; };
        slider.onchange = () => {
          const target = Number(slider.value); entry.editing = false;
          if (this._positionRows.get(section) === entry && this._canPosition(section)) {
            const intent = { section, target };
            this._positionTarget = intent;
            void this._perform("set_position", { section, position: target }).finally(() => {
              if (this._positionTarget === intent) this._positionTarget = null;
              this._update();
            });
          } else this._update();
        };
        slider.onblur = () => { entry.editing = false; this._update(); };
        reference.onclick = () => {
          if (this._positionRows.get(section) === entry && this._canConfigure()) {
            void this._perform("set_position_reference", { section });
          }
        };
        for (const input of inputs) input.oninput = () => { entry.dirty = true; };
        save.onclick = async () => {
          if (this._positionRows.get(section) !== entry || !this._canConfigure()) return;
          const opening = Number(entry.opening.value), closing = Number(entry.closing.value);
          if (![opening, closing].every((seconds) => Number.isFinite(seconds) && seconds >= 1 && seconds <= 60)) {
            this._error = "Enter full opening and closing times from 1 to 60 seconds."; this._update(); return;
          }
          if (await this._perform("configure_position", { section, opening_seconds: opening, closing_seconds: closing })) entry.dirty = false;
        };
        for (const input of buffers) input.oninput = () => { entry.bufferDirty = true; };
        saveBuffers.onclick = async () => {
          if (this._positionRows.get(section) !== entry || !this._canConfigure()) return;
          const values = [entry.openingBuffer.value, entry.closingBuffer.value];
          const [opening, closing] = values.map(Number);
          if (values.some(value => String(value).trim() === "") || ![opening, closing].every(seconds => Number.isFinite(seconds) && seconds >= 0 && seconds <= 10)) {
            this._error = "Enter opening and closing endpoint buffers from 0 to 10 seconds."; this._update(); return;
          }
          if (await this._perform("configure_endpoint_buffers", { section, opening_buffer_seconds: opening, closing_buffer_seconds: closing })) entry.bufferDirty = false;
        };
      }
    }
    _updatePositions() {
      this.shadowRoot.getElementById("positions").hidden = this._config.show_positions === false;
      const positions = this._state()?.attributes.positions || {};
      const idle = this._canConfigure();
      for (const [section, row] of this._positionRows || []) {
        const estimate = positions[section] || {}, state = estimate.estimate_state || "not_calibrated";
        const percent = estimate.last_estimate;
        if (!row.editing) {
          row.slider.value = typeof percent === "number" ? String(Math.round(percent)) : "0";
          row.value.textContent = state === "tracking" && typeof percent === "number"
            ? Math.round(percent) + "% estimated" : state === "unconfirmed"
              ? "Unconfirmed — confirm unchanged or fully closed." : state === "unknown"
                ? "Unknown — use cover Open/Close or confirm fully closed." : "Enter opening and closing times to calibrate.";
        }
        if (this._pending && this._positionTarget?.section === section) {
          row.value.textContent = "Moving toward " + this._positionTarget.target + "% (estimated)";
        }
        row.guide.disabled = !this._ready() || this._selectionBusy();
        row.slider.disabled = !this._canPosition(section);
        row.reference.disabled = !idle || !estimate.opening_seconds || !estimate.closing_seconds;
        const key = JSON.stringify([estimate.opening_seconds, estimate.closing_seconds]);
        if (!row.dirty && row.calibrationKey !== key) {
          row.opening.value = estimate.opening_seconds == null ? "" : String(estimate.opening_seconds);
          row.closing.value = estimate.closing_seconds == null ? "" : String(estimate.closing_seconds);
          row.calibrationKey = key;
        }
        const bufferKey = JSON.stringify([estimate.opening_buffer_seconds ?? 0, estimate.closing_buffer_seconds ?? 0]);
        if (!row.bufferDirty && row.bufferKey !== bufferKey) {
          row.openingBuffer.value = String(estimate.opening_buffer_seconds ?? 0);
          row.closingBuffer.value = String(estimate.closing_buffer_seconds ?? 0);
          row.bufferKey = bufferKey;
        }
        row.openingBuffer.disabled = row.closingBuffer.disabled = row.saveBuffers.disabled = !idle;
        row.opening.disabled = row.closing.disabled = row.save.disabled = !idle;
      }
      const confirm = this.shadowRoot.getElementById("confirm-positions");
      confirm.hidden = !Object.values(positions).some((seat) => seat.estimate_state === "unconfirmed");
      confirm.disabled = !idle;
      this.shadowRoot.getElementById("invalidate-positions").disabled = this._pending || !this._config.device_id;
    }
    _updateGuide() {
      const intent = this._guide.active, status = intent?.status || this._guide.lastStatus;
      const root = this.shadowRoot.getElementById("calibration-guide");
      root.hidden = !intent && !(status?.mode === "one_touch" && status?.stage === "cancelled");
      if (!intent && status?.stage === "saved" && this._savedGuideStatus !== status) {
        this._savedGuideStatus = status;
        this.shadowRoot.getElementById("calibration-settings").open = false;
      }
      const section = intent?.section || status?.section;
      const name = this._layout?.find((seat) => seat.section === section)?.name || "Seat " + (section || "");
      const oneTouch = status?.mode === "one_touch";
      this.shadowRoot.getElementById("guide-title").textContent = name + (oneTouch ? " One-touch calibration" : " guided calibration");
      const stage = status?.stage;
      const steps = {
        ready_home: ["Start with this seat fully closed. Close it now, or confirm it is already fully closed.", "Close this seat"],
        homing: ["Tap Fully closed as soon as this seat reaches its closed endpoint.", "Fully closed"],
        ready_open: ["The seat is fully closed. Start opening, then tap Fully open at the endpoint.", "Start opening"],
        opening: ["Tap Fully open as soon as this seat reaches its open endpoint.", "Fully open"],
        ready_close: ["Opening time recorded. Start closing, then tap Fully closed at the endpoint.", "Start closing"],
        closing: ["Tap Fully closed as soon as this seat reaches its closed endpoint.", "Fully closed"],
        stopping: ["Releasing the command. Wait before starting the next step.", "Releasing…"],
        recording: ["Recording the endpoint time and checking that the starting press completed. No interrupt press is sent.", "Recording…"],
        cancelled: ["Recording ended without saving. One-touch travel may continue. Use a direction button to interrupt while the sofa is moving; a press while idle can start movement.", "Recording ended"],
        review: ["Both movements are complete and this seat is closed. Review the times, then save. Saving keeps the connection ready and sets the 0% reference.", "Save calibration"],
        saved: ["Calibration saved. The seat has a fully-closed reference and remains connected. Its Jog slider is ready.", "Saved"],
      };
      if (oneTouch && stage === "saved") steps.saved = ["Times saved. The sofa remains connected in One-touch mode. Sliders require Jog: while the seat is still closed, select Jog and confirm fully closed again.", "Saved"];
      const [instructions, label] = steps[stage] || ["Preparing the guide. No movement starts until you choose a movement step.", "Preparing…"];
      this.shadowRoot.getElementById("guide-instructions").textContent = instructions +
        (oneTouch && !["saved", "cancelled"].includes(stage)
          ? " One-touch: endpoint taps only record time. Wait for the seat to finish at each endpoint. Cancel, timeout or connection loss will not stop travel. Avoid other seat/direction buttons during a measurement; they interrupt globally." : "");
      const times = [];
      if (status?.opening_seconds != null) times.push("Opening: " + status.opening_seconds + " s");
      if (status?.closing_seconds != null) times.push("Closing: " + status.closing_seconds + " s");
      if (["homing", "opening", "closing"].includes(stage)) times.push(status.can_reach ? status.elapsed + " s elapsed" : "Starting…");
      this.shadowRoot.getElementById("guide-status").textContent = times.join(" · ");
      const next = this.shadowRoot.getElementById("guide-next");
      next.textContent = label; next.hidden = ["saved", "cancelled"].includes(stage);
      next.disabled = !intent || intent.pending || !stage || ["stopping", "recording"].includes(stage) ||
        (["homing", "opening", "closing"].includes(stage) && !status.can_reach);
      const closed = this.shadowRoot.getElementById("guide-closed");
      closed.hidden = stage !== "ready_home"; closed.disabled = !intent || intent.pending;
      const cancel = this.shadowRoot.getElementById("guide-cancel");
      cancel.hidden = !intent;
      cancel.textContent = oneTouch ? "Cancel recording (does not stop travel)" : "Cancel calibration";
    }
    _calibrationRequest(action, data) {
      if (!this._hass || this._hass.connected === false || this._hass.connection?.connected === false) {
        return Promise.reject(new Error("Disconnected. Calibration was cancelled."));
      }
      return this._hass.callWS({ type: "adjustable_sofa/calibration", device_id: this._config.device_id, action, ...data });
    }
    async _stopMotion() {
      if (this._stopping || !this._config.device_id || this._mode() !== "jog") return;
      this._stopping = true; this._end(); this._update();
      try { await this._hass.callService("adjustable_sofa", "stop", { device_id: this._config.device_id }); }
      catch (error) { this._error = error.message || String(error); }
      finally { this._stopping = false; this._update(); }
    }
    _update() {
      if (!this.shadowRoot) return;
      const state = this._state();
      const attributes = state?.attributes || {};
      const mode = this._mode();
      const count = Number.isInteger(attributes.section_count) ? attributes.section_count : 0;
      this._buildRows(count >= 1 && count <= 4 ? count : 0);
      this.shadowRoot.querySelector("h2").textContent = this._config.name || "Adjustable Sofa";
      const select = this.shadowRoot.getElementById("mode");
      const entityMode = this._hass?.states[this._modeEntity]?.state;
      const selectedMode = ["jog", "one_touch"].includes(entityMode) ? entityMode : mode;
      select.value = ["jog", "one_touch"].includes(selectedMode) ? selectedMode : "";
      this.shadowRoot.getElementById("mode-summary").textContent = selectedMode === "jog" ? "· Jog" : selectedMode === "one_touch" ? "· One-touch" : "· Not connected";
      select.disabled = this._selectionBusy() || !this._config.device_id;
      select.title = "Change operation mode only while the sofa is stationary and no command or guide is active.";
      const enable = this.shadowRoot.getElementById("enable");
      enable.textContent = this._pendingService === "connect" ? "Connecting…" : this._pendingService === "disconnect" ? "Disconnecting…" : state?.state === "on" ? "Disconnect" : "Connect";
      enable.disabled = this._pending || !this._config.device_id;
      const stop = this.shadowRoot.getElementById("stop");
      stop.hidden = mode !== "jog";
      stop.disabled = this._stopping || !this._config.device_id;
      const guideMode = this._guide.active?.status?.mode;
      if (this._guide.active && !this._guide.active.finishing &&
          (!this._ready() || (guideMode && mode !== guideMode))) this._end();
      if (!this._ready() && this._gesture.active) this._end();
      const selectionBusy = this._selectionBusy();
      for (const { seat, input } of this._seatInputs || []) {
        input.checked = this._selected.has(seat);
        input.disabled = selectionBusy;
      }
      this.shadowRoot.getElementById("all-seats").disabled = selectionBusy || !count || this._selected.size === count;
      this.shadowRoot.getElementById("clear-seats").disabled = selectionBusy || !this._selected.size;
      this.shadowRoot.getElementById("selection").textContent = this._selected.size
        ? "Selected: " + (this._layout || []).filter((seat) => this._selected.has(seat.section)).map((seat) => seat.name).join(", ")
        : "Select at least one seat.";
      const busy = !!this._guide.active || !!attributes.calibration_active || this._pending || ((attributes.hold_active || attributes.motion_busy) && !this._gesture.active);
      for (const button of this.shadowRoot.querySelectorAll(".row button")) {
        const direction = button.getAttribute("aria-label").startsWith("Extend") ? "Extend" : "Retract";
        button.textContent = direction + (mode === "jog" ? " (hold)" : " (tap)");
        button.disabled = !this._ready() || !this._selected.size || busy || (!!this._gesture.active && button !== this._heldButton);
        button.classList.toggle("held", !!this._gesture.active && button === this._heldButton);
      }
      let help = "Choose a sofa, then Connect. HA device buttons are taps; use this card for continuous Jog holds.";
      if (state && !this._ready()) help = "Connect for grouped controls. Native cover sliders connect automatically when needed. Change modes only while stationary.";
      if (this._ready() && mode === "jog") help = "Choose seats, then press and hold Extend or Retract; lift to release. Each hold is capped at 30 seconds.";
      if (attributes.hold_active && !this._gesture.active) help = "Releasing the held command…";
      if (mode === "one_touch") help = "One-touch: tap to start. Tap any direction, even another seat, to interrupt. Disabling controls does not stop travel.";
      this._updatePositions();
      this._updateGuide();
      this._updateMapping();
      this._updateFavorites();
      this.shadowRoot.getElementById("help").textContent = help;
      this.shadowRoot.getElementById("error").textContent = this._error || attributes.hold_error || (attributes.calibration_error ? "Guided calibration ended without saving measurements. Start again." : "");
    }
    _holdRequest(action, data) {
      if (!this._hass || this._hass.connected === false || this._hass.connection?.connected === false) {
        return Promise.reject(new Error("Disconnected. Release the button and reconnect."));
      }
      return this._hass.callWS({ type: "adjustable_sofa/hold", device_id: this._config.device_id, action, ...data });
    }
    async _perform(service, data) {
      if (this._pending) return;
      this._pending = true;
      this._pendingService = service;
      this._error = "";
      this._update();
      try {
        await this._hass.callService("adjustable_sofa", service, { device_id: this._config.device_id, ...data });
        return true;
      } catch (error) {
        this._error = error.message || String(error);
        return false;
      } finally {
        this._pending = false;
        this._pendingService = null;
        this._update();
      }
    }
    async _toggleControls() {
      if (this._pending || !this._config.device_id) return;
      const service = this._state()?.state === "on" ? "disconnect" : "connect";
      this._end();
      await this._perform(service, {});
    }
  }

  class SofaCardEditor extends HTMLElement {
    setConfig(config) { this._config = { ...config }; this._render(); }
    set hass(hass) { this._hass = hass; this._render(); }
    _render() {
      if (!this._hass || !this._config) return;
      if (!this._form) {
        this._form = document.createElement("ha-form");
        this._form.schema = [
          { name: "device_id", required: true, selector: { device: { integration: "adjustable_sofa" } } },
          { name: "name", selector: { text: {} } },
          { name: "show_positions", selector: { boolean: {} } },
        ];
        this._form.computeLabel = (field) => field.name === "device_id" ? "Sofa" : field.name === "show_positions" ? "Show estimated position sliders" : "Card title";
        this._form.addEventListener("value-changed", (event) => {
          this._config = { ...this._config, ...event.detail.value };
          this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: this._config }, bubbles: true, composed: true }));
        });
        this.append(this._form);
      }
      this._form.hass = this._hass;
      this._form.data = { show_positions: true, ...this._config };
    }
  }
  // Quick controls: preset positions, Open/Stop/Close, Connection and individual seats,
  // built from the sofa's own cover entities. Needs no other custom cards.
  // Presets are each cover's native favorite positions; these are Home Assistant's defaults.
  const QUICK_DEFAULT_PRESETS = [0, 25, 75, 100];
  const QUICK_STATE_LABELS = { open: "Open", closed: "Closed", opening: "Opening", closing: "Closing" };
  function quickPresets(value) {
    if (!Array.isArray(value)) return QUICK_DEFAULT_PRESETS.slice();
    const presets = [];
    for (const item of value) {
      const number = typeof item === "string" && item.trim() === "" ? NaN : Number(item);
      if (Number.isInteger(number) && number >= 0 && number <= 100 && !presets.includes(number)) presets.push(number);
    }
    return presets.length ? presets.slice(0, 6) : QUICK_DEFAULT_PRESETS.slice();
  }
  globalThis.AdjustableSofaQuickPresets = quickPresets;
  // Read a cover's favorite_positions the way Home Assistant's frontend does: any count,
  // non-whole values allowed, clamped to 0-100. Null when there is nothing usable.
  function favoritePresets(value) {
    if (!Array.isArray(value)) return null;
    const presets = [];
    for (const item of value) {
      if (typeof item !== "number" || !Number.isFinite(item)) continue;
      const number = Math.min(100, Math.max(0, item));
      if (!presets.includes(number)) presets.push(number);
    }
    return presets.length ? presets : null;
  }
  globalThis.AdjustableSofaFavoritePresets = favoritePresets;

  // Pop-up seat icons show where the seat sits, from the integration's stable position key
  // rather than its display name. Two- and three-seat sofas use the alignment icons; four
  // seats need two inner positions, which only the dock / sidebar family can show.
  const SEAT_ICONS = {
    single: "mdi:sofa-single-outline",
    left: "mdi:align-horizontal-left",
    middle: "mdi:align-horizontal-center",
    right: "mdi:align-horizontal-right",
  };
  const FOUR_SEAT_ICONS = {
    left: "mdi:dock-left",
    middle_left: "mdi:page-layout-sidebar-left",
    middle_right: "mdi:page-layout-sidebar-right",
    right: "mdi:dock-right",
  };
  const SEAT_ICON_FALLBACK = "mdi:seat-outline";
  function seatIcon(position, fourSeats) {
    const icons = fourSeats ? FOUR_SEAT_ICONS : SEAT_ICONS;
    return (typeof position === "string" && Object.hasOwn(icons, position) && icons[position]) || SEAT_ICON_FALLBACK;
  }
  globalThis.AdjustableSofaSeatIcon = seatIcon;

  // The pop-up is a modal <dialog> covering the whole window, sidebar included. Like Bubble
  // Card, centre its box on the dashboard instead: measure where Home Assistant's content
  // area starts (the panel the card lives in, reached across shadow roots), else use
  // --ha-sidebar-width, else no offset. The bottom sheet is always full width.
  const QUICK_SHEET_QUERY = "(max-width:600px),(pointer:coarse) and (max-width:900px) and (max-height:600px)";
  const CONTENT_HOSTS = new Set(["partial-panel-resolver", "ha-panel-lovelace", "hui-root"]);
  const NEVER_RENDERED = new Set(["style", "script", "template", "link"]);
  const composedParent = (node) => node.parentElement || node.getRootNode?.()?.host || null;
  // Home Assistant's panels are inline custom elements whose own box can be empty;
  // the first rendered block inside them spans the content area.
  function contentBox(element) {
    let node = element;
    for (let depth = 0; node && depth < 8; depth += 1) {
      const display = getComputedStyle(node).display;
      if (display === "none") return null;
      if (display !== "inline" && display !== "contents") return node;
      node = [...(node.shadowRoot || node).children].find((child) =>
        !NEVER_RENDERED.has(child.localName) && getComputedStyle(child).display !== "none") || null;
    }
    return null;
  }
  function measuredBox(element) {
    const box = element && contentBox(element);
    const rect = box?.getBoundingClientRect?.();
    return rect && (rect.width || rect.height) ? { box, rect } : null;
  }
  function measureContentInset(card) {
    if (window.matchMedia?.(QUICK_SHEET_QUERY).matches) return { inset: 0, box: null };
    // The outermost host is the panel Home Assistant insets behind the sidebar.
    let found = null;
    for (let node = composedParent(card); node; node = composedParent(node)) {
      if (CONTENT_HOSTS.has(node.localName) || node.getAttribute?.("slot") === "appContent") found = measuredBox(node) || found;
    }
    if (!found) {
      const shell = document.querySelector("home-assistant")?.shadowRoot?.querySelector("home-assistant-main")?.shadowRoot;
      found = measuredBox(shell?.querySelector("[slot='appContent']") || shell?.querySelector("partial-panel-resolver"));
    }
    if (found) {
      const viewport = document.documentElement.clientWidth || window.innerWidth || 0;
      const rtl = getComputedStyle(document.documentElement).direction === "rtl";
      const start = rtl ? viewport - found.rect.right : found.rect.left;
      return { inset: Number.isFinite(start) && start > 0 ? Math.round(start) : 0, box: found.box };
    }
    // HA 2026.6+ publishes the docked sidebar's width and unsets it when the sidebar is hidden.
    const width = parseFloat(getComputedStyle(card).getPropertyValue("--ha-sidebar-width"));
    return { inset: Number.isFinite(width) && width > 0 ? width : 0, box: null };
  }
  globalThis.AdjustableSofaContentInset = measureContentInset;

  function quickEl(tag, props = {}, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props)) {
      if (key === "text") node.textContent = value;
      else if (key === "class") node.className = value;
      else node.setAttribute(key, value);
    }
    node.append(...children);
    return node;
  }

  class SofaQuickCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this._config = {};
      this._info = null;
      this._resolving = false;
      this._retryAt = 0;
      this._error = "";
      this._seatsOpen = false;
      this._blocks = [];
      this._connection = null;
      this._seatsButton = null;
      this._scrim = null;
      this._builtKey = "";
      this._insetBox = null;
      this._insetObserver = null;
      this._onInsetResize = () => this._applyInset();
      this.shadowRoot.innerHTML = [
        "<style>",
        // Colours, fills and radii come only from the theme, resolved through the same variable
        // chains Bubble Card uses, so a theme styles this card exactly like its Bubble cards:
        // the card body from --secondary-background-color, buttons and icon tiles from
        // --card-background-color, each overridable by the theme's --bubble-* variables.
        // Text uses Home Assistant's typography variables. The fallbacks are Bubble Card's
        // sizes: 13px semi-bold names, 12px states and button labels. Names stay one step
        // above --ha-font-size-s, so a theme's font scale moves them too.
        ":host{display:block;color:var(--primary-text-color);font-family:var(--ha-font-family-body,var(--mdc-typography-body1-font-family,var(--primary-font-family,Roboto,sans-serif)));",
        "--sofa-font-size-small:var(--ha-font-size-s,12px);",
        "--sofa-font-size-name:calc(var(--sofa-font-size-small) + 1px);",
        "--sofa-radius:var(--bubble-border-radius,var(--ha-card-border-radius,12px));",
        "--sofa-button-radius:var(--bubble-sub-button-border-radius,var(--sofa-radius));",
        "--sofa-icon-radius:var(--bubble-icon-border-radius,var(--sofa-radius));",
        "--sofa-body-background:var(--bubble-main-background-color,var(--background-color-2,var(--secondary-background-color)));",
        "--sofa-button-background:var(--bubble-sub-button-background-color,var(--bubble-icon-background-color,var(--bubble-secondary-background-color,var(--card-background-color,var(--ha-card-background)))));",
        "--sofa-icon-background:var(--bubble-icon-background-color,var(--bubble-secondary-background-color,var(--card-background-color,var(--ha-card-background))));",
        "--sofa-icon-color:var(--bubble-accent-color,var(--state-cover-active-color,var(--primary-color)))}",
        "ha-card{display:block;padding:8px;container-type:inline-size;border-radius:var(--sofa-radius);background:var(--sofa-body-background)}",
        "button{box-sizing:border-box;border:0;border-radius:var(--sofa-button-radius);background:var(--sofa-button-background);color:var(--primary-text-color);padding:0 8px;font:inherit;font-size:var(--sofa-font-size-small);line-height:normal;cursor:pointer;min-height:36px;-webkit-tap-highlight-color:transparent}",
        "button:focus-visible{outline:2px solid var(--primary-color);outline-offset:2px}",
        "button:disabled{opacity:.45;cursor:default}button.active{background:var(--primary-color);color:var(--text-primary-color)}",
        "ha-icon{--mdc-icon-size:16px;display:inline-flex}",
        ".block{display:grid;gap:8px}",
        ".header{display:flex;align-items:center;gap:8px;min-width:0}",
        // Sizes follow Bubble Card's large button: 56px header row, 42px icon tile with a
        // 24px icon, 18px text lines, 36px buttons and 8px gaps.
        ".head{flex:1 1 auto;min-width:0;display:flex;align-items:center;gap:10px;text-align:left;background:none;padding:0;min-height:56px}",
        ".icon-tile{flex:none;display:flex;align-items:center;justify-content:center;width:42px;height:42px;border-radius:var(--sofa-icon-radius);background:var(--sofa-icon-background);color:var(--sofa-icon-color)}.icon-tile ha-icon{--mdc-icon-size:24px}",
        ".names{display:grid;min-width:0;line-height:18px}.title{font-size:var(--sofa-font-size-name);font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}",
        ".state{font-size:var(--sofa-font-size-small);color:var(--secondary-text-color);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}",
        ".extras{flex:0 1 auto;display:flex;gap:8px;min-width:0}",
        ".pill{display:flex;align-items:center;justify-content:center;gap:6px;padding:0 12px;white-space:nowrap;min-width:0}",
        // Bubble Card's seats button is about a fifth of the card wide, next to the Connection pill.
        ".seats{flex:none;display:flex;align-items:center;justify-content:center;min-width:56px;width:clamp(56px,20cqw,120px);padding:0 16px}.seats ha-icon{--mdc-icon-size:20px}",
        ".presets{display:grid;grid-template-columns:repeat(var(--preset-columns,4),minmax(0,1fr));gap:8px}",
        ".actions{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;gap:8px}.actions button{display:flex;align-items:center;justify-content:center;gap:6px;min-width:0}",
        // Narrow cards: keep the Connection state, drop its label, and shrink the seats button.
        "@container (max-width:260px){.pill .pill-label,.pill .pill-sep{display:none}.pill{padding:0 10px}.seats{width:auto;min-width:44px;padding:0 10px}}",
        // The pop-up is a modal <dialog> in the browser's top layer, so dashboard cards that
        // use transforms or backdrop filters cannot clip or reposition it. Browsers make a
        // modal dialog a scroll container; while the sheet slides in from below, focusing
        // inside it would scroll the dialog and the sheet would jump. Clip it instead.
        ".scrim{position:fixed;inset:0;z-index:10;box-sizing:border-box;width:100%;height:100%;max-width:none;max-height:none;margin:0;border:0;overflow:hidden;overflow:clip;overscroll-behavior:contain;display:flex;align-items:center;justify-content:center;padding:16px;padding-inline-start:calc(16px + var(--sofa-content-inset,0px));color:inherit;background:var(--mdc-dialog-scrim-color,rgba(0,0,0,.32))}",
        ".scrim[hidden],.scrim:not([open]){display:none}.scrim::backdrop{background:transparent}.scrim:focus{outline:none}",
        // Like Bubble Card's pop-up: the theme's card colour (--ha-card-background, else
        // --card-background-color) at 88% opacity and 2% lighter, over a 10px blur of the
        // dashboard, so even a theme with an opaque card colour gets a see-through pop-up.
        // A theme can set --bubble-pop-up-main-background-color to choose the surface itself.
        // Browsers without relative colours use the theme colour as it is.
        ".dialog{box-sizing:border-box;display:flex;width:min(480px,100%);max-height:min(85vh,100%);border-radius:var(--ha-dialog-border-radius,var(--sofa-radius));overflow:hidden;background:var(--bubble-pop-up-main-background-color,var(--ha-card-background,var(--card-background-color)));-webkit-backdrop-filter:blur(10px);backdrop-filter:blur(10px);box-shadow:var(--ha-card-box-shadow,none);animation:sofa-pop .18s ease-out}",
        "@supports (background:rgb(from red calc(r * 1.02) g b / 88%)){.dialog{background:var(--bubble-pop-up-main-background-color,rgb(from var(--ha-card-background,var(--card-background-color)) calc(r * 1.02) calc(g * 1.02) calc(b * 1.02) / 88%))}}",
        ".sheet{box-sizing:border-box;flex:1;display:grid;gap:8px;align-content:start;overflow:auto;overscroll-behavior:contain;padding:14px;color:var(--primary-text-color)}",
        // Header: a wide pill with an icon tile and the title, plus a separate round close button.
        ".dialog-head{position:relative;display:flex;align-items:center;gap:8px;margin-bottom:4px}",
        ".title-pill{flex:1;min-width:0;display:flex;align-items:center;gap:12px;min-height:48px;box-sizing:border-box;padding:3px 16px 3px 3px;border-radius:var(--sofa-radius);background:var(--sofa-body-background)}",
        ".dialog-head h3{margin:0;font:inherit;font-size:var(--sofa-font-size-name);font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}",
        ".close{flex:none;display:flex;align-items:center;justify-content:center;width:48px;min-height:48px;padding:0;border-radius:50%}.close ha-icon{--mdc-icon-size:20px}",
        // Each seat is its own panel with the same body colour as a Bubble card.
        ".sheet .block{gap:8px;padding:8px;border-radius:var(--sofa-radius);background:var(--sofa-body-background)}",
        ".sheet .head{min-height:48px}",
        ".handle{display:none}",
        "@keyframes sofa-pop{from{opacity:0;transform:scale(.97)}to{opacity:1;transform:none}}",
        "@keyframes sofa-sheet{from{transform:translateY(100%)}to{transform:none}}",
        // Adaptive pop-up: a bottom sheet on phones and other small touch screens.
        "@media (max-width:600px),(pointer:coarse) and (max-width:900px) and (max-height:600px){",
        ".scrim{align-items:flex-end;padding:0}",
        ".dialog{width:100%;max-height:85vh;max-height:85dvh;border-radius:var(--ha-dialog-border-radius,var(--sofa-radius)) var(--ha-dialog-border-radius,var(--sofa-radius)) 0 0;animation:sofa-sheet .25s cubic-bezier(.2,.8,.2,1)}",
        ".sheet{padding:8px 16px calc(16px + env(safe-area-inset-bottom,0px))}",
        ".dialog-head{padding-top:14px}.handle{display:block;position:absolute;top:0;left:50%;transform:translateX(-50%);width:40px;height:5px;border-radius:3px;background:var(--divider-color)}}",
        "@media (prefers-reduced-motion:reduce){.dialog{animation:none}}",
        "p{margin:6px 0;font-size:var(--sofa-font-size-small);line-height:1.4;color:var(--secondary-text-color)}p:empty{display:none}p.error{color:var(--error-color)}",
        "</style><ha-card><div id='content'></div><p id='status' role='status' aria-live='polite'></p></ha-card>",
      ].join("");
    }
    static getConfigElement() { return document.createElement("adjustable-sofa-quick-card-editor"); }
    static getStubConfig() { return { device_id: "", name: "All seats" }; }
    getCardSize() { return 4; }
    getGridOptions() { return { columns: 12, rows: "auto" }; }
    setConfig(config) {
      if (!config || typeof config !== "object") throw new Error("Invalid configuration");
      // A YAML `presets` list overrides the covers' native favorites; otherwise it is null.
      this._config = { ...config, presets: Array.isArray(config.presets) ? quickPresets(config.presets) : null };
      this._info = null;
      this._seatsOpen = false;
      this._error = "";
      this._retryAt = 0;
      this._build();
      this._update();
      void this._resolve();
    }
    set hass(hass) {
      this._hass = hass;
      void this._resolve();
      this._update();
    }
    async _resolve() {
      if (!this._hass || !this._config.device_id || this._info || this._resolving || Date.now() < this._retryAt) return;
      this._resolving = true;
      const device = this._config.device_id;
      try {
        const info = await this._hass.callWS({ type: "adjustable_sofa/hold", device_id: device, action: "info" });
        if (this._config.device_id !== device) return;
        this._info = info;
        this._error = "";
        this._build();
      } catch (error) {
        if (this._config.device_id === device) {
          this._error = error.message || "Could not load the sofa. Check the selected device.";
          this._retryAt = Date.now() + 5000;
        }
      } finally {
        this._resolving = false;
        this._update();
        if (this._config.device_id !== device) void this._resolve();
      }
    }
    _presetsFor(entity) {
      if (this._config.presets) return this._config.presets;
      const favorites = (id) => favoritePresets(this._hass?.states[id]?.attributes.favorite_positions);
      // A seat without favorites of its own uses the All seats favorites.
      const allSeats = this._info?.all_seats_entity;
      return favorites(entity) || (allSeats && allSeats !== entity ? favorites(allSeats) : null) ||
        QUICK_DEFAULT_PRESETS.slice();
    }
    _coverEntities() {
      const seats = Array.isArray(this._info?.seats) ? this._info.seats : [];
      const entities = [];
      if (this._info?.all_seats_entity) entities.push(this._info.all_seats_entity);
      else if (seats.length === 1) entities.push(seats[0].entity_id);
      if (this._config.show_seats !== false && seats.length > 1) entities.push(...seats.map((seat) => seat.entity_id));
      return entities;
    }
    _presetKey() {
      return JSON.stringify(this._coverEntities().map((entity) => this._presetsFor(entity)));
    }
    _action(icon, label, onClick) {
      const button = quickEl("button", { type: "button" }, quickEl("ha-icon", { icon }), quickEl("span", { text: label }));
      button.onclick = onClick;
      return button;
    }
    // Icon tile, bold name and "Open • 40%", like a Bubble Card button. Tapping opens more-info.
    _head(title, icon, state, interactive = true) {
      return quickEl(interactive ? "button" : "div", interactive ? { class: "head", type: "button", "aria-label": title + " details" } : { class: "head" },
        quickEl("span", { class: "icon-tile", "aria-hidden": "true" }, quickEl("ha-icon", { icon })),
        quickEl("span", { class: "names" }, quickEl("span", { class: "title", text: title }), state));
    }
    _block(entity, title, icon, extras = null) {
      const block = { entity, title };
      block.state = quickEl("span", { class: "state" });
      block.head = this._head(title, icon, block.state);
      block.head.onclick = () => this._moreInfo(entity);
      const header = quickEl("div", { class: "header" }, block.head);
      if (extras) header.append(extras);
      const presets = quickEl("div", { class: "presets", role: "group", "aria-label": title + " preset positions" });
      const values = this._presetsFor(entity);
      // Up to four buttons fit on one row; more wrap onto two balanced rows.
      presets.style.setProperty("--preset-columns", String(values.length <= 4 ? values.length : Math.ceil(values.length / 2)));
      block.presets = values.map((value) => {
        const button = quickEl("button", { type: "button", text: value + "%", "aria-label": title + " " + value + " percent" });
        button.onclick = () => this._call("cover", "set_cover_position", { entity_id: entity, position: value });
        presets.append(button);
        return { value, button };
      });
      const make = (icon, label, service) => {
        const button = this._action(icon, label, () => this._call("cover", service, { entity_id: entity }));
        button.setAttribute("aria-label", title + " " + label.toLowerCase());
        return button;
      };
      block.open = make("mdi:arrow-expand-horizontal", "Open", "open_cover");
      block.stop = make("mdi:stop", "Stop", "stop_cover");
      block.close = make("mdi:arrow-collapse-horizontal", "Close", "close_cover");
      block.element = quickEl("section", { class: "block" }, header, presets,
        quickEl("div", { class: "actions" }, block.open, block.stop, block.close));
      this._blocks.push(block);
      return block.element;
    }
    // Connection pill and the icon-only seats button, shown on the right of the main header.
    _extras(showSeats) {
      const extras = quickEl("div", { class: "extras" });
      this._connection = quickEl("button", { type: "button", class: "pill connection" },
        quickEl("ha-icon", { icon: "mdi:bluetooth-connect" }),
        quickEl("span", { class: "pill-label", text: "Connection" }),
        quickEl("span", { class: "pill-sep", text: " \u00b7 " }),
        quickEl("span", { class: "pill-state" }));
      this._connection.onclick = () => this._toggleConnection();
      extras.append(this._connection);
      if (showSeats) {
        this._seatsButton = quickEl("button", { type: "button", class: "seats", "aria-label": "Individual seats",
          title: "Individual seats", "aria-haspopup": "dialog", "aria-expanded": "false" },
        quickEl("ha-icon", { icon: "mdi:seat-outline" }));
        this._seatsButton.onclick = () => this._seatsOpen ? this._closeSeats() : this._openSeats();
        extras.append(this._seatsButton);
      }
      return extras;
    }
    _build() {
      const content = this.shadowRoot.getElementById("content");
      content.textContent = "";
      this._blocks = [];
      this._connection = null;
      this._seatsButton = null;
      this._scrim?.remove();
      this._scrim = null;
      this._builtKey = "";
      if (!this._config.device_id || !this._info) return;
      this._builtKey = this._presetKey();
      const seats = Array.isArray(this._info.seats) ? this._info.seats : [];
      const showSeats = this._config.show_seats !== false && seats.length > 1;
      const extras = this._extras(showSeats);
      if (this._info.all_seats_entity) {
        content.append(this._block(this._info.all_seats_entity, this._config.name || "All seats", "mdi:sofa", extras));
      } else if (seats.length === 1) {
        content.append(this._block(seats[0].entity_id, seats[0].name, "mdi:sofa", extras));
      } else {
        // No single cover for the whole sofa: keep the header so Connection and seats stay reachable.
        const head = this._head(this._config.name || "Sofa", "mdi:sofa", quickEl("span", { class: "state" }), false);
        content.append(quickEl("div", { class: "header" }, head, extras));
      }
      if (showSeats) this._buildSeatsPopup(seats);
      if (!this._blocks.length) {
        content.append(quickEl("p", { text: "No calibrated seats yet. Calibrate each seat in the Adjustable Sofa card to enable position controls." }));
      }
    }
    _buildSeatsPopup(seats) {
      // showModal() focuses the dialog itself (autofocus), which always fills the screen,
      // rather than a button that may still be below it mid-animation.
      const scrim = quickEl("dialog", { class: "scrim", hidden: "", tabindex: "-1", autofocus: "", "aria-modal": "true", "aria-labelledby": "seats-title" });
      const close = quickEl("button", { type: "button", class: "close", "aria-label": "Close individual seats" },
        quickEl("ha-icon", { icon: "mdi:close" }));
      close.onclick = () => this._closeSeats();
      const titlePill = quickEl("div", { class: "title-pill" },
        quickEl("span", { class: "icon-tile", "aria-hidden": "true" }, quickEl("ha-icon", { icon: "mdi:seat-outline" })),
        quickEl("h3", { id: "seats-title", text: "Individual seats" }));
      const sheet = quickEl("div", { class: "sheet" },
        quickEl("div", { class: "dialog-head" }, quickEl("span", { class: "handle", "aria-hidden": "true" }), titlePill, close));
      const fourSeats = this._info.section_count === 4 ||
        seats.some((seat) => seat.position === "middle_left" || seat.position === "middle_right");
      for (const seat of seats) sheet.append(this._block(seat.entity_id, seat.name, seatIcon(seat.position, fourSeats)));
      const dialog = quickEl("div", { class: "dialog" }, sheet);
      scrim.append(dialog);
      scrim.addEventListener("click", (event) => { if (event.target === scrim) this._closeSeats(); });
      scrim.addEventListener("keydown", (event) => this._popupKey(event, dialog));
      // The browser closes a modal dialog on Escape by itself; keep our state in step.
      scrim.addEventListener("cancel", (event) => { event.preventDefault(); this._closeSeats(); });
      this.shadowRoot.append(scrim);
      this._scrim = scrim;
    }
    _openSeats() {
      this._seatsOpen = true;
      this._update();
      this._scrim?.querySelector(".close")?.focus({ preventScroll: true });
    }
    _closeSeats() {
      if (!this._seatsOpen) return;
      this._seatsOpen = false;
      this._update();
      this._seatsButton?.focus({ preventScroll: true });
    }
    _popupKey(event, dialog) {
      if (event.key === "Escape") {
        event.stopPropagation();
        this._closeSeats();
        return;
      }
      if (event.key !== "Tab") return;
      // Keep keyboard focus inside the pop-up while it is open.
      const items = [...dialog.querySelectorAll("button:not([disabled])")];
      if (!items.length) return;
      const first = items[0];
      const last = items[items.length - 1];
      const active = this.shadowRoot.activeElement;
      if (event.shiftKey && (active === first || !dialog.contains(active))) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && (active === last || !dialog.contains(active))) {
        event.preventDefault();
        first.focus();
      }
    }
    _update() {
      const status = this.shadowRoot.getElementById("status");
      status.classList.toggle("error", !!this._error);
      status.textContent = !this._config.device_id ? "Choose a sofa in the card editor."
        : this._error || (this._info ? "" : "Loading…");
      const hass = this._hass;
      if (!hass || !this._info) return;
      // Favorites can change in Home Assistant at any time; rebuild the preset buttons to match.
      if (this._builtKey !== this._presetKey()) this._build();
      for (const block of this._blocks) {
        const state = hass.states[block.entity];
        const available = !!state && state.state !== "unavailable";
        const position = available && typeof state.attributes.current_position === "number" ? Math.round(state.attributes.current_position) : null;
        const moving = available && (state.state === "opening" || state.state === "closing");
        block.state.textContent = !available ? "Unavailable"
          : [QUICK_STATE_LABELS[state.state], position === null ? null : position + "%"]
            .filter(Boolean).join(" \u2022 ") || "Position unknown";
        for (const { value, button } of block.presets) {
          const active = available && !moving && position === Math.round(value);
          button.disabled = !available;
          button.classList.toggle("active", active);
          button.setAttribute("aria-pressed", String(active));
        }
        block.open.disabled = block.stop.disabled = block.close.disabled = !available;
      }
      if (this._connection) {
        const motion = hass.states[this._info.motion_entity];
        const available = !!motion && motion.state !== "unavailable";
        const on = motion?.state === "on";
        const connecting = on && motion.attributes.connection_state === "connecting";
        const label = !available ? "Unavailable" : connecting ? "Connecting…" : on ? "On" : "Off";
        this._connection.querySelector(".pill-state").textContent = label;
        this._connection.setAttribute("aria-label", "Connection " + label.toLowerCase());
        this._connection.disabled = !available;
        this._connection.classList.toggle("active", on);
        this._connection.setAttribute("aria-pressed", String(on));
      }
      if (this._seatsButton) {
        this._seatsButton.classList.toggle("active", this._seatsOpen);
        this._seatsButton.setAttribute("aria-expanded", String(this._seatsOpen));
        this._showPopup(this._seatsOpen);
      }
    }
    disconnectedCallback() {
      this._trackInset(false);
    }
    _showPopup(open) {
      const scrim = this._scrim;
      if (!scrim) return;
      this._trackInset(open);
      scrim.hidden = !open;
      if (typeof scrim.showModal !== "function") scrim.toggleAttribute("open", open);
      else if (open && !scrim.open && scrim.isConnected) scrim.showModal();
      else if (!open && scrim.open) scrim.close();
    }
    // While the pop-up is open, follow window resizes and the sidebar being docked,
    // collapsed or hidden, which resizes the content area.
    _trackInset(on) {
      if (on === !!this._tracking) return;
      this._tracking = on;
      if (on) {
        window.addEventListener("resize", this._onInsetResize);
        if (typeof ResizeObserver === "function") this._insetObserver = new ResizeObserver(this._onInsetResize);
        this._applyInset();
      } else {
        window.removeEventListener("resize", this._onInsetResize);
        this._insetObserver?.disconnect();
        this._insetObserver = null;
        this._insetBox = null;
      }
    }
    _applyInset() {
      if (!this._scrim) return;
      const { inset, box } = measureContentInset(this);
      this._scrim.style.setProperty("--sofa-content-inset", inset + "px");
      if (box !== this._insetBox && this._insetObserver) {
        this._insetObserver.disconnect();
        if (box) this._insetObserver.observe(box);
      }
      this._insetBox = box;
    }
    _moreInfo(entityId) {
      // Close the pop-up first so it cannot sit above Home Assistant's more-info dialog.
      this._closeSeats();
      this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId }, bubbles: true, composed: true }));
    }
    _toggleConnection() {
      const entity = this._info.motion_entity;
      const on = this._hass.states[entity]?.state === "on";
      return this._call("switch", on ? "turn_off" : "turn_on", { entity_id: entity });
    }
    async _call(domain, service, data) {
      if (!this._hass) return;
      this._error = "";
      try { await this._hass.callService(domain, service, data); }
      catch (error) { this._error = error.message || String(error); }
      this._update();
    }
  }

  class SofaQuickCardEditor extends HTMLElement {
    setConfig(config) { this._config = { ...config }; this._render(); }
    set hass(hass) { this._hass = hass; this._render(); }
    _render() {
      if (!this._hass || !this._config) return;
      if (!this._form) {
        this._form = document.createElement("ha-form");
        this._form.schema = [
          { name: "device_id", required: true, selector: { device: { integration: "adjustable_sofa" } } },
          { name: "name", selector: { text: {} } },
          { name: "show_seats", selector: { boolean: {} } },
        ];
        const labels = {
          device_id: "Sofa",
          name: "Title for the all seats control",
          show_seats: "Show individual seats",
        };
        this._form.computeLabel = (field) => labels[field.name] || field.name;
        this._form.addEventListener("value-changed", (event) => {
          const value = event.detail.value;
          // Keep every other key, including a YAML-only `presets` override.
          const config = { ...this._config, device_id: value.device_id, show_seats: value.show_seats };
          if (value.name) config.name = value.name; else delete config.name;
          this._config = config;
          this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
        });
        this.append(this._form);
      }
      this._form.hass = this._hass;
      this._form.data = { name: "", show_seats: true, ...this._config };
    }
  }
  if (!customElements.get("adjustable-sofa-quick-card")) customElements.define("adjustable-sofa-quick-card", SofaQuickCard);
  if (!customElements.get("adjustable-sofa-quick-card-editor")) customElements.define("adjustable-sofa-quick-card-editor", SofaQuickCardEditor);
  if (!customElements.get("adjustable-sofa-card")) customElements.define("adjustable-sofa-card", SofaCard);
  if (!customElements.get("adjustable-sofa-card-editor")) customElements.define("adjustable-sofa-card-editor", SofaCardEditor);
  globalThis.customCards = globalThis.customCards || [];
  if (!globalThis.customCards.some((card) => card.type === "adjustable-sofa-card")) {
    globalThis.customCards.push({ type: "adjustable-sofa-card", name: "Adjustable Sofa", description: "Select seats together. Hold in jog mode; tap to start or interrupt in one-touch mode.", preview: true });
  }
  if (!globalThis.customCards.some((card) => card.type === "adjustable-sofa-quick-card")) {
    globalThis.customCards.push({ type: "adjustable-sofa-quick-card", name: "Adjustable Sofa Quick Controls", description: "Preset positions, Open/Stop/Close, connection and individual seats. No other custom cards needed.", preview: false });
  }
})();

