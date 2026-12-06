/* Sonoff R5 – visual button editor. Plain web component, no dependencies. */

const TEXT = {
  en: {
    back: "Integrations",
    title: "Sonoff R5",
    subtitle: "Click a button on the picture and choose what it does.",
    noRemotes: "No remote yet. Add one from the integration page with “Add remote”.",
    button: "Button",
    short: "Short press",
    double: "Double press",
    hold: "Long press",
    shortS: "short",
    doubleS: "double",
    holdS: "long",
    action: "Action",
    none: "Nothing",
    toggle: "Toggle",
    turn_on: "Turn on",
    turn_off: "Turn off",
    more: "More",
    brightness_up: "Brighter",
    brightness_down: "Dimmer",
    cover_open: "Blinds up",
    cover_close: "Blinds down",
    cover_stop: "Blinds stop",
    holdHint: "On a long press it keeps going while you hold the button.",
    wrongTarget: "This action cannot control some of the chosen items.",
    searchLight: "Search lights…",
    searchCover: "Search blinds and covers…",
    onHint: "With “Turn on”, a scene is activated and a script is run.",
    controls: "What it controls",
    search: "Search lights, switches, scenes, scripts…",
    noMatch: "Nothing found",
    needTarget: "Choose what it controls",
    sceneOnly: "A scene can only be used with “Turn on”.",
    saved: "Saved",
    saveError: "Could not save",
    pressHint: "Press a button on the real remote to see which one it is.",
    pressed: "Pressed",
    loadError: "Could not load the remotes",
    remove: "Remove",
    copyFrom: "Copy all buttons from",
    copy: "Copy",
    copyConfirm: "Replace what all buttons of {to} do with those of {from}?",
    copied: "Copied",
  },
  ro: {
    back: "Integrări",
    title: "Sonoff R5",
    subtitle: "Apasă pe un buton din desen și alege ce face.",
    noRemotes: "Nicio telecomandă încă. Adaugă una din pagina integrării, cu „Adaugă telecomandă”.",
    button: "Butonul",
    short: "Apăsare scurtă",
    double: "Apăsare dublă",
    hold: "Apăsare lungă",
    shortS: "scurt",
    doubleS: "dublu",
    holdS: "lung",
    action: "Acțiune",
    none: "Nimic",
    toggle: "Comută",
    turn_on: "Pornește",
    turn_off: "Oprește",
    more: "Mai multe",
    brightness_up: "Mai multă lumină",
    brightness_down: "Mai puțină lumină",
    cover_open: "Jaluzele sus",
    cover_close: "Jaluzele jos",
    cover_stop: "Jaluzele stop",
    holdHint: "La apăsare lungă continuă cât ții butonul.",
    wrongTarget: "Acțiunea nu poate controla unele dintre cele alese.",
    searchLight: "Caută lumini…",
    searchCover: "Caută jaluzele…",
    onHint: "Cu „Pornește”, o scenă se activează, iar un script rulează.",
    controls: "Ce controlează",
    search: "Caută lumini, prize, scene, scripturi…",
    noMatch: "Nimic găsit",
    needTarget: "Alege ce controlează",
    sceneOnly: "O scenă poate fi folosită doar cu „Pornește”.",
    saved: "Salvat",
    saveError: "Nu am putut salva",
    pressHint: "Apasă un buton pe telecomanda reală ca să vezi care este.",
    pressed: "Apăsat",
    loadError: "Nu am putut încărca telecomenzile",
    remove: "Șterge",
    copyFrom: "Copiază toate butoanele de la",
    copy: "Copiază",
    copyConfirm: "Înlocuiesc ce fac toate butoanele de pe {to} cu cele de pe {from}?",
    copied: "Copiat",
  },
};

const PRESSES = ["short", "double", "hold"];
const KINDS = ["none", "toggle", "turn_on", "turn_off"];
const MORE_KINDS = ["brightness_up", "brightness_down", "cover_open", "cover_close", "cover_stop"];
const BRIGHTNESS = ["brightness_up", "brightness_down"];

const STYLE = `
  :host { display:block; min-height:100%; background:var(--primary-background-color,#fafafa);
    color:var(--primary-text-color,#212121); font-family:var(--paper-font-body1_-_font-family,Roboto,system-ui,sans-serif);
    -webkit-font-smoothing:antialiased; }
  * { box-sizing:border-box; }
  .wrap { max-width:1040px; margin:0 auto; padding:16px 16px 48px; }
  .top { display:flex; align-items:center; gap:12px; flex-wrap:wrap; margin-bottom:4px; }
  .back { border:0; background:none; color:var(--primary-color,#03a9f4); font:inherit; font-size:14px; cursor:pointer; padding:8px 8px 8px 0; }
  h1 { font-size:24px; font-weight:500; margin:0; }
  .sub { color:var(--secondary-text-color,#727272); margin:2px 0 18px; font-size:14px; }
  .tabs { display:flex; gap:8px; flex-wrap:wrap; margin-bottom:18px; }
  .tab { border:1px solid var(--divider-color,#ddd); background:var(--card-background-color,#fff); color:inherit;
    border-radius:999px; padding:7px 16px; font:inherit; font-size:14px; cursor:pointer; }
  .tab.on { background:var(--primary-color,#03a9f4); border-color:var(--primary-color,#03a9f4); color:var(--text-primary-color,#fff); }
  .grid { display:grid; grid-template-columns:minmax(280px,360px) 1fr; gap:28px; align-items:start; }
  @media (max-width:760px) { .grid { grid-template-columns:1fr; } .stage { position:static !important; } }
  .stage { position:sticky; top:16px; }
  .wall { border-radius:20px; padding:30px 26px 34px; background:linear-gradient(150deg,#a9afe6,#7078c2); }
  .remote { display:grid; grid-template-columns:repeat(3,1fr); gap:3px; padding:0; aspect-ratio:1/1; border-radius:10px;
    background:#25272e; box-shadow:10px 14px 28px rgba(27,30,69,.45), 2px 3px 0 #23252b, 5px 7px 0 #2b2d35; overflow:hidden;
    transform:perspective(900px) rotateY(-9deg) rotateX(3deg); transform-origin:50% 50%; }
  .remote.three { aspect-ratio:3/2; }
  .key { position:relative; border:0; margin:0; padding:10px 8px; cursor:pointer; color:#e9ecf2; font:inherit; text-align:left;
    background:linear-gradient(180deg,#6a6f7c,#4a4e59); display:flex; flex-direction:column; gap:3px; min-width:0;
    transition:filter .12s; }
  .key.top { box-shadow:inset 0 1px 0 rgba(255,255,255,.22), inset 1px 0 0 rgba(255,255,255,.1); }
  .key.bottom { margin-top:-3px; background:linear-gradient(180deg,#4a4e59,#3c4049); justify-content:flex-end;
    box-shadow:inset 1px 0 0 rgba(255,255,255,.1); }
  .key:hover { filter:brightness(1.12); }
  .key.sel { outline:2px solid #fff; outline-offset:-3px; filter:brightness(1.15); }
  .key .led { width:22%; min-width:14px; height:3px; border-radius:2px; background:#1e2026; align-self:center;
    box-shadow:0 1px 0 rgba(255,255,255,.16); flex:none; }
  .key.top .led { order:-1; margin:4px 0 8px; } .key.bottom .led { order:99; margin:8px 0 4px; }
  .key.flash .led { background:#ffe9e5; box-shadow:0 0 10px 4px #ff5a4d, 0 0 26px 10px rgba(240,53,43,.55); }
  .key .num { font-size:18px; font-weight:600; line-height:1; opacity:.95; text-align:center; width:100%; }
  .key.bottom .num { order:98; margin-top:3px; }
  .key .line { font-size:11px; line-height:1.25; opacity:.86; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;
    text-align:center; width:100%; }
  .key .line b { font-weight:600; opacity:.75; }
  .hint { margin-top:14px; font-size:13px; color:var(--secondary-text-color,#727272); min-height:36px; }
  .hint strong { color:var(--primary-text-color,#212121); }
  .copy { display:flex; align-items:center; gap:8px; flex-wrap:wrap; margin-top:10px; font-size:13px;
    color:var(--secondary-text-color,#727272); }
  .copysel { font:inherit; font-size:13px; padding:6px 8px; border-radius:8px; border:1px solid var(--divider-color,#ccc);
    background:var(--card-background-color,#fff); color:var(--primary-text-color,#212121); }
  .editor h2 { font-size:20px; font-weight:500; margin:0 0 12px; display:flex; align-items:baseline; gap:12px; }
  .status { font-size:13px; font-weight:400; color:var(--secondary-text-color,#727272); }
  .status.err { color:var(--error-color,#db4437); }
  .card { background:var(--card-background-color,#fff); border:1px solid var(--divider-color,#e0e0e0); border-radius:12px;
    padding:14px 16px 16px; margin-bottom:14px; }
  .card h3 { font-size:15px; font-weight:500; margin:0 0 10px; }
  .kinds { display:flex; gap:6px; flex-wrap:wrap; }
  .kind { border:1px solid var(--divider-color,#ddd); background:transparent; color:inherit; border-radius:8px; padding:7px 13px;
    font:inherit; font-size:14px; cursor:pointer; }
  .kind.on { background:var(--primary-color,#03a9f4); border-color:var(--primary-color,#03a9f4); color:var(--text-primary-color,#fff); }
  .kinds.extra { margin-top:8px; }
  .kind.more { border-style:dashed; }
  .target { margin-top:12px; }
  .label { font-size:12px; color:var(--secondary-text-color,#727272); margin-bottom:6px; }
  .chips { display:flex; gap:6px; flex-wrap:wrap; margin-bottom:8px; }
  .chip { display:inline-flex; align-items:center; gap:6px; background:var(--secondary-background-color,#eee); border-radius:999px;
    padding:4px 6px 4px 12px; font-size:13px; max-width:100%; }
  .chip span { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  .chip button { border:0; background:none; cursor:pointer; color:inherit; font-size:16px; line-height:1; padding:2px 5px; border-radius:50%; }
  .warn { font-size:13px; color:var(--error-color,#db4437); margin:2px 0 8px; }
  .note { font-size:12px; color:var(--secondary-text-color,#727272); margin-top:8px; }
  input.search { width:100%; padding:9px 12px; border-radius:8px; border:1px solid var(--divider-color,#ccc);
    background:var(--card-background-color,#fff); color:inherit; font:inherit; font-size:14px; }
  .results { margin-top:6px; max-height:230px; overflow:auto; border:1px solid var(--divider-color,#e0e0e0); border-radius:8px; }
  .results:empty { display:none; }
  .res { display:flex; justify-content:space-between; gap:12px; width:100%; border:0; background:none; color:inherit; font:inherit;
    font-size:14px; text-align:left; padding:8px 12px; cursor:pointer; }
  .res:hover { background:var(--secondary-background-color,#f0f0f0); }
  .res small { color:var(--secondary-text-color,#727272); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .empty { padding:8px 12px; font-size:13px; color:var(--secondary-text-color,#727272); }
  .msg { padding:40px 0; color:var(--secondary-text-color,#727272); }
`;

function el(tag, props, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== false && value != null) node.setAttribute(key, value);
  }
  for (const child of children.flat()) {
    if (child == null || child === false) continue;
    node.append(child.nodeType ? child : document.createTextNode(String(child)));
  }
  return node;
}

class SonoffR5Panel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._remotes = null;
    this._kinds = {};
    this._more = {};
    this._remoteId = null;
    this._button = 1;
    this._draft = null;      // { short:{kind,entities}, double:…, hold:… } of the open button
    this._status = null;     // { text, error }
    this._lastPress = null;
    this._query = {};
    this._error = null;
    this._saveTimer = null;
    this._flashTimer = null;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._start();
  }
  set narrow(_v) {}
  set route(_v) {}
  set panel(_v) {}

  get _t() {
    const lang = ((this._hass && this._hass.language) || "en").toLowerCase();
    return lang.startsWith("ro") ? TEXT.ro : TEXT.en;
  }

  disconnectedCallback() {
    if (this._unsub) { this._unsub.then((u) => u && u()).catch(() => {}); this._unsub = null; }
    clearTimeout(this._saveTimer);
    clearTimeout(this._flashTimer);
  }

  async _start() {
    this._render();
    try {
      const data = await this._hass.callWS({ type: "sonoff_r5/remotes" });
      this._remotes = data.remotes;
      this._kinds = data.kinds;
      const wanted = new URLSearchParams(window.location.search).get("remote");
      const found = this._remotes.find((r) => r.subentry_id === wanted) || this._remotes[0];
      this._remoteId = found ? found.subentry_id : null;
      this._openButton(1);
    } catch (err) {
      this._error = (err && err.message) || String(err);
    }
    this._render();
    try {
      this._unsub = this._hass.connection.subscribeEvents((ev) => this._onPress(ev.data), "sonoff_r5_press");
    } catch (_err) { /* live highlight is optional */ }
  }

  get _remote() {
    return (this._remotes || []).find((r) => r.subentry_id === this._remoteId) || null;
  }

  _mapping(button, press) {
    const remote = this._remote;
    return remote ? remote.mappings.find((m) => m.button === button && m.action === press) : null;
  }

  _openButton(button) {
    this._button = button;
    this._draft = {};
    for (const press of PRESSES) {
      const m = this._mapping(button, press);
      const kind = m ? (m.kind === "scene" || m.kind === "script" ? "turn_on" : m.kind) : "none";
      this._draft[press] = { kind, entities: m ? [...m.entities] : [] };
    }
    this._status = null;
    this._query = {};
    this._more = {};
  }

  _allowed(kind, entityId) {
    const domains = this._kinds[kind] || [];
    return domains.includes(entityId.split(".")[0]);
  }

  _setKind(press, kind) {
    const d = this._draft[press];
    d.kind = kind;
    // keep only what the new action can control
    d.entities = d.entities.filter((e) => this._allowed(kind, e));
    this._query[press] = "";
    this._changed();
  }

  _name(entityId) {
    const state = this._hass.states[entityId];
    return (state && state.attributes.friendly_name) || entityId;
  }

  _problem(press) {
    const d = this._draft[press];
    if (d.kind === "none") return null;
    if (!d.entities.length) return this._t.needTarget;
    if (d.entities.some((e) => !this._allowed(d.kind, e))) return this._t.wrongTarget;
    return null;
  }

  _changed() {
    this._render();
    clearTimeout(this._saveTimer);
    if (PRESSES.some((p) => this._problem(p))) return;
    this._saveTimer = setTimeout(() => this._save(), 250);
  }

  async _save() {
    const subentryId = this._remoteId;
    const button = this._button;
    const actions = {};
    for (const press of PRESSES) actions[press] = { kind: this._draft[press].kind, entities: this._draft[press].entities };
    try {
      const result = await this._hass.callWS({ type: "sonoff_r5/set_button", subentry_id: subentryId, button, actions });
      const remote = this._remotes.find((r) => r.subentry_id === subentryId);
      if (remote) remote.mappings = result.mappings;
      this._status = { text: this._t.saved };
    } catch (err) {
      this._status = { text: `${this._t.saveError}: ${(err && err.message) || err}`, error: true };
    }
    this._render();
  }

  async _copyFrom(fromId) {
    const t = this._t;
    const target = this._remote;
    const source = this._remotes.find((r) => r.subentry_id === fromId);
    if (!target || !source) return;
    const question = t.copyConfirm.replace("{to}", target.name).replace("{from}", source.name);
    if (!window.confirm(question)) return;
    try {
      const result = await this._hass.callWS({
        type: "sonoff_r5/copy", from_subentry_id: source.subentry_id, to_subentry_id: target.subentry_id,
      });
      target.mappings = result.mappings;
      this._openButton(this._button);
      this._status = { text: t.copied };
    } catch (err) {
      this._status = { text: `${t.saveError}: ${(err && err.message) || err}`, error: true };
    }
    this._render();
  }

  _onPress(data) {
    const remote = this._remote;
    if (!remote || data.remote_id !== remote.remote_id) return;
    const button = Number(String(data.subtype).replace("button_", ""));
    this._lastPress = { button, type: data.type };
    this._flash = button;
    clearTimeout(this._flashTimer);
    this._flashTimer = setTimeout(() => { this._flash = null; this._render(); }, 1400);
    this._render();
  }

  _navigate(path) {
    history.pushState(null, "", path);
    window.dispatchEvent(new CustomEvent("location-changed", { bubbles: true, composed: true }));
  }

  _render() {
    const t = this._t;
    const root = this.shadowRoot;
    const keep = root.activeElement && root.activeElement.dataset ? root.activeElement.dataset.search : null;
    const caret = keep ? root.activeElement.selectionStart : 0;

    const wrap = el("div", { class: "wrap" },
      el("div", { class: "top" },
        el("button", { class: "back", onclick: () => this._navigate("/config/integrations/integration/sonoff_r5") }, `‹ ${t.back}`)),
      el("h1", {}, t.title),
      el("div", { class: "sub" }, t.subtitle));

    if (this._error) wrap.append(el("div", { class: "msg" }, `${t.loadError}: ${this._error}`));
    else if (this._remotes && !this._remotes.length) wrap.append(el("div", { class: "msg" }, t.noRemotes));
    else if (this._remote) {
      if (this._remotes.length > 1) {
        wrap.append(el("div", { class: "tabs" }, this._remotes.map((r) =>
          el("button", {
            class: `tab${r.subentry_id === this._remoteId ? " on" : ""}`,
            onclick: () => { this._remoteId = r.subentry_id; this._lastPress = null; this._openButton(1); this._render(); },
          }, r.name))));
      }
      wrap.append(el("div", { class: "grid" }, this._renderStage(), this._renderEditor()));
    }

    root.replaceChildren(el("style", {}, STYLE), wrap);
    if (keep) {
      const input = root.querySelector(`input[data-search="${keep}"]`);
      if (input) { input.focus(); try { input.setSelectionRange(caret, caret); } catch (_e) { /* ignore */ } }
    }
  }

  _renderStage() {
    const t = this._t;
    const remote = this._remote;
    const rows = remote.buttons > 3 ? 2 : 1;
    const keys = [];
    for (let button = 1; button <= remote.buttons; button += 1) {
      const row = button <= 3 ? "top" : "bottom";
      const lines = PRESSES.map((press) => {
        const m = this._mapping(button, press);
        if (!m) return null;
        const what = MORE_KINDS.includes(m.kind) ? `${t[m.kind]}: ` : "";
        return el("div", { class: "line" }, el("b", {}, `${t[`${press}S`]} `), what, m.entities.map((e) => this._name(e)).join(", "));
      });
      const parts = [el("div", { class: "led" }), el("div", { class: "num" }, button), ...lines];
      keys.push(el("button", {
        class: `key ${row}${button === this._button ? " sel" : ""}${this._flash === button ? " flash" : ""}`,
        title: `${t.button} ${button}`,
        onclick: () => { this._openButton(button); this._render(); },
      }, parts));
    }
    const press = this._lastPress;
    return el("div", { class: "stage" },
      el("div", { class: "wall" }, el("div", { class: `remote${rows === 1 ? " three" : ""}` }, keys)),
      el("div", { class: "hint" }, press
        ? [`${t.pressed}: `, el("strong", {}, `${t.button} ${press.button} · ${t[`${press.type}S`] || press.type}`)]
        : t.pressHint),
      this._renderCopy());
  }

  _renderCopy() {
    const t = this._t;
    const others = this._remotes.filter((r) => r.subentry_id !== this._remoteId && r.mappings.length);
    if (!others.length) return null;
    const select = el("select", { class: "copysel", "aria-label": t.copyFrom },
      others.map((r) => el("option", { value: r.subentry_id }, r.name)));
    return el("div", { class: "copy" },
      el("span", {}, t.copyFrom), select,
      el("button", { class: "kind", onclick: () => this._copyFrom(select.value) }, t.copy));
  }

  _renderEditor() {
    const t = this._t;
    const cards = PRESSES.map((press) => {
      const d = this._draft[press];
      const showMore = this._more[press] != null ? this._more[press] : MORE_KINDS.includes(d.kind);
      const card = el("div", { class: "card" },
        el("h3", {}, t[press]),
        el("div", { class: "kinds" },
          KINDS.map((kind) => el("button", {
            class: `kind${d.kind === kind ? " on" : ""}`,
            onclick: () => this._setKind(press, kind),
          }, t[kind])),
          el("button", {
            class: `kind more${showMore ? " open" : ""}`,
            onclick: () => { this._more[press] = !showMore; this._render(); },
          }, `${t.more} ${showMore ? "▴" : "▾"}`)),
        showMore ? el("div", { class: "kinds extra" }, MORE_KINDS.map((kind) => el("button", {
          class: `kind${d.kind === kind ? " on" : ""}`,
          onclick: () => this._setKind(press, kind),
        }, t[kind]))) : null);
      if (d.kind !== "none") {
        const problem = this._problem(press);
        const query = (this._query[press] || "").trim().toLowerCase();
        let results = [];
        if (query || !d.entities.length) {
          const matches = Object.values(this._hass.states).filter((s) => {
            if (!this._allowed(d.kind, s.entity_id) || d.entities.includes(s.entity_id)) return false;
            const name = (s.attributes.friendly_name || "").toLowerCase();
            return name.includes(query) || s.entity_id.includes(query);
          }).sort((a, b) => this._name(a.entity_id).localeCompare(this._name(b.entity_id))).slice(0, 60);
          results = matches.length
            ? matches.map((s) => el("button", {
                class: "res",
                onclick: () => { d.entities.push(s.entity_id); this._query[press] = ""; this._changed(); },
              }, el("span", {}, this._name(s.entity_id)), el("small", {}, s.entity_id)))
            : [el("div", { class: "empty" }, t.noMatch)];
        }
        card.append(el("div", { class: "target" },
          el("div", { class: "label" }, t.controls),
          d.entities.length ? el("div", { class: "chips" }, d.entities.map((entity) =>
            el("span", { class: "chip", title: entity }, el("span", {}, this._name(entity)),
              el("button", {
                title: t.remove, "aria-label": t.remove,
                onclick: () => { d.entities = d.entities.filter((e) => e !== entity); this._changed(); },
              }, "×")))) : null,
          problem ? el("div", { class: "warn" }, problem) : null,
          el("input", {
            class: "search", type: "search", "data-search": press,
            placeholder: BRIGHTNESS.includes(d.kind) ? t.searchLight : d.kind.startsWith("cover_") ? t.searchCover : t.search, value: this._query[press] || "",
            oninput: (ev) => { this._query[press] = ev.target.value; this._render(); },
          }),
          el("div", { class: "results" }, results),
          d.kind === "turn_on" ? el("div", { class: "note" }, t.onHint) : null,
          press === "hold" && BRIGHTNESS.includes(d.kind) ? el("div", { class: "note" }, t.holdHint) : null));
      }
      return card;
    });
    const status = this._status;
    return el("div", { class: "editor" },
      el("h2", {}, `${t.button} ${this._button}`,
        status ? el("span", { class: `status${status.error ? " err" : ""}` }, status.text) : null),
      cards);
  }
}

if (!customElements.get("sonoff-r5-panel")) customElements.define("sonoff-r5-panel", SonoffR5Panel);
