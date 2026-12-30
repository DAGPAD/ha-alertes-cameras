/* Settings page of the Alertes caméras integration. */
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
const TABS = [["cameras", "Caméras"], ["history", "Dernières alertes"], ["settings", "Réglages"]];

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
  main > .card:not(.status, .warn) { width: 100%; max-width: 760px; }
  /* As many cameras side by side as the screen allows. */
  .cameras { display: grid; gap: 12px; align-items: start; grid-template-columns: repeat(auto-fit, minmax(min(100%, 225px), 1fr)); }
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
  node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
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
    if (first && this.isConnected) this._subscribe();
  }

  set narrow(narrow) {
    if (narrow === this._narrow) return;
    this._narrow = narrow;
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
    const key = active?.dataset?.key;
    const data = this._data;
    const scroll = this.shadowRoot.querySelector(".tabs")?.scrollLeft;
    const page = !data
      ? [h("p.muted", {}, this._error || "Chargement…")]
      : [this._status(data), ...this._warnings(data), this._tabBar(), ...this[`_${this._tab}`](data)];
    this.shadowRoot.replaceChildren(
      h("style", {}, STYLE),
      h("div.bar", {},
        this._narrow && h("button", {
          "aria-label": "Menu", "data-key": "menu",
          onclick: () => this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true })),
        }, icon("mdi:menu")),
        "Alertes caméras"),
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
    let title = "Les alertes sont actives";
    let detail = data.alarm ? `Alarme : ${(MODES[data.mode] || ["état inconnu"])[0].toLowerCase()}` : "Sans lien avec une alarme";
    if (data.paused) {
      title = "Les alertes sont en pause";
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
    const go = (text, label) => h("div.card.pad.warn.row", {}, h("div.grow", {}, text),
      label && h("button.chip", { "data-key": "go", onclick: () => { this._tab = "settings"; this._render(); } }, label));
    if (this._locked) list.push(go("Seul un administrateur de Home Assistant peut changer ces réglages."));
    if (!data.phones.some((p) => p.selected)) list.push(go("Aucun téléphone choisi : aucune alerte ne sera envoyée.", "Choisir"));
    if (!data.alarm_available) list.push(go("L'alarme ne répond pas. Les alertes suivent son dernier état connu, ou le niveau le plus fort s'il est inconnu.", "Voir"));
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

  /* ---------- History ---------- */

  _history(data) {
    if (!data.history.length) {
      return [h("div.card.pad", {}, h("h2", {}, "Aucune alerte pour l'instant"), h("p.muted", {}, "Les 50 dernières alertes s'afficheront ici."))];
    }
    return [h("div.card", {}, data.history.map((item) => h("div.item", {},
      item.image
        ? h("a.shot", { href: item.image, target: "_blank", rel: "noopener" }, h("img", { src: item.image, alt: `Photo de ${item.camera}`, loading: "lazy" }))
        : h("div.shot", {}, icon("mdi:image-off-outline")),
      h("div.grow", {}, h("div", {}, item.message), h("div.muted", {}, `${item.camera}, ${this._time(item.time, { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}`),
        h("div.badges", {}, h("i", {}, h(`span.dot.${item.level}`), LEVELS[item.level].name),
          MODES[item.mode] && item.mode !== "always" && h("i", {}, `Alarme : ${MODES[item.mode][0].toLowerCase()}`)),
        item.errors.map((e) => h("div.bad", {}, `Non envoyée à ${e}`)),
        !item.sent && !item.errors.length && h("div.bad", {}, "Aucun téléphone choisi")))))];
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
    return [
      h("div.card", {}, h("div.pad", {}, h("h2", {}, "Envoyer les alertes à")),
        phones.length ? phones : h("div.pad.muted", {}, "Aucun téléphone. Installe l'appli Home Assistant sur ton téléphone et connecte-la à ta maison.")),
      h("div.card.pad", { style: "display:grid;gap:12px" }, h("h2", {}, "Essayer"),
        Object.entries(LEVELS).slice(1).map(([level, info]) => h("div.row", { style: "flex-wrap:nowrap" }, icon(info.icon),
          h("div.grow", {}, info.name, h("div.muted", {}, info.help)),
          h("button.chip", { "data-key": `test${level}`, "aria-label": `Essayer ${info.name}`, disabled: this._locked || !chosen.length, onclick: () => this._test(level) }, "Envoyer")))),
      h("div.card.pad", { style: "display:grid;gap:12px" }, h("h2", {}, "Alarme"),
        h("div.muted", {}, "Le niveau de chaque alerte dépend de l'état de cette alarme."),
        this._select("alarm", "Alarme", [["", "Aucune, toujours le même niveau"], ...alarms], data.alarm || "",
          (v) => this._call("settings", { changes: { alarm: v || null } }))),
    ];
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
