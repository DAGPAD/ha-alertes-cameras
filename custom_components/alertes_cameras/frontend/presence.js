/* The Présence tab: make an empty house look lived in. */
const ALARM_MODES = {
  disarmed: "Désactivée", arming: "Activation en cours", armed_home: "Présent", armed_away: "Absent", armed_night: "Nuit",
  armed_vacation: "Vacances", armed_custom_bypass: "Personnalisée",
};
const RUN = [["off", "Arrêtée"], ["auto", "Automatique"], ["on", "En marche"]];
const USES = [["", "Non"], ["random", "Par moments"], ["full", "Tout le long"]];
const MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"].map((m, i) => [i + 1, m]);
const ICONS = { lamp: "mdi:lightbulb", tv: "mdi:television", cover: "mdi:window-shutter" };
const ACTIONS = {
  start: ["mdi:play-circle-outline", () => "Simulation démarrée"],
  stop: ["mdi:stop-circle-outline", () => "Simulation arrêtée"],
  on: ["mdi:lightbulb-on-outline", (n) => `${n} : allumé`],
  off: ["mdi:lightbulb-off-outline", (n) => `${n} : éteint`],
  open: ["mdi:window-shutter-open", (n, d) => `${n} : ouvert${d < 100 ? ` à ${d} %` : ""}`],
  closed: ["mdi:window-shutter", (n) => `${n} : fermé`],
  shade: ["mdi:weather-sunny", (n, d) => `${n} : ouvert à ${d} % contre la chaleur`],
  cold: ["mdi:snowflake", (n) => `${n} : reste fermé à cause du froid`],
  no_answer: ["mdi:alert-outline", (n) => `${n} n'a pas répondu`, true],
  still_on: ["mdi:alert-outline", (n) => `${n} ne s'est pas éteint`, true],
  no_wake: ["mdi:alert-outline", (n) => `Home Assistant ne sait pas allumer ${n}`, true],
  no_position: ["mdi:alert-outline", (n) => `${n} ne sait pas s'arrêter à mi-hauteur`, true],
  error: ["mdi:alert-outline", (n, d) => `${n} : ${d}`, true],
};
/* Switches that probably are not lamps. */
const RISKY = /garage|portail|portillon|porte|serrure|sir[eè]ne|alarme|chauff|radiateur|chaudi|ballon|pompe|cong[eé]l|frigo/i;
const LAMP = /lamp|lumi|[eé]clair|projecteur|spot|led|guirlande/i;

const EXTRA = `
  :host { display: grid; gap: 14px; min-height: 0; --lamp: #f2a516; --tv: var(--primary-color, #03a9f4); --cover: #5f9c6b; }
  .status > ha-icon { color: var(--quiet); }
  .status.active > ha-icon { color: var(--success-color, #43a047); }
  .status.waiting > ha-icon { color: var(--primary-color); }
  .seg { display: grid; grid-template-columns: none; grid-auto-flow: column; grid-auto-columns: 1fr; }
  .seg button { padding: 4px 12px; }
  .seg button[aria-checked=true] { background: var(--primary-color); color: var(--text-primary-color, #fff); box-shadow: none; }
  .body { padding: 0 18px 18px; display: grid; gap: 14px; }
  .stack { display: grid; gap: 14px; align-content: start; }
  .two { display: grid; gap: 14px; align-items: start; grid-template-columns: repeat(auto-fit, minmax(min(100%, 380px), 1fr)); }
  .box { border: 1px solid var(--divider-color); border-radius: 10px; overflow: hidden; }
  .list { border: 1px solid var(--divider-color); border-radius: 10px; }
  .item { gap: 8px 12px; padding: 10px 14px; flex-wrap: wrap; }
  .box > .item:first-child { border-top: 1px solid var(--divider-color); }
  .item > ha-icon { color: var(--secondary-text-color); flex: none; }
  .item .grow { min-width: 130px; overflow-wrap: anywhere; }
  .item input[type=number] { width: 72px; }
  .line { flex-wrap: nowrap; }
  .past { max-height: 420px; overflow: auto; }
  h3 { font-size: .9375rem; font-weight: 500; margin: 0; }
  .pair { display: grid; grid-template-columns: minmax(0, 150px) minmax(0, 1fr); gap: 6px 12px; align-items: center; }
  .pair .row { gap: 8px; }
  @media (max-width: 560px) { .pair { grid-template-columns: minmax(0, 1fr); } }
  .day { display: grid; gap: 12px; }
  .track { position: relative; height: 16px; border-radius: 5px; background: var(--secondary-background-color); overflow: hidden; margin: 4px 0 3px; }
  .track i { position: absolute; top: 0; bottom: 0; min-width: 2px; background: var(--lamp); }
  .track i.tv { background: var(--tv); } .track i.cover { background: var(--cover); }
  .track i.shade { background: repeating-linear-gradient(135deg, var(--cover) 0 4px, var(--card-background-color, #fff) 4px 8px); }
  .track b { position: absolute; top: 0; bottom: 0; width: 2px; background: var(--error-color, #db4437); }
  .hours { position: relative; height: 1.2em; font-size: .75rem; color: var(--secondary-text-color); }
  .hours span { position: absolute; white-space: nowrap; transform: translateX(-50%); }
  .hours span:first-child { transform: none; } .hours span:last-child { transform: translateX(-100%); }
`;

const offsetName = (n) => (n === 0 ? "pile à l'heure" : `${Math.abs(n) >= 60 ? `${Math.floor(Math.abs(n) / 60)} h${Math.abs(n) % 60 ? ` ${Math.abs(n) % 60}` : ""}` : `${Math.abs(n)} min`} ${n < 0 ? "avant" : "après"}`);

/* The page gives the style and the tools it already has. */
export const define = ({ STYLE, h, icon, DAYS }) => {
if (customElements.get("alertes-cameras-presence")) return;

class Presence extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._day = 0;
    this._testing = new Set();
    this.shadowRoot.addEventListener("focusout", () => setTimeout(() => this._late && this._render()));
    /* Drawing between the press and the release of a button would lose the click. */
    this.shadowRoot.addEventListener("pointerdown", () => { this._pressed = true; });
    this._release = () => setTimeout(() => { this._pressed = false; if (this._late) this._render(); });
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first && this.isConnected) this._subscribe();
  }

  set narrow(narrow) {
    if (narrow === this._narrow) return;
    this._narrow = narrow;
    this._render();
  }

  connectedCallback() {
    for (const name of ["pointerup", "pointercancel"]) window.addEventListener(name, this._release);
    if (this._hass) this._subscribe();
    this._clock = setInterval(() => this._render(), 60000);
    this._render();
  }

  disconnectedCallback() {
    for (const name of ["pointerup", "pointercancel"]) window.removeEventListener(name, this._release);
    clearInterval(this._clock);
    this._unsub?.then((unsub) => unsub()).catch(() => {});
    this._unsub = undefined;
  }

  _subscribe() {
    if (this._unsub) return;
    this._unsub = this._hass.connection.subscribeMessage((data) => {
      this._data = data;
      this._render();
    }, { type: "alertes_cameras/presence" });
    this._unsub.catch((err) => {
      this._unsub = undefined;
      this._error = err.message || "Connexion impossible";
      this._render();
    });
  }

  _toast(text) {
    clearTimeout(this._toastTimer);
    this._message = text;
    this._render();
    this._toastTimer = setTimeout(() => { this._message = undefined; this._render(); }, 6000);
  }

  get _locked() { return !this._hass?.user?.is_admin; }

  /* Change a section of the settings. The edit works on the newest values, even
     when the page has not been drawn again since the last change. */
  async _edit(section, change) {
    const before = this._data.settings;
    const copy = structuredClone(before[section]);
    const result = change(copy);
    const value = result === undefined ? copy : result;
    this._data.settings = { ...before, [section]: value };
    this._render();
    try {
      await this._hass.callWS({ type: "alertes_cameras/presence_settings", changes: { [section]: value } });
      return true;
    } catch (err) {
      if (this._data.settings[section] === value) this._data.settings = { ...this._data.settings, [section]: before[section] };
      this._toast(`Non enregistré : ${err.message || err.code}`);
      return false;
    }
  }

  _set(section, value) { return this._edit(section, () => value); }

  _render() {
    /* Do not take away a field that is being edited. */
    const active = this.shadowRoot.activeElement;
    if (this._pressed || (active && (active.tagName === "SELECT" || active.tagName === "INPUT"))) {
      this._late = true;
      return;
    }
    this._late = false;
    const key = active?.dataset?.key;
    const data = this._data;
    const scroll = this.shadowRoot.querySelector(".past")?.scrollTop;
    const page = !data
      ? [h("p.muted", {}, this._error || "Chargement…")]
      : data.old?.runs ? [this._takeOver(data)]
        : [this._status(data), ...this._warnings(data), data.old && this._takeOver(data), this._steps(data)].filter(Boolean);
    this.shadowRoot.replaceChildren(
      h("style", {}, STYLE + EXTRA),
      ...page,
      ...(this._message ? [h("div.toast", { role: "status" }, this._message)] : []),
    );
    const past = this.shadowRoot.querySelector(".past");
    if (scroll && past) past.scrollTop = scroll;
    if (key) [...this.shadowRoot.querySelectorAll("[data-key]")].find((n) => n.dataset.key === key)?.focus({ preventScroll: true });
  }

  /* ---------- Fields ---------- */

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

  _seg(key, label, options, value, change) {
    return h("div.seg", { role: "radiogroup", "aria-label": label }, options.map(([id, name]) => h("button", {
      role: "radio", "aria-checked": String(id === value), "data-key": `${key}${id}`, disabled: this._locked, onclick: () => id !== value && change(id),
    }, name)));
  }

  _time(key, label, value, change, min) {
    const input = h("input", { type: "time", "aria-label": label, "data-key": key, value, min, required: true, disabled: this._locked });
    /* Typing "1" then "2" fires twice: wait until the field is left. */
    input.addEventListener("blur", () => {
      const v = input.value.slice(0, 5);
      if (!v || v === value) { if (!v) input.value = value; return; }
      if (min && v < min) { input.value = value; this._toast(`Choisis une heure après ${min}`); return; }
      change(v);
    });
    return input;
  }

  _number(key, label, value, min, max, change) {
    const input = h("input", { type: "number", "aria-label": label, "data-key": key, value, min, max, step: 1, disabled: this._locked });
    input.addEventListener("blur", () => {
      if (input.value === "" || Number.isNaN(Number(input.value))) { input.value = value; return; }
      const v = Math.min(max, Math.max(min, Math.round(Number(input.value))));
      input.value = v;
      if (v !== value) change(v);
    });
    input.addEventListener("keydown", (e) => e.key === "Enter" && input.blur());
    return input;
  }

  _field(label, ...inputs) { return h("div.pair", {}, h("span", {}, label), h("div.row", {}, ...inputs)); }

  /* A fixed time, or a time around sunrise or sunset. */
  _moment(key, label, value, change) {
    const row = [this._select(`${key}t`, `${label} : type`, [["clock", "à heure fixe"], ["sunrise", "au lever du soleil"], ["sunset", "au coucher du soleil"]], value.type,
      (type) => change({ ...value, type }))];
    if (value.type === "clock") row.push(this._time(`${key}h`, label, value.time, (time) => change({ ...value, time })));
    else {
      const steps = [-120, -90, -60, -45, -30, -15, 0, 15, 30, 45, 60, 90, 120];
      if (!steps.includes(value.offset)) steps.push(value.offset);
      row.push(this._select(`${key}o`, `${label} : décalage`, steps.sort((a, b) => a - b).map((n) => [n, offsetName(n)]), value.offset,
        (offset) => change({ ...value, offset: Number(offset) })));
    }
    return this._field(label, ...row);
  }

  _add(key, label, options, change) {
    if (!options.length) return null;
    const name = (o) => (o.area ? `${o.area} : ${o.name}` : o.name);
    return this._select(key, label, [["", label], ...options.map((o) => [o.entity_id, `${name(o)} (${o.entity_id})`])], "", (v) => v && change(v));
  }

  /* ---------- Top of the page ---------- */

  _format(iso, options) {
    const timeZone = this._hass.locale?.time_zone === "server" ? this._hass.config.time_zone : undefined;
    return new Intl.DateTimeFormat("fr", { timeZone, ...options }).format(new Date(iso));
  }

  _status(data) {
    const s = data.settings;
    const modes = s.alarm_modes.filter((m) => data.alarm_modes.includes(m)).map((m) => ALARM_MODES[m]).join(" ou ");
    let look = "", image = "mdi:home-off-outline", title = "La simulation est arrêtée", detail = "Rien ne bougera dans la maison.";
    if (data.active) {
      look = ".active"; image = "mdi:home-clock"; title = "Simulation en cours";
      detail = s.mode === "on" ? "Lancée à la main. Elle continue jusqu'à ce que tu l'arrêtes." : `Elle s'arrêtera quand l'alarme ne sera plus en mode ${modes}.`;
    } else if (s.mode !== "off") {
      look = ".waiting"; image = "mdi:home-clock-outline"; title = "En attente";
      detail = data.starts_at ? `Démarre à ${this._format(data.starts_at, { hour: "2-digit", minute: "2-digit" })}.`
        : `Démarrera ${s.delay ? `${s.delay} min après le passage` : "dès le passage"} de l'alarme en mode ${modes || "…"}.`;
    }
    return h(`div.card.pad.row.status${look}`, {}, icon(image),
      h("div.grow", { style: "min-width:200px" }, h("h2", {}, title), h("div.muted", {}, detail)),
      this._seg("mode", "Mode de la simulation", RUN, s.mode, (mode) => this._set("mode", mode)));
  }

  _warnings(data) {
    const s = data.settings;
    const list = [];
    const go = (text, label, step) => list.push(h("div.card.pad.warn.row", {}, h("div.grow", {}, text),
      label && step !== this._chosen && h("button.chip", { "data-key": `go${step}`, onclick: () => { this._chosen = step; this._render(); } }, label)));
    if (this._locked) go("Seul un administrateur de Home Assistant peut changer ces réglages.");
    if (!s.devices.length && !Object.keys(s.covers).length) go("Commence par choisir tes lampes, ta télé et tes volets.", "Choisir", "devices");
    if (s.mode === "auto" && !data.alarm) go("Aucune alarme choisie dans l'onglet Réglages : le mode automatique ne démarrera pas.");
    else if (s.mode === "auto" && !s.alarm_modes.some((m) => data.alarm_modes.includes(m))) go("Aucun mode d'alarme choisi : le mode automatique ne démarrera pas.", "Choisir", "start");
    else if (data.alarm && !data.alarm_available) go("L'alarme ne répond pas. La simulation suit son dernier état connu.");
    const lost = Object.values(data.info).filter((i) => !i.available).map((i) => i.name);
    if (lost.length) go(`Ne répond pas en ce moment : ${lost.join(", ")}.`);
    return list;
  }

  /* The old integration and this page never act at the same time. */
  _takeOver(data) {
    const { runs, import: empty } = data.old;
    const button = (text) => h("button.chip.main", {
      "data-key": "take", disabled: this._locked || this._taking,
      onclick: async () => {
        this._taking = true;
        this._render();
        let done;
        try {
          await this._hass.callWS({ type: "alertes_cameras/presence_take_over" });
          done = empty ? "Réglages repris" : "Ancienne appli coupée";
        } catch (err) { done = `Erreur : ${err.message || err.code}`; }
        this._taking = false;
        this._toast(done);
      },
    }, this._taking ? "Un instant…" : text);
    if (runs) {
      return h("div.card.pad.warn.stack", {}, h("div", {}, h("h2", {}, "Ton ancienne appli Simulation de présence gère encore la maison"),
        h("p.muted", { style: "margin:6px 0 0" }, empty
          ? "Ici, rien ne bouge tant qu'elle est active. Le bouton copie ses réglages dans cette page, puis la coupe. Elle n'est pas supprimée, tu peux la réactiver."
          : "Ici, rien ne bouge tant qu'elle est active. Le bouton la coupe, et les réglages de cette page prennent le relais.")),
      h("div", {}, button(empty ? "Reprendre mes réglages ici" : "Couper l'ancienne appli")));
    }
    return h("div.card.pad.row", {}, h("div.grow", { style: "min-width:200px" }, empty
      ? "Ton ancienne appli Simulation de présence est coupée. Tu peux encore copier ses réglages ici."
      : "Ton ancienne appli Simulation de présence est coupée. Quand tout te convient ici, supprime-la dans Paramètres, Appareils et services."),
    empty && button("Reprendre ses réglages"));
  }

  /* A list of subjects, with the chosen one beside it, like the Alarme tab. */
  _steps(data) {
    const s = data.settings;
    const count = (n, one, many) => (n ? `${n} ${n > 1 ? many : one}` : "");
    const lamps = s.devices.filter((id) => data.info[id]?.kind !== "tv").length;
    const slots = s.slots.filter((x) => x.enabled).map((x) => x.name);
    const modes = s.alarm_modes.filter((m) => data.alarm_modes.includes(m)).map((m) => ALARM_MODES[m]).join(" ou ");
    const steps = [
      ["program", "mdi:calendar-clock", "Programme", "Ce qui est prévu et ce qui s'est passé"],
      ["devices", "mdi:lamps", "Lampes et télé", [count(lamps, "lampe", "lampes"), count(s.devices.length - lamps, "télé", "télés")].filter(Boolean).join(", ") || "Aucun appareil choisi"],
      ["moments", "mdi:clock-outline", "Moments de la journée", slots.join(", ") || "Aucun moment actif"],
      ["covers", "mdi:window-shutter", "Volets", count(Object.keys(s.covers).length, "volet", "volets") || "Aucun volet choisi"],
      ["start", "mdi:play-circle-outline", "Démarrage", modes ? `${s.delay ? `${s.delay} min après le mode` : "Dès le mode"} ${modes}` : "À régler"],
    ];
    const chosen = this._chosen ?? (this._narrow ? "" : "program");
    return h(this._narrow ? "div.split" : "div.split.wide", {}, steps.map(([id, image, title, summary]) => {
      const on = id === chosen;
      return [h(on ? "div.card.step.on" : "div.card.step", {}, h("button", {
        "data-key": `op${id}`, "aria-expanded": String(on), "aria-label": `Régler ${title}`,
        onclick: () => { this._chosen = on && this._narrow ? "" : id; this._render(); },
      }, icon(image), h("span", {}, h("b", {}, title), h("div.muted", {}, summary)))),
      on && h("div.card.detail", {}, this._narrow ? h("div", { style: "height:14px" }) : h("div.head", {}, h("h2", {}, title)),
        h("div.body", {}, this[`_${id}`](data)))];
    }));
  }

  /* ---------- Program and history ---------- */

  _program(data) {
    const day = data.days[this._day];
    const s = data.settings;
    const now = this._day === 0 ? this._format(Date.now(), { hour: "2-digit", minute: "2-digit" }).split(":") : null;
    const bar = (parts) => h("div.track", { "aria-hidden": "true" },
      parts.map(([p, name]) => {
        const end = Math.min(p.x[1], 1440);
        const start = Math.max(p.x[0], 0);
        return end > start && h(`i.${name}`, { style: `left:${start / 14.4}%;width:${(end - start) / 14.4}%` });
      }),
      now && h("b", { style: `left:${(now[0] * 60 + Number(now[1])) / 14.4}%` }));
    const rows = s.devices.map((id) => {
      const parts = day.devices[id] || [];
      const info = data.info[id] || { name: id, kind: "lamp" };
      return h("div", {}, h("h3", {}, info.name), bar(parts.map((p) => [p, info.kind])),
        h("div.muted", {}, parts.length ? parts.map((p) => `${p.from} – ${p.to}`).join(", ") : "Rien ce jour-là"));
    });
    for (const id of Object.keys(s.covers)) {
      const c = day.covers[id];
      if (!c) continue;
      const parts = c.open ? [[c.open, "cover"], ...(c.shade ? [[c.shade, "shade"]] : [])] : [];
      rows.push(h("div", {}, h("h3", {}, data.info[id]?.name || id), bar(parts),
        h("div.muted", {}, c.open ? `Ouvert ${c.open.from} – ${c.open.to}` : "Fermé toute la journée",
          c.open && c.shade && `. ${s.temp_entity ? `Protégé de la chaleur ${c.shade.from} – ${c.shade.to}, à partir de ${s.summer.shade.temp} °C dehors` : `Baissé contre la chaleur ${c.shade.from} – ${c.shade.to}`}`)));
    }
    const plan = h("div.stack", {},
      h("div.row", {}, h("div.grow", { style: "min-width:200px" }, h("h3", {}, "Ce qui est prévu"),
        h("div.muted", {}, `Réglages d'${day.season === "summer" ? "été" : "hiver"}. Soleil : ${day.sun.from} – ${day.sun.to}.${data.active ? "" : " Seulement si la simulation tourne."}`)),
      this._dayChoice()),
      rows.length ? h("div.day", {}, rows, h("div.hours", { "aria-hidden": "true" }, [0, 6, 12, 18, 24].map((n) => h("span", { style: `left:${n / 0.24}%` }, `${n} h`))))
        : h("div.muted", {}, "Aucun appareil choisi pour l'instant."),
      rows.length > 0 && h("div.muted", {}, "Les horaires changent un peu chaque jour, pour rester naturels."));
    const history = h("div.stack", {}, h("div", {}, h("h3", {}, "Ce qui s'est passé"), !data.history.length && h("div.muted", {}, "Les 60 dernières actions s'afficheront ici.")),
      data.history.length > 0 && h("div.list.past", {}, data.history.map((item) => {
        const [image, text, bad] = ACTIONS[item.action] || ["mdi:information-outline", () => item.action];
        return h("div.item.line", {}, icon(image), h(bad ? "div.grow.bad" : "div.grow", {}, text(item.name, item.detail)),
          h("div.muted", { style: "flex:none" }, this._format(item.time, { weekday: "short", hour: "2-digit", minute: "2-digit" })));
      })));
    return h("div.two", {}, plan, history);
  }

  _dayChoice() {
    return h("div.seg", { role: "radiogroup", "aria-label": "Jour affiché" }, ["Aujourd'hui", "Demain"].map((name, i) => h("button", {
      role: "radio", "aria-checked": String(i === this._day), "data-key": `day${i}`, onclick: () => { this._day = i; this._render(); },
    }, name)));
  }

  /* ---------- Devices ---------- */

  _devices(data) {
    const s = data.settings;
    const free = (list) => list.filter((o) => !s.devices.includes(o.entity_id));
    const add = (id) => this._edit("devices", (list) => { if (!list.includes(id)) list.push(id); });
    const choose = (id) => {
      const option = data.options.lamps.find((o) => o.entity_id === id);
      const text = `${option?.name} ${id}`;
      if (id.startsWith("switch.") && RISKY.test(text) && !LAMP.test(text)) { this._doubt = { id, name: option.name }; this._render(); } else add(id);
    };
    const block = (kind, title, help, picker, empty) => {
      const mine = s.devices.filter((id) => (data.info[id]?.kind || "lamp") === kind);
      return h("div.box", {}, h("div.pad.stack", {}, h("div", {}, h("h3", {}, title), h("div.muted", {}, help)), picker || h("div.muted", {}, empty),
        kind === "lamp" && this._doubt && h("div.stack", {}, h("div.bad", {}, `« ${this._doubt.name} » est-il bien une lampe ? La simulation va l'allumer et l'éteindre toute seule.`),
          h("div.row", {}, h("button.chip", { "data-key": "yes", onclick: () => { const { id } = this._doubt; this._doubt = undefined; add(id); } }, "Oui, l'ajouter"),
            h("button.chip.main", { "data-key": "no", onclick: () => { this._doubt = undefined; this._render(); } }, "Annuler")))),
      mine.map((id) => this._device(data, id)));
    };
    return [h("div.two", {},
      block("lamp", "Lampes", "Une prise ou un interrupteur commandé marche aussi. N'ajoute jamais la commande du garage ou d'un portail.",
        this._add("addlamp", "Ajouter une lampe…", free(data.options.lamps), choose), "Aucune autre lampe trouvée dans Home Assistant."),
      block("tv", "Télé", "Elle s'allume sur la dernière chaîne ou l'accueil. Essaie-la une fois avant de partir.",
        this._add("addtv", "Ajouter une télé…", free(data.options.tvs), add), "Aucune autre télé trouvée dans Home Assistant.")),
      h("div.muted", {}, "Choisis ensuite quand chaque appareil s'allume dans « Moments de la journée »."),
    ];
  }

  _device(data, id) {
    const info = data.info[id] || { name: id, kind: "lamp", available: true };
    const busy = this._testing.has(id);
    return h("div.item", {}, icon(ICONS[info.kind]),
      h("div.grow", {}, info.name, info.area && h("div.muted", {}, info.area),
        info.wake === "network" && h("div.muted", {}, "S'allume par le réseau. Active « Allumer avec un appareil mobile » dans les réglages de la télé."),
        info.wake === "none" && h("div.bad", {}, "Home Assistant ne sait pas allumer cette télé.")),
      h("button.chip", {
        "data-key": `test${id}`, "aria-label": `Essayer ${info.name}`, disabled: this._locked || busy || !info.available, onclick: () => this._test(id, info.name),
      }, busy ? "Essai…" : "Essayer"),
      h("button.icon", { "aria-label": `Retirer ${info.name}`, title: "Retirer", "data-key": `del${id}`, disabled: this._locked, onclick: () => this._edit("devices", (l) => l.filter((x) => x !== id)) }, icon("mdi:close")));
  }

  async _test(id, name) {
    this._testing.add(id);
    this._render();
    let text;
    try {
      const { answered } = await this._hass.callWS({ type: "alertes_cameras/presence_test", entity_id: id });
      text = answered ? `${name} répond bien` : `${name} ne s'est pas allumé`;
    } catch (err) { text = err.message || err.code; }
    this._testing.delete(id);
    this._toast(text);
  }

  /* ---------- Moments of the day ---------- */

  _moments(data) {
    const s = data.settings;
    return [h("div.two", {}, s.slots.map((slot) => this._slot(data, slot))),
      h("div.row", {}, h("button.chip.main", {
        "data-key": "newslot", disabled: this._locked || s.slots.length >= 12,
        onclick: () => this._edit("slots", (slots) => {
          slots.push({
            id: `m${Date.now().toString(36)}`, name: "Nouveau moment", enabled: true, days: [0, 1, 2, 3, 4, 5, 6], dark: false, devices: {},
            start: { type: "clock", time: "16:00", offset: 0 }, end: { type: "clock", time: "17:00", offset: 0 },
          });
        }),
      }, "Ajouter un moment"))];
  }

  _slot(data, slot) {
    const id = slot.id;
    const change = (values) => this._edit("slots", (slots) => { Object.assign(slots.find((x) => x.id === id), values); });
    const name = h("input", { type: "text", maxlength: 40, value: slot.name, "aria-label": "Nom du moment", "data-key": `n${id}`, disabled: this._locked, style: "width:100%;font-weight:500" });
    name.addEventListener("blur", () => { const v = name.value.trim(); if (v && v !== slot.name) change({ name: v }); else name.value = slot.name; });
    name.addEventListener("keydown", (e) => e.key === "Enter" && name.blur());
    const card = h("div.box", {}, h("div.pad.row.line", {}, h("div.grow", {}, name),
      this._switch(`e${id}`, slot.enabled, `Utiliser ${slot.name}`, (enabled) => change({ enabled })),
      h("button.icon", {
        "aria-label": `Supprimer ${slot.name}`, title: "Supprimer", "data-key": `x${id}`, disabled: this._locked,
        onclick: () => { this._deleting = this._deleting === id ? undefined : id; this._render(); },
      }, icon("mdi:delete-outline"))));
    if (this._deleting === id) {
      card.append(h("div.pad.row", {}, h("span", {}, `Supprimer « ${slot.name} » ?`),
        h("button.chip", { "data-key": `y${id}`, onclick: () => { this._deleting = undefined; this._edit("slots", (l) => l.filter((x) => x.id !== id)); } }, "Supprimer"),
        h("button.chip.main", { "data-key": `z${id}`, onclick: () => { this._deleting = undefined; this._render(); } }, "Garder")));
    }
    if (!slot.enabled) return card;
    const { start, end } = slot;
    const empty = start.type === "clock" && end.type === "clock" && end.time <= start.time && end.time >= "12:00";
    card.append(h("div.pad.stack", { style: "padding-top:0" },
      this._moment(`s${id}`, "Commence", start, (v) => change({ start: v })),
      this._moment(`f${id}`, "Finit", end, (v) => change({ end: v })),
      empty && h("div.bad", {}, "La fin est avant le début : ce moment ne fera rien."),
      this._field("Jours", h("div.days", {}, DAYS.map(([short, day], i) => h("button", {
        "aria-pressed": String(slot.days.includes(i)), "aria-label": day, title: day, "data-key": `${id}d${i}`, disabled: this._locked,
        onclick: () => change({ days: slot.days.includes(i) ? slot.days.filter((x) => x !== i) : [...slot.days, i].sort() }),
      }, short)))),
      h("div.row.line", {}, this._switch(`k${id}`, slot.dark, "Lampes seulement s'il fait nuit", (dark) => change({ dark })),
        h("div.grow", {}, "Lampes seulement s'il fait nuit", h("div.muted", {}, "La télé n'est pas concernée.")))));
    if (!data.settings.devices.length) card.append(h("div.item.muted", {}, "Ajoute d'abord des appareils dans « Lampes et télé »."));
    card.append(...data.settings.devices.map((device) => {
      const info = data.info[device] || { name: device, kind: "lamp" };
      return h("div.item", {}, icon(ICONS[info.kind]), h("div.grow", {}, info.name),
        this._seg(`${id}${device}`, `${info.name}, ${slot.name}`, USES, slot.devices[device] || "", (use) => this._edit("slots", (slots) => {
          const { devices } = slots.find((x) => x.id === id);
          if (use) devices[device] = use; else delete devices[device];
        })));
    }));
    return card;
  }

  /* ---------- Covers ---------- */

  _covers(data) {
    const s = data.settings;
    const mine = Object.keys(s.covers);
    const list = h("div.box", {}, h("div.pad.stack", {},
      h("div", {}, h("h3", {}, "Volets à bouger"), h("div.muted", {}, "Au démarrage de la simulation, ils restent comme tu les as laissés. Ils bougent ensuite aux heures prévues.")),
      this._add("addcover", "Ajouter un volet…", data.options.covers.filter((o) => !mine.includes(o.entity_id)), (id) => this._edit("covers", (c) => { c[id] = { open: 100, shade: true }; }))
        || h("div.muted", {}, "Aucun autre volet trouvé dans Home Assistant.")),
    mine.map((id) => {
      const info = data.info[id] || { name: id, position: true };
      const c = s.covers[id];
      return h("div.item", {}, icon(ICONS.cover), h("div.grow", {}, info.name, !info.position && h("div.muted", {}, "Ne sait que s'ouvrir ou se fermer en entier")),
        info.position && h("label.row", {}, h("span.muted", {}, "Ouvrir à"), this._number(`o${id}`, `Ouverture de ${info.name} en pour cent`, c.open, 10, 100, (open) => this._edit("covers", (v) => { v[id].open = open; })), "%"),
        info.position && h("div.row", {}, h("span.muted", {}, "Protéger de la chaleur"), this._switch(`h${id}`, c.shade, `Protéger ${info.name} de la chaleur`, (shade) => this._edit("covers", (v) => { v[id].shade = shade; }))),
        h("button.icon", { "aria-label": `Retirer ${info.name}`, title: "Retirer", "data-key": `rc${id}`, disabled: this._locked, onclick: () => this._edit("covers", (v) => { delete v[id]; }) }, icon("mdi:close")));
    }));
    const temp = data.options.temps.map((o) => [o.entity_id, `${o.area ? `${o.area} : ` : ""}${o.name}`]);
    if (s.temp_entity && !temp.some(([id]) => id === s.temp_entity)) temp.push([s.temp_entity, s.temp_entity]);
    const which = h("div.box.pad.stack", {}, h("h3", {}, "Saison"),
      this._field("Réglages à suivre", this._select("season", "Saison", [["auto", "Selon le mois"], ["summer", "Toujours été"], ["winter", "Toujours hiver"]], s.season, (v) => this._set("season", v))),
      s.season === "auto" && this._field("L'été va de", this._select("sf", "Début de l'été", MONTHS, s.summer_from, (v) => this._set("summer_from", Number(v))), "à",
        this._select("st", "Fin de l'été", MONTHS, s.summer_to, (v) => this._set("summer_to", Number(v))), h("span.muted", {}, "inclus")),
      this._field("Température dehors", this._select("temp", "Capteur de température dehors", [["", "Aucun capteur"], ...temp], s.temp_entity || "", (v) => this._set("temp_entity", v || null)),
        data.temperature !== null && h("span.muted", {}, `${String(data.temperature).replace(".", ",")} °C`)));
    return h("div.two", {}, list, which, this._season(data, "summer"), this._season(data, "winter"));
  }

  _season(data, name) {
    const s = data.settings;
    const r = s[name];
    const change = (values) => this._edit(name, (v) => { Object.assign(v, values); });
    const now = data.days[0].season === name;
    const card = h("div.box.pad.stack", {}, h("div.row", {}, icon(name === "summer" ? "mdi:white-balance-sunny" : "mdi:snowflake"),
      h("h3", {}, name === "summer" ? "Été" : "Hiver"), now && h("span.muted", {}, "en ce moment")),
    this._moment(`${name}o`, "Ouvrir", r.open, (open) => change({ open })),
    this._field("Mais jamais avant", this._time(`${name}e`, "Jamais ouvert avant", r.earliest, (earliest) => change({ earliest }))),
    this._moment(`${name}c`, "Fermer", r.close, (close) => change({ close })),
    this._field("Et au plus tard à", this._time(`${name}l`, "Fermé au plus tard à", r.latest, (latest) => change({ latest }), "12:00")));
    if (name === "summer") {
      const shade = (values) => this._edit(name, (v) => { Object.assign(v.shade, values); });
      card.append(h("div.row.line", {}, this._switch("shade", r.shade.enabled, "Baisser les volets quand il fait chaud", (enabled) => shade({ enabled })), h("div.grow", {}, "Baisser les volets quand il fait chaud")));
      if (r.shade.enabled) {
        card.append(this._field("Entre", this._time("sa", "Début", r.shade.start, (start) => shade({ start })), "et", this._time("sb", "Fin", r.shade.end, (end) => shade({ end }))),
          this._field("À partir de", this._number("sc", "Température en degrés", r.shade.temp, -40, 60, (temp) => shade({ temp })), "°C dehors"),
          this._field("Laisser ouvert à", this._number("sd", "Ouverture en pour cent", r.shade.position, 0, 100, (position) => shade({ position })), "%"),
          r.shade.end <= r.shade.start ? h("div.bad", {}, "La fin est avant le début : les volets ne se baisseront pas.") : "",
          s.temp_entity ? "" : h("div.muted", {}, "Sans capteur de température, ils se baisseront tous les jours d'été."));
      }
    } else {
      const cold = (values) => this._edit(name, (v) => { Object.assign(v.cold, values); });
      card.append(h("div.row.line", {}, this._switch("cold", r.cold.enabled, "Garder fermé quand il fait très froid", (enabled) => cold({ enabled })), h("div.grow", {}, "Garder fermé quand il fait très froid")));
      if (r.cold.enabled) {
        card.append(this._field("En dessous de", this._number("ca", "Température en degrés", r.cold.temp, -40, 60, (temp) => cold({ temp })), "°C dehors"),
          h("div.muted", {}, s.temp_entity ? "Ils s'ouvriront plus tard si la température remonte." : "Choisis d'abord un capteur de température, plus haut."));
      }
    }
    return card;
  }

  /* ---------- Settings ---------- */

  _start(data) {
    const s = data.settings;
    const modes = [...new Set([...data.alarm_modes, ...(data.alarm ? [] : s.alarm_modes)])];
    const delays = [0, 5, 10, 15, 30, 45, 60, 120, 240];
    if (!delays.includes(s.delay)) delays.push(s.delay);
    const jitters = [0, 5, 10, 15, 20, 30, 45, 60];
    if (!jitters.includes(s.jitter)) jitters.push(s.jitter);
    return [h("div.two", {},
      h("div.box.pad.stack", {}, h("div", {}, h("h3", {}, "Démarrage automatique"), h("div.muted", {}, "Utilisé quand le mode Automatique est choisi en haut de la page.")),
        !data.alarm && h("div.bad", {}, "Choisis d'abord ton alarme dans l'onglet Réglages."),
        data.alarm && this._field("Démarrer en mode", modes.map((m) => h("button.chip" + (s.alarm_modes.includes(m) ? ".main" : ""), {
          "aria-pressed": String(s.alarm_modes.includes(m)), "data-key": `am${m}`, disabled: this._locked,
          onclick: () => this._edit("alarm_modes", (l) => (l.includes(m) ? l.filter((x) => x !== m) : [...l, m])),
        }, ALARM_MODES[m]))),
        data.alarm && this._field("Attendre avant de démarrer", this._select("delay", "Délai", delays.sort((a, b) => a - b).map((n) => [n, n ? `${n} min` : "Aucun délai"]), s.delay, (v) => this._set("delay", Number(v))))),
      h("div.box.pad.stack", {}, h("h3", {}, "Comportement"),
        this._field("Décaler les horaires", this._select("jitter", "Décalage au hasard", jitters.sort((a, b) => a - b).map((n) => [n, n ? `au hasard, jusqu'à ${n} min` : "jamais"]), s.jitter, (v) => this._set("jitter", Number(v)))),
        h("div.row.line", {}, this._switch("stopoff", s.stop_off, "Éteindre à l'arrêt de la simulation", (v) => this._set("stop_off", v)),
          h("div.grow", {}, "Éteindre à l'arrêt de la simulation", h("div.muted", {}, "Éteint seulement ce que la simulation a allumé. Sinon, tu retrouves la maison allumée en rentrant.")))),
      h("div.box.pad.stack", {}, h("h3", {}, "Qui commande les volets ?"),
        h("div.muted", {}, "Pendant la simulation, c'est elle. Le bloc Nuit ne ferme pas un volet qu'elle garde ouvert."),
        h("div.muted", {}, "Quand tu rentres, c'est le bloc Arrivée, et la simulation s'arrête dès que l'alarme est désactivée."),
        h("div.muted", {}, "Si l'alarme sonne ou s'il y a de la fumée, la simulation ne touche plus à rien jusqu'à la fin de l'alerte."))),
      h("div.muted", {}, "Si tu ajoutes un jour un détecteur de mouvement à l'intérieur, vérifie qu'un volet qui bouge ne déclenche pas l'alarme."),
    ];
  }
}

customElements.define("alertes-cameras-presence", Presence);
};
