/* Settings page of the Sécurité maison integration. */
const LEVELS = {
  off: { name: "Rien", icon: "mdi:bell-off-outline", help: "Aucune notification." },
  silent: { name: "Discrète", icon: "mdi:bell-sleep-outline", help: "Arrive sans faire de bruit." },
  normal: { name: "Normale", icon: "mdi:bell-outline", help: "Sonne comme une notification classique." },
  critical: { name: "Critique", icon: "mdi:bell-ring", help: "Sonne même si le téléphone est en silencieux." },
};
const MODES = {
  disarmed: ["Désactivée", "mdi:shield-off-outline"],
  armed_home: ["Présent", "mdi:home-account"],
  armed_away: ["Absent", "mdi:shield-lock"],
  armed_night: ["Nuit", "mdi:weather-night"],
  armed_vacation: ["Vacances", "mdi:airplane"],
  armed_custom_bypass: ["Personnalisée", "mdi:shield-half-full"],
  always: ["Alerte", "mdi:bell"],
};
const ICONS = {
  person: "mdi:account", vehicle: "mdi:car", "non-motor_vehicle": "mdi:bicycle", pet: "mdi:paw", animal: "mdi:paw",
  visitor: "mdi:doorbell", package: "mdi:package-variant", face: "mdi:face-recognition", cry: "mdi:baby-face-outline",
  tamper: "mdi:alert-octagon-outline",
};
const DAYS = [["L", "Lundi"], ["M", "Mardi"], ["M", "Mercredi"], ["J", "Jeudi"], ["V", "Vendredi"], ["S", "Samedi"], ["D", "Dimanche"]];
const PAUSES = [["30 min", 30], ["1 h", 60], ["8 h", 480], ["Sans limite", null]];
const COOLDOWNS = [[0, "Aucun délai"], [1, "1 min"], [2, "2 min"], [5, "5 min"], [10, "10 min"], [30, "30 min"], [60, "1 h"]];
const TABS = [["cameras", "Caméras"], ["lights", "Éclairage"], ["alarm", "Alarme"], ["smoke", "Fumée"], ["presence", "Présence"], ["devices", "Appareils"], ["history", "Journal"], ["settings", "Réglages"]];
const DEVICES = ["light", "switch", "siren", "remote", "media_player", "fan", "input_boolean", "scene", "script"];
const TYPES = {
  light: "lumière", switch: "prise ou interrupteur", siren: "sirène", remote: "télécommande", media_player: "lecteur", fan: "ventilateur",
  input_boolean: "interrupteur virtuel", scene: "scène", script: "script", person: "personne", device_tracker: "téléphone", button: "bouton",
  input_button: "bouton virtuel", cover: "volet",
};

const STYLE = `
  :host { display: block; min-height: 100vh; background: var(--primary-background-color); color: var(--primary-text-color);
    --crit: var(--error-color, #db4437); --norm: var(--primary-color, #03a9f4); --quiet: #7a8794; }
  * { box-sizing: border-box; }
  .bar { display: flex; align-items: center; gap: 8px; height: 56px; padding: 0 12px; position: sticky; top: 0; z-index: 2;
    background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, #fff); font-size: 1.25rem; }
  .bar button { padding: 8px; display: flex; }
  main { max-width: 1900px; margin: 0 auto; padding: 16px 12px 48px; display: grid; gap: 14px; grid-template-columns: minmax(0, 1fr); }
  button, select, input { font: inherit; color: inherit; }
  button { background: none; border: 0; cursor: pointer; }
  button:disabled, select:disabled, input:disabled { opacity: .5; cursor: default; }
  :focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  .card { background: var(--card-background-color, #fff); border: 1px solid var(--divider-color); border-radius: 12px; overflow: hidden; }
  main > .card:not(.status, .warn, .alert, .full, .journal) { width: 100%; max-width: 760px; }
  /* As many cameras side by side as the screen allows. */
  .cameras { display: grid; gap: 12px; align-items: start; grid-template-columns: repeat(auto-fit, minmax(min(100%, 225px), 1fr)); }
  .cameras.blocks { grid-template-columns: repeat(auto-fit, minmax(min(100%, 320px), 1fr)); }
  /* A list of blocks, with the settings of the chosen one beside it. */
  .split { display: grid; gap: 8px; grid-template-columns: minmax(0, 1fr); }
  .split.wide { grid-template-columns: minmax(250px, 340px) minmax(0, 1fr); grid-template-rows: repeat(6, auto) 1fr; column-gap: 16px; }
  .split.wide .detail { grid-column: 2; grid-row: 1 / -1; align-self: start; }
  .step { display: flex; align-items: center; gap: 12px; padding: 0 14px 0 0; }
  .step.on { border-color: var(--primary-color); box-shadow: inset 3px 0 0 var(--primary-color); }
  .step > button:first-child { flex: 1; min-width: 0; min-height: 64px; display: flex; align-items: center; gap: 12px; text-align: left; padding: 10px 0 10px 14px; }
  .step > button:first-child:focus-visible { outline-offset: -3px; }
  .step ha-icon { flex: none; color: var(--secondary-text-color); }
  .step b { font-weight: 500; }
  .detail .head { padding: 16px 18px 12px; }
  .form { padding: 4px 18px 18px; display: grid; gap: 20px 28px; align-items: start; grid-template-columns: repeat(auto-fit, minmax(min(100%, 270px), 1fr)); }
  .form > .full { grid-column: 1 / -1; }
  .form > :not(.full) { max-width: 460px; min-width: 0; }
  .form select, .form .field input { width: 100%; }
  .form .row select, .form .row input { width: auto; }
  .group { display: grid; gap: 12px; }
  .add { position: relative; display: inline-flex; align-items: center; min-height: 36px; padding: 4px 14px; border: 1px dashed var(--secondary-text-color); border-radius: 18px; font-size: .875rem; color: var(--primary-color); }
  .add:focus-within { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  .add select, .form .add select { position: absolute; inset: 0; width: 100%; min-height: 0; height: 100%; opacity: 0; cursor: pointer; }
  .olds { display: grid; gap: 10px 20px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 250px), 1fr)); }
  .journal { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 380px), 1fr)); }
  .journal .item { border-top: 0; border-bottom: 1px solid var(--divider-color); margin-bottom: -1px; }
  .cameras .card { container-type: inline-size; max-width: 760px; width: 100%; }
  .cameras h2, .det > button .grow { overflow-wrap: anywhere; }
  .pad { padding: 14px 16px; }
  .row { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
  .grow { flex: 1; min-width: 0; }
  .muted { color: var(--secondary-text-color); font-size: .875rem; line-height: 1.4; }
  h2 { font-size: 1.1rem; font-weight: 500; margin: 0; }
  .status ha-icon { --mdc-icon-size: 30px; color: var(--success-color, #43a047); }
  .status.paused ha-icon { color: var(--warning-color, #ff9800); }
  .chip { border: 1px solid var(--divider-color); border-radius: 18px; padding: 7px 14px; font-size: .875rem; min-height: 36px; }
  .chip.main { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: transparent; }
  .alert { background: var(--crit); color: #fff; border-color: transparent; }
  .alert .chip { background: #fff; color: #b3261e; border-color: transparent; font-weight: 600; }
  .field { display: grid; gap: 6px; }
  .field > label, .field > .label { font-size: .9375rem; font-weight: 500; }
  .picked { display: flex; flex-wrap: wrap; gap: 8px 6px; align-items: center; }
  .picked > span:not(.add) { display: inline-flex; align-items: center; gap: 4px; padding: 4px 4px 4px 12px; border-radius: 16px; background: var(--secondary-background-color); font-size: .875rem; overflow-wrap: anywhere; }
  .picked > span.gone:not(.add) { color: var(--crit); }
  .picked button { width: 28px; height: 28px; padding: 0; border-radius: 50%; --mdc-icon-size: 16px; }
  input[type=text], input[type=password], input[type=number], input[type=search] { background: var(--secondary-background-color); border: 1px solid var(--divider-color); border-radius: 8px; padding: 8px 10px; min-height: 40px; max-width: 100%; }
  .found { display: grid; border: 1px solid var(--divider-color); border-radius: 8px; max-height: 220px; overflow: auto; }
  .found button { text-align: left; padding: 9px 12px; }
  .found button:hover { background: var(--secondary-background-color); }
  .warn { border-left: 4px solid var(--warning-color, #ff9800); }
  .tabs { display: flex; gap: 4px; overflow-x: auto; }
  .tabs button { padding: 10px 14px; border-radius: 20px; color: var(--secondary-text-color); white-space: nowrap; }
  .tabs button[aria-selected=true] { background: var(--card-background-color); color: var(--primary-text-color); font-weight: 500; box-shadow: inset 0 0 0 1px var(--divider-color); }
  .switch { position: relative; width: 44px; height: 26px; border-radius: 13px; padding: 0; background: var(--quiet); flex: none; }
  .switch::after { content: ""; position: absolute; top: 3px; left: 3px; width: 20px; height: 20px; border-radius: 50%; background: #fff; transition: left .15s; }
  .switch[aria-checked=true] { background: var(--primary-color); }
  .switch[aria-checked=true]::after { left: 21px; }
  .det, .foot { border-top: 1px solid var(--divider-color); }
  .det > button { width: 100%; text-align: left; padding: 12px 16px; display: flex; align-items: center; gap: 12px; }
  .det > button > ha-icon { color: var(--secondary-text-color); flex: none; }
  .badges { display: flex; flex-wrap: wrap; gap: 4px 12px; margin-top: 3px; font-size: .8125rem; color: var(--secondary-text-color); }
  .badges i { font-style: normal; display: inline-flex; align-items: center; gap: 5px; }
  .dot { width: 9px; height: 9px; border-radius: 50%; background: var(--quiet); flex: none; }
  .dot.normal { background: var(--norm); } .dot.critical { background: var(--crit); }
  .edit { padding: 2px 16px 16px; display: grid; gap: 10px; }
  .mode { display: grid; grid-template-columns: 136px 1fr; align-items: center; gap: 6px 12px; }
  .mode > span { display: flex; align-items: center; gap: 8px; font-size: .9375rem; }
  .mode > span ha-icon { --mdc-icon-size: 20px; color: var(--secondary-text-color); }
  .now { font-size: .75rem; color: var(--secondary-text-color); }
  .seg { display: grid; grid-template-columns: repeat(4, 1fr); border: 1px solid var(--divider-color); border-radius: 10px; overflow: hidden; }
  .seg button { min-height: 40px; padding: 4px 2px; font-size: .8125rem; border-left: 1px solid var(--divider-color); }
  .seg button:first-child { border-left: 0; }
  .seg button:focus-visible { outline-offset: -3px; }
  .seg button[aria-checked=true] { font-weight: 600; background: var(--secondary-background-color); box-shadow: inset 0 -3px 0 var(--quiet); }
  .seg button.normal[aria-checked=true] { box-shadow: inset 0 -3px 0 var(--norm); }
  .seg button.critical[aria-checked=true] { background: var(--crit); color: #fff; box-shadow: none; }
  @container (max-width: 520px) { .mode { grid-template-columns: 1fr; } }
  /* Narrow column: the four levels go on two lines. */
  @container (max-width: 285px) {
    .seg { grid-template-columns: repeat(2, 1fr); }
    .seg button:nth-child(3) { border-left: 0; }
    .seg button:nth-child(n+3) { border-top: 1px solid var(--divider-color); }
  }
  select, input[type=time] { background: var(--secondary-background-color); border: 1px solid var(--divider-color); border-radius: 8px; padding: 8px; min-height: 40px; max-width: 100%; }
  .days { display: flex; gap: 4px; width: 276px; max-width: 100%; }
  .days button { flex: 0 1 36px; min-width: 0; aspect-ratio: 1; border-radius: 50%; border: 1px solid var(--divider-color); font-size: .8125rem; padding: 0; }
  .days button[aria-pressed=true] { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: transparent; }
  .item { display: flex; gap: 12px; padding: 12px 16px; border-top: 1px solid var(--divider-color); align-items: center; }
  .item:first-child { border-top: 0; }
  .shot { width: 112px; aspect-ratio: 16/9; border-radius: 8px; object-fit: cover; background: var(--secondary-background-color); display: grid; place-items: center; flex: none; color: var(--secondary-text-color); overflow: hidden; }
  a.shot img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .bad { color: var(--crit); font-size: .875rem; }
  .toast { position: fixed; bottom: 20px; left: 50%; transform: translateX(-50%); max-width: calc(100vw - 24px); padding: 12px 18px; border-radius: 8px; z-index: 3;
    background: var(--primary-text-color); color: var(--primary-background-color); }
`;

/* h("div.card", { onclick }, child, ...): small element builder. */
const h = (spec, props = {}, ...children) => {
  const [tag, ...classes] = spec.split(".");
  const node = document.createElement(tag);
  if (classes.length) node.className = classes.join(" ");
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value === true) node.setAttribute(key, "");
    else if (value !== false && value !== undefined && value !== null) node.setAttribute(key, value);
  }
  node.append(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
  return node;
};
const icon = (name) => h("ha-icon", { icon: name });

class AlertesCamerasPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._tab = "cameras";
    this._open = new Set();
    this.shadowRoot.addEventListener("focusout", () => setTimeout(() => this._late && this._render()));
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (this._child) this._child.hass = hass;
    if (first && this.isConnected) this._subscribe();
    /* Names and states of the chosen devices are shown on these pages. */
    if (this._shown?.some((id) => this._states[id] !== hass.states[id])) this._render();
  }

  set narrow(narrow) {
    if (narrow === this._narrow) return;
    this._narrow = narrow;
    if (this._child) this._child.narrow = narrow;
    this._render();
  }

  connectedCallback() {
    if (this._hass) this._subscribe();
    this._render();
  }

  disconnectedCallback() {
    this._wanted = false;
    this._unsub?.then((unsub) => unsub()).catch(() => {});
    this._unsub = undefined;
  }

  _subscribe() {
    if (this._unsub) return;
    this._unsub = this._hass.connection.subscribeMessage((data) => {
      this._data = data;
      this._render();
    }, { type: "alertes_cameras/subscribe" });
    this._unsub.catch((err) => {
      this._unsub = undefined;
      this._error = err.message || "Connexion impossible";
      this._render();
    });
  }

  async _call(type, values) {
    try {
      return await this._hass.callWS({ type: `alertes_cameras/${type}`, ...values });
    } catch (err) {
      this._toast(`Erreur : ${err.message || err.code}`);
      this._render();
      return undefined;
    }
  }

  _toast(text) {
    clearTimeout(this._toastTimer);
    this._message = text;
    this._render();
    this._toastTimer = setTimeout(() => { this._message = undefined; this._render(); }, 6000);
  }

  get _locked() { return !this._hass?.user?.is_admin; }

  _render() {
    /* Do not take away a field that is being edited. */
    const active = this.shadowRoot.activeElement;
    if (active && (active.tagName === "SELECT" || active.tagName === "INPUT")) {
      this._late = true;
      return;
    }
    this._late = false;
    this._shown = [];
    this._states = this._hass?.states || {};
    /* The simulation has its own element, kept outside of what is drawn again. */
    if (this._tab !== "presence" && this._child) { this._child.remove(); this._child = undefined; }
    const key = active?.dataset?.key;
    const data = this._data;
    const scroll = this.shadowRoot.querySelector(".tabs")?.scrollLeft;
    const page = !data
      ? [h("p.muted", {}, this._error || "Chargement…")]
      : [...this._ringing(data), this._status(data), ...this._warnings(data), this._tabBar(), ...(this._tab === "presence" ? this._presence_tab() : this[`_${this._tab}`](data))];
    this.shadowRoot.replaceChildren(
      h("style", {}, STYLE),
      h("div.bar", {},
        this._narrow && h("button", {
          "aria-label": "Menu", "data-key": "menu",
          onclick: () => this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true })),
        }, icon("mdi:menu")),
        "Sécurité maison"),
      h("main", {}, ...page),
      ...(this._message ? [h("div.toast", { role: "status" }, this._message)] : []),
    );
    if (scroll) this.shadowRoot.querySelector(".tabs").scrollLeft = scroll;
    if (key) [...this.shadowRoot.querySelectorAll("[data-key]")].find((n) => n.dataset.key === key)?.focus({ preventScroll: true });
  }

  _switch(key, on, label, change) {
    return h("button.switch", {
      role: "switch", "aria-checked": String(on), "aria-label": label, "data-key": key, disabled: this._locked, onclick: () => change(!on),
    });
  }

  _select(key, label, options, value, change) {
    const select = h("select", { "aria-label": label, "data-key": key, disabled: this._locked },
      options.map(([id, name]) => h("option", { value: String(id), selected: String(id) === String(value) }, name)));
    select.addEventListener("change", () => { const v = select.value; select.blur(); change(v); });
    return select;
  }

  /* ---------- Top of the page ---------- */

  _time(iso, options) { return new Intl.DateTimeFormat("fr", { timeZone: this._zone(), ...options }).format(new Date(iso)); }

  _zone() { return this._hass.locale?.time_zone === "server" ? this._hass.config.time_zone : undefined; }

  _status(data) {
    let title = "Les alertes des caméras sont actives";
    let detail = data.alarm ? `Alarme : ${(MODES[data.mode] || ["état inconnu"])[0].toLowerCase()}` : "Sans lien avec une alarme";
    if (data.paused) {
      title = "Les alertes des caméras sont en pause";
      detail = data.paused_until === "forever" ? "Jusqu'à ce que tu les réactives"
        : `Reprise ${this._time(data.paused_until, { weekday: "long", hour: "2-digit", minute: "2-digit" })}`;
    }
    const buttons = data.paused
      ? [h("button.chip.main", { "data-key": "resume", disabled: this._locked, onclick: () => this._call("pause", { minutes: 0 }) }, "Réactiver")]
      : [h("span.muted", {}, "Pause :"), ...PAUSES.map(([name, minutes]) => h("button.chip", {
        "data-key": `pause${minutes}`, disabled: this._locked, onclick: () => this._call("pause", { minutes }),
      }, name))];
    return h(data.paused ? "div.card.pad.row.status.paused" : "div.card.pad.row.status", {},
      icon(data.paused ? "mdi:pause-circle" : "mdi:shield-check"),
      h("div.grow", { style: "min-width:200px" }, h("h2", {}, title), h("div.muted", {}, detail)),
      h("div.row", { style: "gap:6px" }, buttons));
  }

  _warnings(data) {
    const list = [];
    const go = (text, label, tab = "settings") => h("div.card.pad.warn.row", {}, h("div.grow", {}, text),
      label && this._tab !== tab && h("button.chip", { "data-key": `go${tab}`, onclick: () => { this._tab = tab; this._render(); } }, label));
    if (this._locked) list.push(go("Seul un administrateur de Home Assistant peut changer ces réglages."));
    if (!data.phones.some((p) => p.selected)) list.push(go("Aucun téléphone choisi : aucune alerte ne sera envoyée.", "Choisir"));
    if (!data.alarm_available) list.push(go("L'alarme ne répond pas. Les alertes suivent son dernier état connu, ou le niveau le plus fort s'il est inconnu.", "Voir"));
    if (data.routines.watch.enabled) {
      const bad = data.devices.filter((d) => d.watched);
      const names = (list) => (list.length > 4 ? `${list.length} appareils` : list.map((d) => d.name).join(", "));
      const lost = bad.filter((d) => d.long), low = bad.filter((d) => d.low);
      const text = [lost.length && `Ne répond plus : ${names(lost)}.`, low.length && `Pile faible : ${names(low)}.`].filter(Boolean).join(" ");
      if (text) list.push(go(text, "Voir", "devices"));
    }
    return list;
  }

  _tabBar() {
    return h("div.tabs", { role: "tablist" }, TABS.map(([id, name]) => h("button", {
      role: "tab", "aria-selected": String(id === this._tab), "data-key": `tab${id}`, onclick: () => { this._tab = id; this._render(); },
    }, name)));
  }

  /* ---------- Cameras ---------- */

  _cameras(data) {
    if (!data.cameras.length) {
      return [h("div.card.pad", {}, h("h2", {}, "Aucune caméra trouvée"),
        h("p.muted", {}, "Ajoute d'abord tes caméras avec l'intégration Reolink de Home Assistant. Elles apparaîtront ici toutes seules."))];
    }
    return [h("div.cameras", {}, data.cameras.map((camera) => this._camera(data, camera)))];
  }

  _camera(data, camera) {
    const change = (changes) => this._call("camera", { camera: camera.id, changes });
    const card = h("div.card", {}, h("div.pad.row", { style: "flex-wrap:nowrap" }, icon("mdi:cctv"),
      h("div.grow", {}, h("h2", {}, camera.name), !camera.enabled && h("div.muted", {}, "Aucune alerte pour cette caméra")),
      this._switch(`on${camera.id}`, camera.enabled, `Alertes de ${camera.name}`, (enabled) => change({ enabled }))));
    if (!camera.enabled) return card;
    card.append(...camera.detections.map((d) => this._detection(data, d)));
    const foot = h("div.foot.pad.row", {},
      this._switch(`photo${camera.id}`, camera.photo && !!camera.photo_entity, `Photo de ${camera.name}`, (photo) => change({ photo })),
      h("span", {}, "Joindre une photo"));
    if (camera.photo && camera.photo_options.length > 1) {
      foot.append(this._select(`src${camera.id}`, "Image utilisée", camera.photo_options.map((o) => [o.entity_id, o.name]), camera.photo_entity,
        (photo_entity) => change({ photo_entity })));
    }
    foot.append(h("span.grow"), h("button.chip", {
      "data-key": `try${camera.id}`, "aria-label": `Tester ${camera.name}`, onclick: () => this._testCamera(camera),
      disabled: this._locked || this._testing === camera.id || !data.phones.some((p) => p.selected),
    }, this._testing === camera.id ? "Envoi…" : "Tester"));
    if (data.cameras.length > 1) {
      foot.append(h("button.chip", {
        "data-key": `copy${camera.id}`, disabled: this._locked,
        onclick: () => {
          if (this._copying !== camera.id) { this._copying = camera.id; this._render(); return; }
          this._copying = undefined;
          this._call("copy", { camera: camera.id }).then((r) => r !== undefined && this._toast("Réglages copiés sur les autres caméras"));
        },
      }, this._copying === camera.id ? "Remplacer les réglages des autres ?" : "Copier sur les autres caméras"));
    }
    card.append(foot);
    return card;
  }

  _detection(data, d) {
    const open = this._open.has(d.id);
    const change = (changes) => this._call("rule", { detection: d.id, changes });
    const active = data.modes.filter((m) => d.levels[m] !== "off");
    const same = data.modes.length > 1 && active.length === data.modes.length && new Set(active.map((m) => d.levels[m])).size === 1;
    const badges = same ? [h("i", {}, h(`span.dot.${d.levels[active[0]]}`), `Toujours : ${LEVELS[d.levels[active[0]]].name.toLowerCase()}`)] : active.map((m) => h("i", {}, h(`span.dot.${d.levels[m]}`),
      m === "always" ? LEVELS[d.levels[m]].name : `${MODES[m][0]} : ${LEVELS[d.levels[m]].name.toLowerCase()}`));
    if (active.length && d.schedule.enabled) badges.push(h("i", {}, `${d.schedule.start} – ${d.schedule.end}`));
    const box = h("div.det", {}, h("button", {
      "aria-expanded": String(open), "data-key": `det${d.id}`,
      onclick: () => { this._open[open ? "delete" : "add"](d.id); this._render(); },
    }, icon(ICONS[d.kind] || "mdi:motion-sensor"),
    h("div.grow", {}, d.name, h("div.badges", {}, badges.length ? badges : "Pas d'alerte")),
    icon(open ? "mdi:chevron-up" : "mdi:chevron-down")));
    if (!open) return box;

    const edit = h("div.edit", {});
    if (data.alarm) edit.append(h("div.muted", {}, "Quand l'alarme est :"));
    for (const mode of data.modes) {
      const [name, image] = MODES[mode];
      edit.append(h("div.mode", {},
        h("span", {}, icon(image), h("span", {}, name, data.alarm && mode === data.mode && h("div.now", {}, "en ce moment"))),
        h("div.seg", { role: "radiogroup", "aria-label": `${d.name}, ${name}` }, Object.entries(LEVELS).map(([level, info]) => h(`button.${level}`, {
          role: "radio", "aria-checked": String(d.levels[mode] === level), title: info.help, "data-key": `${d.id}${mode}${level}`,
          disabled: this._locked, onclick: () => change({ levels: { [mode]: level } }),
        }, info.name)))));
    }
    const s = d.schedule;
    edit.append(h("div.row", {}, this._switch(`sch${d.id}`, s.enabled, "Limiter à certaines heures", (enabled) => change({ schedule: { enabled } })),
      h("span", {}, "Seulement à certaines heures")));
    if (s.enabled) {
      const time = (field, label) => {
        const input = h("input", { type: "time", value: s[field], "aria-label": label, "data-key": `${d.id}${field}`, disabled: this._locked });
        input.addEventListener("blur", () => { if (input.value && input.value !== s[field]) change({ schedule: { [field]: input.value } }); });
        input.addEventListener("keydown", (ev) => { if (ev.key === "Enter") input.blur(); });
        return input;
      };
      edit.append(h("div.row", {}, "De", time("start", "Début"), "à", time("end", "Fin"),
        h("div.days", {}, DAYS.map(([short, name], i) => h("button", {
          "aria-pressed": String(s.days.includes(i)), "aria-label": name, title: name, "data-key": `${d.id}day${i}`, disabled: this._locked,
          onclick: () => change({ schedule: { days: s.days.includes(i) ? s.days.filter((x) => x !== i) : [...s.days, i].sort() } }),
        }, short)))));
      if (s.start > s.end) edit.append(h("div.muted", {}, "La fin est le lendemain matin. Le jour coché est celui du début."));
      if (!s.days.length) edit.append(h("div.bad", {}, "Aucun jour coché : aucune alerte ne partira."));
    }
    const delays = COOLDOWNS.some(([v]) => v === d.cooldown) ? COOLDOWNS : [...COOLDOWNS, [d.cooldown, `${d.cooldown} min`]];
    edit.append(h("div.row", {}, h("span", {}, "Attendre entre deux alertes :"),
      this._select(`cd${d.id}`, "Délai entre deux alertes", delays, d.cooldown, (v) => change({ cooldown: Number(v) }))));
    box.append(edit);
    return box;
  }

  /* ---------- Alarm and smoke ---------- */

  _ringing(data) {
    const text = { siren: "L'alarme sonne", smoke: "Fumée : les sirènes et les lumières sont en marche" };
    return data.routines.ringing.map((block) => h("div.card.pad.alert.row", { role: "alert" }, icon("mdi:alarm-light"),
      h("div.grow", {}, text[block]),
      h("button.chip", { "data-key": `stop${block}`, disabled: this._locked, onclick: () => this._call("stop", { block }) }, "Arrêter")));
  }

  _name(id) { return this._hass.states[id]?.attributes.friendly_name?.trim() || id; }

  _set(block, changes) { return this._call("routine", { block, changes }); }

  /* A list of devices with no limit: chips, then a menu to add one more. */
  _picker(block, field, label, domains, { help, filter } = {}) {
    const value = this._data.routines[block][field];
    this._shown.push(...value);
    const states = Object.values(this._hass.states).filter((s) => {
      const domain = s.entity_id.split(".")[0];
      return domains.includes(domain) && !value.includes(s.entity_id) && (!filter || filter(s));
    });
    const count = {};
    states.forEach((s) => { const n = this._name(s.entity_id); count[n] = (count[n] || 0) + 1; });
    const text = (s) => {
      const name = this._name(s.entity_id);
      const type = domains.length > 1 && TYPES[s.entity_id.split(".")[0]];
      return `${name}${type ? ` (${type})` : ""}${count[name] > 1 ? ` – ${s.entity_id}` : ""}`;
    };
    const options = states.map((s) => [s.entity_id, text(s)]).sort((a, b) => a[1].localeCompare(b[1], "fr"));
    return h("div.field", {}, h("div.label", {}, label), help && h("div.muted", {}, help),
      h("div.picked", {}, value.map((id) => {
        const gone = !this._hass.states[id] || this._hass.states[id].state === "unavailable";
        return h(gone ? "span.gone" : "span", {}, this._name(id), gone && " (ne répond pas)", h("button", {
          "aria-label": `Retirer ${this._name(id)}`, "data-key": `${block}${field}${id}`, disabled: this._locked,
          onclick: () => this._set(block, { [field]: value.filter((v) => v !== id) }),
        }, icon("mdi:close")));
      }), this._add(`${block}${field}`, label, options, (id) => this._set(block, { [field]: [...value, id] })),
      !value.length && !options.length && h("div.muted", {}, "Aucun appareil de ce type dans Home Assistant.")));
  }

  /* A small button that opens the menu of the phone or of the browser. */
  _add(key, label, options, change) {
    if (!options.length) return null;
    return h("span.add", {}, "+ Ajouter", this._select(key, `Ajouter : ${label}`, [["", "Choisir…"], ...options], "", (id) => id && change(id)));
  }

  _check(block, field, label) {
    const on = this._data.routines[block][field];
    return h("div.row", { style: "flex-wrap:nowrap" }, this._switch(`${block}${field}`, on, label, (v) => this._set(block, { [field]: v })), h("span", {}, label));
  }

  _clock(block, field, label) {
    const value = this._data.routines[block][field];
    const input = h("input", { type: "time", value, "aria-label": label, "data-key": `${block}${field}`, disabled: this._locked });
    input.addEventListener("blur", () => { if (input.value && input.value !== value) this._set(block, { [field]: input.value }); });
    input.addEventListener("keydown", (ev) => { if (ev.key === "Enter") input.blur(); });
    return input;
  }

  _days(block) {
    const days = this._data.routines[block].days;
    return h("div.days", {}, DAYS.map(([short, name], i) => h("button", {
      "aria-pressed": String(days.includes(i)), "aria-label": name, title: name, "data-key": `${block}day${i}`, disabled: this._locked,
      onclick: () => this._set(block, { days: days.includes(i) ? days.filter((x) => x !== i) : [...days, i].sort() }),
    }, short)));
  }

  _choice(block, field, label, options) {
    const value = this._data.routines[block][field];
    const all = options.some(([v]) => v === value) ? options : [...options, [value, String(value)]];
    return h("div.field", {}, h("div.label", {}, label), this._select(`${block}${field}`, label, all, value,
      (v) => this._set(block, { [field]: typeof value === "number" ? Number(v) : v })));
  }

  _level(block) {
    const value = this._data.routines[block].notify;
    return h("div.field", {}, h("div.label", {}, "Notification"), h("div.seg", { role: "radiogroup", "aria-label": "Notification" },
      Object.entries(LEVELS).map(([level, info]) => h(`button.${level}`, {
        role: "radio", "aria-checked": String(value === level), title: info.help, "data-key": `${block}n${level}`, disabled: this._locked,
        onclick: () => this._set(block, { notify: level }),
      }, info.name))));
  }

  /* One line of the list, followed by its settings when it is the chosen one.
     missing: what must be chosen before the block can work. */
  _step({ id, image, title, summary, missing, form }, chosen) {
    const config = this._data.routines[id];
    const toggle = "enabled" in config && this._switch(`en${id}`, config.enabled, title, (enabled) => {
      if (enabled) this._chosen = id;
      this._set(id, { enabled });
    });
    const on = id === chosen;
    const warning = config.enabled && missing;
    return [
      h(on ? "div.card.step.on" : "div.card.step", {}, h("button", {
        "data-key": `op${id}`, "aria-expanded": String(on), "aria-label": `Régler ${title}`,
        onclick: () => { this._chosen = on && this._narrow ? "" : id; this._sure = undefined; this._render(); },
      }, icon(image), h("span", {}, h("b", {}, title), h("div.muted", {}, summary), warning && h("div.bad", {}, "À compléter"))), toggle),
      on && h("div.card.detail", {}, this._narrow ? h("div", { style: "height:14px" }) : h("div.head", {}, h("h2", {}, title)),
        warning && h("div.bad", { style: "padding:0 18px 14px" }, warning), h("div.form", {}, form())),
    ];
  }

  _group(...children) { return h("div.group", {}, children); }

  _try(block, text) {
    const waiting = this._sure === block;
    return h("button.chip", {
      "data-key": `test${block}`, disabled: this._locked, style: "justify-self:start",
      onclick: () => {
        this._sure = waiting ? undefined : block;
        this._render();
        if (waiting) this._call("test_routine", { block }).then((r) => r !== undefined && this._toast("Essai lancé"));
      },
    }, waiting ? "Confirmer l'essai" : text);
  }

  /* What a siren block can start; the same for an intrusion and for smoke. */
  _noise(block) {
    return [
      this._group(this._picker(block, "turn_on", "Sirènes et appareils à allumer", DEVICES, { help: "Autant que tu veux : sirènes, lumières, prises…" }),
        this._check(block, "turn_off", "Les éteindre à la fin"), h("div.muted", {}, "Les vraies sirènes s'arrêtent toujours.")),
      this._picker(block, "blink", "Lumières qui clignotent", ["light", "switch"], { help: "Elles s'éteignent à la fin." }),
      this._group(this._picker(block, "buttons", "Boutons à appuyer", ["button", "input_button"], { help: "Par exemple le bouton qui fait sonner un détecteur de fumée." }),
        this._data.routines[block].buttons.length > 0 && this._choice(block, "presses", "Nombre d'appuis, toutes les 5 secondes",
          [[1, "1"], [2, "2"], [3, "3"], [5, "5"], [10, "10"], [20, "20"]])),
    ];
  }

  _alarm(data) {
    if (!data.alarm) {
      return [h("div.card.pad", {}, h("h2", {}, "Aucune alarme choisie"), h("p.muted", {}, "Choisis ton alarme dans l'onglet Réglages."))];
    }
    const r = data.routines;
    const nobody = !r.common.people.length && "Choisis d'abord qui habite ici, dans le bloc Habitants.";
    const list = (ids) => ids.map((id) => this._name(id)).join(", ");
    const count = (n, one, many) => (n ? `${n} ${n > 1 ? many : one}` : "");
    const join = (...parts) => parts.filter(Boolean).join(", ");
    const modes = data.modes.filter((m) => m !== "disarmed").map((m) => [m, MODES[m][0]]);
    const code = h("input", {
      type: "password", autocomplete: "off", placeholder: r.common.has_code ? "Code enregistré" : "Seulement si ton alarme en demande un",
      "aria-label": "Code de l'alarme", "data-key": "code", disabled: this._locked,
    });
    const saveCode = () => { const v = code.value; if (!v) return; code.value = ""; this._set("common", { code: v }).then((x) => x !== undefined && this._toast("Code enregistré")); };
    code.addEventListener("blur", saveCode);
    code.addEventListener("keydown", (ev) => { if (ev.key === "Enter") code.blur(); });
    const others = r.automations;
    this._shown.push(...others.map((a) => a.entity_id));

    const steps = [
      { id: "common", image: "mdi:account-group", title: "Habitants", summary: list(r.common.people) || "Qui habite ici ?", form: () => [
        this._group(this._picker("common", "people", "Personnes ou téléphones suivis", ["person", "device_tracker"], { help: "Pour savoir quand la maison est vide." }),
          r.common.people.length > 0 && h("div.muted", {}, r.common.people.map((id) => {
            const s = this._hass.states[id]?.state;
            return `${this._name(id)} : ${s === "home" ? "à la maison" : !s || s === "unknown" || s === "unavailable" ? "position inconnue" : "absent"}`;
          }).join(", "))),
        h("div.field", {}, h("div.label", {}, "Code de l'alarme"), code,
          r.common.has_code && h("button.chip", { style: "justify-self:start", "data-key": "nocode", disabled: this._locked, onclick: () => this._set("common", { code: null }) }, "Oublier le code"))] },
      { id: "departure", image: "mdi:exit-run", title: "Départ", missing: nobody,
        summary: join(`Maison vide${r.departure.delay ? ` depuis ${r.departure.delay} min` : ""} : mode Absent`, r.departure.turn_off.length && `éteint ${count(r.departure.turn_off.length, "appareil", "appareils")}`), form: () => [
          this._choice("departure", "delay", "Attendre avant d'activer", [[0, "Tout de suite"], [1, "1 min"], [2, "2 min"], [5, "5 min"], [10, "10 min"], [15, "15 min"]]),
          this._group(this._picker("departure", "turn_off", "Appareils à éteindre", ["light", "switch", "media_player", "fan", "remote", "input_boolean"], { help: "Télé, lumières, prises… Seulement ceux restés allumés. La simulation de présence peut les rallumer ensuite." }),
            r.departure.turn_off.length > 0 && this._try("departure", "Essayer d'éteindre")),
          this._level("departure")] },
      { id: "arrival", image: "mdi:home-import-outline", title: "Arrivée", missing: nobody,
        summary: join("Désactive l'alarme", count(Object.keys(r.arrival.covers).length, "volet", "volets"), r.arrival.turn_on.length && `allume ${count(r.arrival.turn_on.length, "appareil", "appareils")} s'il fait nuit`), form: () => [
          this._arrivalCovers(r.arrival),
          this._picker("arrival", "turn_on", "Lumières à allumer s'il fait nuit", DEVICES, { help: "Après le coucher du soleil. Elles restent allumées quand la simulation de présence s'arrête." }),
          this._level("arrival"),
          (Object.keys(r.arrival.covers).length > 0 || r.arrival.turn_on.length > 0) && h("div.full", {}, this._try("arrival", "Essayer les volets et les lumières")),
          h("div.muted.full", {}, "Volets et lumières : seulement si la maison était vide depuis au moins 5 minutes.")] },
      { id: "night", image: "mdi:weather-night", title: "Nuit", missing: !r.night.days.length && "Aucun jour coché.",
        summary: join(`${r.night.time} : mode ${(MODES[r.night.mode] || [r.night.mode])[0]}`, r.night.covers.length && `ferme ${count(r.night.covers.length, "volet", "volets")}`), form: () => [
          h("div.field", {}, h("div.label", {}, "Heure et jours"), h("div.row", {}, this._clock("night", "time", "Heure"), this._days("night"))),
          this._choice("night", "mode", "Mode à activer", modes),
          this._group(this._picker("night", "sensors", "Sauf si quelqu'un est encore dans", ["binary_sensor"], { filter: this._presence }),
            r.night.sensors.length > 0 && this._check("night", "wait", "Attendre que la pièce soit libre depuis 5 min, pendant 3 h au plus")),
          this._group(this._picker("night", "covers", "Volets à fermer", ["cover"]),
            r.night.covers.length > 0 && this._check("night", "covers_away", "Les fermer aussi en mode Absent"),
            r.night.covers_away && h("div.muted", {}, "Pendant une simulation de présence, un volet qu'elle garde ouvert le reste.")),
          this._level("night")] },
      { id: "morning", image: "mdi:weather-sunset-up", title: "Matin", missing: !r.morning.sensors.length && "Choisis au moins un détecteur de mouvement.",
        summary: join(`${r.morning.start} à ${r.morning.end} : désactive l'alarme`, count(r.morning.covers.length, "volet", "volets"), count(r.morning.turn_on.length, "appareil", "appareils"), r.morning.media?.title), form: () => [
          h("div.muted.full", {}, "Au premier mouvement, si l'alarme est en mode Présent ou Nuit, une fois par jour. Choisis un détecteur qu'un intrus ne croiserait pas en premier : c'est lui qui coupe l'alarme."),
          h("div.field", {}, h("div.label", {}, "Heures et jours"), h("div.row", {}, "Entre", this._clock("morning", "start", "Début"), "et", this._clock("morning", "end", "Fin")), this._days("morning")),
          this._picker("morning", "sensors", "Détecteurs de mouvement", ["binary_sensor"], { filter: this._presence }),
          this._group(this._picker("morning", "covers", "Volets à ouvrir", ["cover"]),
            r.morning.covers.length > 0 && this._choice("morning", "position", "Ouverture", [[100, "Complète"], ...[90, 80, 70, 60, 50, 40, 30, 20].map((v) => [v, `${v} %`])])),
          this._picker("morning", "turn_on", "Appareils à allumer", DEVICES),
          this._radio(r.morning),
          this._level("morning"), h("div.full", {}, this._try("morning", "Essayer les volets, lampes et radio"))] },
      { id: "siren", image: "mdi:alarm-light", title: "Déclenchement",
        summary: join(count(r.siren.turn_on.length, "appareil", "appareils"), count(r.siren.blink.length, "lumière qui clignote", "lumières qui clignotent"), count(r.siren.buttons.length, "bouton", "boutons")) || "Quand l'alarme sonne", form: () => [
          this._noise("siren"), this._level("siren"),
          this._group(this._check("siren", "photos", "Envoyer une photo de chaque caméra"),
            h("div.muted", {}, "Sauf les caméras dont les alertes ou la photo sont coupées dans l'onglet Caméras."),
            h("div.muted", {}, "La notification a trois boutons : « Voir la caméra », « Couper la sirène » et « Fausse alerte », qui désactive l'alarme. Les deux derniers demandent de déverrouiller le téléphone.")),
          h("div.full.row", {}, this._try("siren", "Essayer la sirène 10 secondes"), this._try("alert", "Essayer la notification et les photos"))] },
    ];
    /* Beside the list there is always something to show; on a phone the list comes first. */
    const chosen = this._chosen ?? (this._narrow ? "" : "common");
    const active = others.filter((a) => this._hass.states[a.entity_id]?.state === "on").length;
    const show = active > 0 || this._olds;
    const olds = others.length > 0 && h(active ? "div.card.pad.warn" : "div.card.pad.full", { style: "display:grid;gap:12px" },
      h("div.row", {}, h("div.grow", {}, h("h2", {}, "Tes anciennes automatisations"),
        h("div.muted", {}, active ? "Coupe celles qu'un bloc remplace, sinon les deux agiront. Elles ne sont pas supprimées."
          : others.length > 1 ? "Elles sont toutes coupées : c'est l'appli qui gère l'alarme." : "Elle est coupée : c'est l'appli qui gère l'alarme.")),
      !active && h("button.chip", { "data-key": "olds", onclick: () => { this._olds = !this._olds; this._render(); } }, this._olds ? "Masquer" : "Voir")),
      show && this._olds_list(others));
    const split = h(this._narrow ? "div.split" : "div.split.wide", {}, steps.map((step) => this._step(step, chosen)));
    return (active ? [olds, split] : [split, olds]).filter(Boolean);
  }

  /* Each cover has its own position. */
  _arrivalCovers(a) {
    const ids = Object.keys(a.covers);
    this._shown.push(...ids);
    const save = (covers) => this._set("arrival", { covers });
    const rows = ids.map((id) => {
      const state = this._hass.states[id];
      const steps = state && !(state.attributes.supported_features & 4) ? [] : [90, 80, 70, 60, 50, 40, 30, 20, 10];
      const options = [[100, "Ouvert"], ...steps.map((v) => [v, `Ouvert à ${v} %`]), [0, "Fermé"]];
      return h("div.row", { style: "flex-wrap:nowrap;gap:8px" }, h("span.grow", { style: "overflow-wrap:anywhere" }, this._name(id)),
        this._select(`acp${id}`, `Position de ${this._name(id)}`, options, a.covers[id], (v) => save({ ...a.covers, [id]: Number(v) })),
        h("button", {
          "aria-label": `Retirer ${this._name(id)}`, "data-key": `acx${id}`, disabled: this._locked, style: "padding:6px",
          onclick: () => { const rest = { ...a.covers }; delete rest[id]; save(rest); },
        }, icon("mdi:close")));
    });
    const others = Object.keys(this._hass.states).filter((id) => id.startsWith("cover.") && !ids.includes(id))
      .map((id) => [id, this._name(id)]).sort((x, y) => x[1].localeCompare(y[1], "fr"));
    const box = h("div.field", { style: "gap:10px" }, h("div.label", {}, "Volets"), rows,
      h("div.picked", {}, this._add("acadd", "Volets", others, (id) => save({ ...a.covers, [id]: 100 }))));
    if (!ids.length) return box;
    box.append(this._choice("arrival", "covers_when", "Bouger les volets", [["day", "Seulement s'il fait jour"], ["hours", "Seulement à certaines heures"], ["always", "À toute heure"]]));
    if (a.covers_when === "hours") box.append(h("div.row", {}, "Entre", this._clock("arrival", "start", "Début des volets"), "et", this._clock("arrival", "end", "Fin des volets")));
    return box;
  }

  _presence(s) { return ["motion", "occupancy", "presence", "moving", "door", "opening"].includes(s.attributes.device_class); }

  _radio(m) {
    const players = Object.keys(this._hass.states).filter((id) => id.startsWith("media_player.")).map((id) => [id, this._name(id)]);
    players.sort((a, b) => a[1].localeCompare(b[1], "fr"));
    if (m.player && !players.some(([id]) => id === m.player)) players.push([m.player, m.player]);
    const box = h("div.field", {}, h("div.label", {}, "Radio"),
      this._select("mplayer", "Lecteur de la radio", [["", "Pas de radio"], ...players], m.player || "", (v) => this._set("morning", { player: v || null })));
    if (!m.player) return box;
    const search = h("input", { type: "search", placeholder: m.media ? "Changer de radio…" : "Chercher une radio, puis Entrée", "aria-label": "Chercher une radio", "data-key": "mradio", disabled: this._locked });
    search.addEventListener("keydown", (ev) => { if (ev.key === "Enter" && search.value.trim()) { const q = search.value.trim(); search.blur(); this._findRadio(q); } });
    box.append(...[m.media && h("div.picked", {}, h("span", {}, m.media.title, h("button", { "aria-label": `Retirer ${m.media.title}`, "data-key": "mnoradio", disabled: this._locked, onclick: () => this._set("morning", { media: null }) }, icon("mdi:close")))),
      search,
      this._radios && h("div.found", {}, this._radios.length ? this._radios.map((x) => h("button", {
        onclick: () => { this._radios = undefined; this._set("morning", { media: { id: x.media_content_id, type: x.media_content_type, title: x.title } }); },
      }, x.title)) : h("div.pad.muted", {}, "Aucune radio trouvée. Vérifie que l'intégration Radio Browser est installée.")),
      this._choice("morning", "delay", "Attendre que l'appareil s'allume", [[0, "Pas d'attente"], [5, "5 s"], [10, "10 s"], [15, "15 s"], [30, "30 s"], [60, "1 min"]])].filter(Boolean));
    return box;
  }

  async _findRadio(query) {
    const root = "media-source://radio_browser";
    let found = [];
    try {
      found = (await this._hass.callWS({ type: "media_source/search_media", media_content_id: root, search_query: query })).result;
    } catch (_err) {
      /* Older Home Assistant: look among the radios of the country. */
      try {
        const country = await this._hass.callWS({ type: "media_source/browse_media", media_content_id: `${root}/country/${this._hass.config.country || "FR"}` });
        found = country.children.filter((x) => x.title.toLowerCase().includes(query.toLowerCase()));
      } catch (_error) { /* Shown as not found. */ }
    }
    this._radios = found.slice(0, 30);
    this._render();
  }

  _smoke(data) {
    const s = data.routines.smoke;
    const status = s.sensors.map((id) => {
      const state = this._hass.states[id]?.state;
      return `${this._name(id)} : ${state === "on" ? "fumée !" : state === "off" ? "rien à signaler" : "ne répond pas"}`;
    });
    return [h("div.card.full", {}, h("div.pad.row", { style: "flex-wrap:nowrap;padding-bottom:12px" }, icon("mdi:smoke-detector-variant"),
      h("div.grow", {}, h("h2", {}, "Détecteurs de fumée"),
        h("div.muted", {}, s.sensors.length ? status.join(", ") : "Réagit à la fumée jour et nuit, même si l'alarme est désactivée."),
        s.enabled && !s.sensors.length && h("div.bad", {}, "Choisis au moins un détecteur.")),
      this._switch("ensmoke", s.enabled, "Détecteurs de fumée", (enabled) => this._set("smoke", { enabled }))),
    h("div.form", {},
      this._picker("smoke", "sensors", "Détecteurs", ["binary_sensor"], {
        help: "Fumée, gaz, monoxyde de carbone ou chaleur.", filter: (e) => ["smoke", "gas", "carbon_monoxide", "heat"].includes(e.attributes.device_class),
      }),
      this._noise("smoke"),
      this._picker("smoke", "covers", "Volets à ouvrir", ["cover"], { help: "Pour pouvoir sortir." }),
      this._level("smoke"), h("div.full", {}, this._try("smoke", "Essayer pendant 10 secondes")),
      h("div.muted.full", {}, "Cette page complète tes détecteurs, elle ne les remplace pas : si Home Assistant est arrêté, seule leur propre sirène sonne."))),
    ];
  }

  /* ---------- Presence simulation ---------- */

  _presence_tab() {
    if (!this._child && !this._loading) {
      this._loading = true;
      import(new URL(`./presence.js${new URL(import.meta.url).search}`, import.meta.url)).then((module) => {
        module.define({ STYLE, h, icon, DAYS });
        this._loading = false;
        if (this._tab !== "presence" || this._child) return;
        this._child = document.createElement("alertes-cameras-presence");
        this._child.narrow = this._narrow;
        this._child.hass = this._hass;
        this.append(this._child);
        this._render();
      }).catch(() => { this._toast("La page Présence ne s'est pas chargée. Recharge la page."); });
    }
    return [this._child ? h("slot") : h("p.muted", {}, "Chargement…")];
  }

  _olds_list(list) {
    this._shown.push(...list.map((a) => a.entity_id));
    return h("div.olds", {}, list.map((a) => h("div.row", { style: "flex-wrap:nowrap" },
      this._switch(`au${a.entity_id}`, this._hass.states[a.entity_id]?.state === "on", a.name,
        (v) => this._hass.callService("automation", v ? "turn_on" : "turn_off", { entity_id: a.entity_id }).catch((e) => this._toast(`Erreur : ${e.message}`))),
      h("span.grow", {}, a.name))));
  }

  /* ---------- Lights of the cameras ---------- */

  _lights(data) {
    if (!data.cameras.length) return this._cameras(data);
    const others = data.light_automations;
    this._shown.push(...others.map((a) => a.entity_id));
    const active = others.some((a) => this._hass.states[a.entity_id]?.state === "on");
    return [
      active && h("div.card.pad.warn", { style: "display:grid;gap:12px" }, h("div", {}, h("h2", {}, "Tes anciennes automatisations"),
        h("div.muted", {}, "Coupe celles que cette page remplace, sinon les deux agiront. Elles ne sont pas supprimées.")), this._olds_list(others)),
      h("div.muted", {}, "Quand une caméra voit quelqu'un, ses lumières s'allument, puis s'éteignent. Une lumière déjà allumée n'est jamais éteinte. Pendant une alerte, ce sont les sirènes et le clignotement qui commandent."),
      h("div.cameras.blocks", {}, data.cameras.map((camera) => this._lit(camera)))].filter(Boolean);
  }

  _lit(camera) {
    const c = camera.lighting;
    const set = (changes) => this._call("lighting", { camera: camera.id, changes });
    const id = camera.id;
    const card = h("div.card", {}, h("div.pad.row", { style: "flex-wrap:nowrap" }, icon("mdi:outdoor-lamp"),
      h("div.grow", {}, h("h2", {}, camera.name), h("div.muted", {}, c.enabled && c.lights.length ? `${c.lights.map((l) => this._name(l)).join(", ")}, ${c.minutes} min` : "Aucun éclairage")),
      this._switch(`li${id}`, c.enabled, `Éclairage de ${camera.name}`, (enabled) => set({ enabled }))));
    if (!c.enabled) return card;
    this._shown.push(...c.lights);
    const options = Object.keys(this._hass.states).filter((e) => /^(light|switch|input_boolean)\./.test(e) && !c.lights.includes(e))
      .map((e) => [e, `${this._name(e)} (${TYPES[e.split(".")[0]]}) – ${e}`]).sort((a, b) => a[1].localeCompare(b[1], "fr"));
    const kinds = [...new Map(camera.detections.map((d) => [d.kind, d.name]))];
    const clock = (field, label) => {
      const input = h("input", { type: "time", value: c[field], "aria-label": label, "data-key": `li${field}${id}`, disabled: this._locked });
      input.addEventListener("blur", () => { if (input.value && input.value !== c[field]) set({ [field]: input.value }); });
      input.addEventListener("keydown", (ev) => { if (ev.key === "Enter") input.blur(); });
      return input;
    };
    const minutes = [1, 2, 3, 5, 10, 15, 20, 30, 60];
    if (!minutes.includes(c.minutes)) minutes.push(c.minutes);
    card.append(h("div", { style: "padding:0 16px 16px;display:grid;gap:16px" },
      h("div.field", {}, h("div.label", {}, "Lumières à allumer"), !c.lights.length && h("div.bad", {}, "Choisis au moins une lumière."),
        h("div.picked", {}, c.lights.map((l) => {
          const state = this._hass.states[l]?.state;
          const gone = !state || state === "unavailable";
          return h(gone ? "span.gone" : "span", {}, this._name(l), gone && " (ne répond pas)", h("button", {
            "aria-label": `Retirer ${this._name(l)}`, "data-key": `lix${id}${l}`, disabled: this._locked, onclick: () => set({ lights: c.lights.filter((x) => x !== l) }),
          }, icon("mdi:close")));
        }), this._add(`lia${id}`, `lumière de ${camera.name}`, options, (l) => set({ lights: [...c.lights, l] })))),
      h("div.field", {}, h("div.label", {}, "Quand la caméra détecte"), !kinds.some(([k]) => c.kinds.includes(k)) && h("div.bad", {}, "Choisis au moins une détection."),
        h("div.row", { style: "gap:8px" }, kinds.map(([kind, name]) => h(c.kinds.includes(kind) ? "button.chip.main" : "button.chip", {
          "aria-pressed": String(c.kinds.includes(kind)), "data-key": `lik${id}${kind}`, disabled: this._locked,
          onclick: () => set({ kinds: c.kinds.includes(kind) ? c.kinds.filter((x) => x !== kind) : [...c.kinds, kind] }),
        }, name)))),
      h("div.field", {}, h("div.label", {}, "Éteindre après"), h("div.row", {},
        this._select(`lim${id}`, "Éteindre après", minutes.sort((a, b) => a - b).map((m) => [m, m === 60 ? "1 h" : `${m} min`]), c.minutes, (v) => set({ minutes: Number(v) })),
        h("span.muted", {}, "sans personne"))),
      h("div.field", {}, h("div.label", {}, "Moment"),
        this._select(`liw${id}`, "Moment", [["night", "La nuit, du coucher au lever du soleil"], ["hours", "Seulement à certaines heures"], ["always", "Jour et nuit"]], c.when, (when) => set({ when })),
        c.when === "hours" && h("div.row", {}, "Entre", clock("start", "Début"), "et", clock("end", "Fin"))),
      h("button.chip", { style: "justify-self:start", "data-key": `lit${id}`, "aria-label": `Essayer les lumières de ${camera.name}`, disabled: this._locked || !c.lights.length,
        onclick: () => this._call("test_lighting", { camera: id }).then((r) => r !== undefined && this._toast("Allumées pendant 10 secondes, sauf celles qui l'étaient déjà")) }, "Essayer 10 secondes")));
    return card;
  }

  /* ---------- Batteries and lost devices ---------- */

  _devices(data) {
    const w = data.routines.watch;
    const kinds = { camera: "mdi:cctv", smoke: "mdi:smoke-detector-variant", siren: "mdi:bullhorn", detector: "mdi:motion-sensor" };
    const since = (d) => (d.since ? `Ne répond pas depuis le ${this._time(d.since, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}` : "N'existe plus dans Home Assistant");
    const rows = data.devices.map((d) => {
      const bad = d.watched && (d.lost || d.low);
      return h("div.item", {}, icon(kinds[d.kind]),
        h("div.grow", { style: "overflow-wrap:anywhere" }, d.name,
          h(bad ? "div.bad" : "div.muted", {}, [d.lost ? since(d) : "Répond", d.battery !== null ? `pile à ${d.battery} %` : d.low && "pile faible"].filter(Boolean).join(", "))),
        this._switch(`wa${d.id}`, d.watched, `Surveiller ${d.name}`, (on) => this._set("watch", { ignored: on ? w.ignored.filter((x) => x !== d.id) : [...w.ignored, d.id] })));
    });
    return [h("div.card.full", {}, h("div.pad.row", { style: "flex-wrap:nowrap;padding-bottom:12px" }, icon("mdi:battery-alert-variant-outline"),
      h("div.grow", {}, h("h2", {}, "Surveillance des appareils"), h("div.muted", {}, "Te prévient quand une pile est faible ou quand un détecteur, une sirène ou une caméra ne répond plus.")),
      this._switch("enwatch", w.enabled, "Surveillance des appareils", (enabled) => this._set("watch", { enabled }))),
    w.enabled && h("div.form", {},
      this._choice("watch", "battery", "Pile faible à partir de", [10, 15, 20, 30, 40].map((v) => [v, `${v} %`])),
      this._choice("watch", "delay", "Ne répond plus depuis", [[5, "5 min"], [15, "15 min"], [30, "30 min"], [60, "1 h"], [180, "3 h"], [720, "12 h"]]),
      this._level("watch"),
      h("div.muted.full", {}, "Avec Zigbee2MQTT, un appareil n'est vu en panne que si l'option « Disponibilité » y est activée."))),
    w.enabled && (rows.length ? h("div.card.journal", {}, rows) : h("div.card.pad.muted", {}, "Aucun détecteur ni caméra trouvé."))].filter(Boolean);
  }

  /* ---------- History ---------- */

  _history(data) {
    if (!data.history.length) {
      return [h("div.card.pad", {}, h("h2", {}, "Rien pour l'instant"), h("p.muted", {}, "Les alertes et les actions de l'alarme s'afficheront ici."))];
    }
    return [h("div.card.journal", {}, data.history.map((item) => h("div.item", {},
      item.image
        ? h("a.shot", { href: item.image, target: "_blank", rel: "noopener" }, h("img", { src: item.image, alt: `Photo de ${item.camera}`, loading: "lazy" }))
        : h("div.shot", {}, icon(item.alarm ? ({ "Fumée": "mdi:smoke-detector-variant-alert", Appareils: "mdi:battery-alert-variant-outline" }[item.camera] || "mdi:shield-home") : "mdi:image-off-outline")),
      h("div.grow", {}, h("div", {}, item.message), h("div.muted", {}, `${item.camera}, ${this._time(item.time, { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}`),
        h("div.badges", {}, item.level !== "off" && h("i", {}, h(`span.dot.${item.level}`), LEVELS[item.level].name),
          MODES[item.mode] && item.mode !== "always" && h("i", {}, `Alarme : ${MODES[item.mode][0].toLowerCase()}`)),
        item.errors.map((e) => h("div.bad", {}, `Non envoyée à ${e}`)),
        item.level !== "off" && !item.sent && !item.errors.length && h("div.bad", {}, "Aucun téléphone choisi")))))];
  }

  /* ---------- Phones and alarm ---------- */

  _settings(data) {
    const chosen = data.phones.filter((p) => p.selected).map((p) => p.id);
    const phones = data.phones.map((p) => h("div.item", {}, icon(p.apple ? "mdi:apple" : "mdi:android"),
      h("div.grow", {}, p.name, !p.service && h("div.muted", {}, "Notifications désactivées dans l'appli Home Assistant de ce téléphone")),
      this._switch(`ph${p.id}`, p.selected, `Envoyer à ${p.name}`, (on) => this._call("settings", {
        changes: { phones: on ? [...chosen, p.id] : chosen.filter((id) => id !== p.id) },
      }))));
    const alarms = data.alarm_options.map((a) => [a.entity_id, a.name]);
    if (data.alarm && !alarms.some(([id]) => id === data.alarm)) alarms.push([data.alarm, data.alarm]);
    return [h("div.cameras.blocks", {},
      h("div.card", {}, h("div.pad", {}, h("h2", {}, "Envoyer les alertes à")),
        phones.length ? phones : h("div.pad.muted", {}, "Aucun téléphone. Installe l'appli Home Assistant sur ton téléphone et connecte-la à ta maison.")),
      h("div.card.pad", { style: "display:grid;gap:12px" }, h("h2", {}, "Essayer"),
        Object.entries(LEVELS).slice(1).map(([level, info]) => h("div.row", { style: "flex-wrap:nowrap" }, icon(info.icon),
          h("div.grow", {}, info.name, h("div.muted", {}, info.help)),
          h("button.chip", { "data-key": `test${level}`, "aria-label": `Essayer ${info.name}`, disabled: this._locked || !chosen.length, onclick: () => this._test(level) }, "Envoyer")))),
      h("div.card.pad", { style: "display:grid;gap:12px" }, h("h2", {}, "Alarme"),
        h("div.muted", {}, "Toute l'appli suit cette alarme."),
        this._select("alarm", "Alarme", [["", "Aucune, toujours le même niveau"], ...alarms], data.alarm || "",
          (v) => this._call("settings", { changes: { alarm: v || null } }))),
    )];
  }

  _tested(result, detail = "") {
    if (!result) return;
    this._toast(result.errors.length ? `Échec : ${result.errors.join(", ")}` : `Essai envoyé à ${result.sent} appareil${result.sent > 1 ? "s" : ""}${detail}`);
  }

  async _test(level) { this._tested(await this._call("test", { level })); }

  async _testCamera(camera) {
    this._testing = camera.id;
    this._render();
    const result = await this._call("test_camera", { camera: camera.id });
    this._testing = undefined;
    this._render();
    let detail = " avec la photo";
    if (!result?.photo) detail = camera.photo ? ", mais la caméra n'a pas donné de photo" : ", sans photo car elle est désactivée";
    this._tested(result, detail);
  }
}

if (!customElements.get("alertes-cameras-panel")) customElements.define("alertes-cameras-panel", AlertesCamerasPanel);
