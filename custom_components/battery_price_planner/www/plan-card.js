// Dashboard card for Battery Price Planner: prices, plan and expected state of charge.
const TAG = 'battery-price-plan-card';
const DOMAIN = 'battery_price_planner';
const TEXT = {
  en: { title: 'Battery plan', self: 'Normal use', hold: 'Hold', charge: 'Charge', discharge: 'Discharge', until: 'until', then: 'then', price: 'Electricity price', level: 'Expected battery level',
    tap: 'Tap the chart for details', buy: 'buy', sell: 'sell', full: 'full', observe: 'Observe only: this plan is not sent to your battery.', control: 'This plan controls your battery.', saves: 'Expected saving compared with normal use:', none: 'There is no plan right now.', missing: 'Choose the planned mode sensor.', name: 'Battery plan', about: 'Prices, plan and expected battery level' },
  nl: { title: 'Batterijplan', self: 'Normaal gebruik', hold: 'Vasthouden', charge: 'Laden', discharge: 'Ontladen', until: 'tot', then: 'daarna', price: 'Stroomprijs', level: 'Verwacht batterijniveau',
    tap: 'Tik op de grafiek voor details', buy: 'kopen', sell: 'verkopen', full: 'vol', observe: 'Meekijkstand: dit plan wordt niet naar je batterij gestuurd.', control: 'Dit plan stuurt je batterij aan.', saves: 'Verwachte besparing vergeleken met normaal gebruik:', none: 'Er is nu geen plan.', missing: 'Kies de sensor met de geplande stand.', name: 'Batterijplan', about: 'Prijzen, plan en verwacht batterijniveau' },
};
const words = (hass) => TEXT[(hass?.language || navigator.language || 'en').slice(0, 2)] || TEXT.en;
const isPlan = (hass, id) => hass?.entities?.[id]?.platform === DOMAIN && Array.isArray(hass.states[id]?.attributes.forecast?.buy);

const STYLE = `
:host { display: block; --charge: var(--plan-charge-color, #1a9aa0); --discharge: var(--plan-discharge-color, #dd7a2c);
  --ink: var(--primary-text-color); --soft: var(--secondary-text-color); --line: var(--divider-color); }
ha-card { padding: 16px; color: var(--ink); box-sizing: border-box; height: 100%; }
.title { font-size: 14px; color: var(--soft); }
.now { font-size: 22px; font-weight: 600; line-height: 1.3; }
.sub, .note { font-size: 14px; color: var(--soft); }
.note { margin: 10px 0 0; line-height: 1.45; }
.read { min-height: 36px; margin-top: 10px; font-size: 13px; line-height: 18px; color: var(--soft); font-variant-numeric: tabular-nums; }
.chart { position: relative; touch-action: pan-y; cursor: crosshair; }
.label { font-size: 12px; color: var(--soft); margin: 8px 0 4px; }
svg { display: block; width: 100%; overflow: visible; }
.price { height: 110px; } .soc { height: 72px; background: linear-gradient(var(--line), var(--line)) center / 100% 1px no-repeat; }
.self { fill: var(--line); } .hold { fill: var(--soft); opacity: .55; } .charge { fill: var(--charge); } .discharge { fill: var(--discharge); }
.band { opacity: .2; } .band.self { opacity: 0; } .band.hold { opacity: .12; }
.level { fill: none; stroke: var(--ink); stroke-width: 2.5; stroke-linejoin: round; vector-effect: non-scaling-stroke; }
.zero { stroke: var(--soft); vector-effect: non-scaling-stroke; }
.pick { position: absolute; top: 0; bottom: 0; width: 2px; margin-left: -1px; background: var(--ink); border-radius: 1px; pointer-events: none; }
.pick[hidden] { display: none; }
.axis { position: relative; height: 18px; margin-top: 4px; font-size: 12px; color: var(--soft); font-variant-numeric: tabular-nums; }
.axis span { position: absolute; transform: translateX(-50%); white-space: nowrap; }
.legend { display: flex; flex-wrap: wrap; gap: 4px 16px; margin-top: 8px; font-size: 13px; color: var(--soft); }
.legend svg { width: 10px; height: 10px; display: inline-block; margin-right: 6px; }`;

class PlanCard extends HTMLElement {
  static getStubConfig(hass) { return { entity: Object.keys(hass.states).find((id) => isPlan(hass, id)) || '' }; }
  static getConfigForm() { return { schema: [{ name: 'entity', selector: { entity: { filter: { integration: DOMAIN, domain: 'sensor' } } } }, { name: 'title', selector: { text: {} } }] }; }
  setConfig(config) {
    this._config = config;
    this._drawn = null;
    if (!this.shadowRoot) {
      this.attachShadow({ mode: 'open' }).innerHTML = `<style>${STYLE}</style><ha-card>
        <div class="title"></div><div class="now"></div><div class="sub"></div>
        <div class="body"><div class="read"></div><div class="chart"><div class="label l1"></div><div class="price"></div><div class="label l2"></div><div class="soc"></div><div class="pick" hidden></div></div>
        <div class="axis"></div><div class="legend"></div><p class="note saving"></p></div><p class="note observe"></p></ha-card>`;
      const chart = this._$('.chart');
      const point = (e) => { const r = chart.getBoundingClientRect(); this._pick = (e.clientX - r.left) / r.width; this._read(); };
      chart.addEventListener('pointermove', point);
      chart.addEventListener('pointerdown', point);
      chart.addEventListener('pointerleave', () => { this._pick = null; this._read(); });
    }
    if (this._hass) this.hass = this._hass;
  }
  getCardSize() { return 6; }
  getGridOptions() { return { columns: 12, min_columns: 6, rows: 'auto' }; }
  _$(q) { return this.shadowRoot.querySelector(q); }

  set hass(hass) {
    this._hass = hass;
    const id = this._config?.entity || Object.keys(hass.states).find((key) => isPlan(hass, key));
    const state = hass.states[id];
    if (this._drawn && this._drawn.state === state && this._drawn.language === hass.language) return;
    this._drawn = { state, language: hass.language };
    this._id = id;
    this._draw(state);
  }

  _time(date) { return date.toLocaleTimeString(this._hass.language, { hour: '2-digit', minute: '2-digit', timeZone: this._zone, hour12: this._hour12 }); }
  _money(value) { return new Intl.NumberFormat(this._hass.language, { style: 'currency', currency: this._hass.config.currency || 'EUR', maximumFractionDigits: 3 }).format(value); }

  _draw(state) {
    const t = this._t = words(this._hass), a = state?.attributes, f = a?.forecast;
    // Follow the time zone and clock that the user chose in Home Assistant.
    const locale = this._hass.locale || {};
    this._zone = locale.time_zone === 'local' ? undefined : this._hass.config.time_zone;
    this._hour12 = { 12: true, 24: false }[locale.time_format];
    this._$('.title').textContent = this._config.title || t.title;
    this._$('.body').style.display = f ? '' : 'none';
    this._$('.observe').textContent = a ? (a.observe_only === false ? t.control : t.observe) : '';
    this._f = f;
    if (!f) {
      this._$('.now').textContent = state ? t.none : t.missing;
      this._$('.sub').textContent = '';
      return;
    }
    const n = f.buy.length, begin = this._begin = new Date(f.begin), at = this._at = (i) => new Date(+begin + i * f.minutes * 60000);
    const [current, next] = a.plan;
    this._$('.now').textContent = `${t[current.mode]} ${t.until} ${this._time(new Date(current.end))}`;
    this._$('.sub').textContent = next ? `${t.then} ${t[next.mode].toLowerCase()} ${t.until} ${this._time(new Date(next.end))}` : '';
    this._$('.l1').textContent = t.price;
    this._$('.l2').textContent = t.level;

    const top = Math.max(...f.buy, 0.001), low = Math.min(0, ...f.buy), y = (v) => (top - v) / (top - low) * 100;
    const gap = n > 100 ? 0.12 : 0.08;
    this._$('.price').innerHTML = `<svg class="price" viewBox="0 0 ${n} 100" preserveAspectRatio="none" role="img" aria-label="${t.price}">${f.buy.map((v, i) =>
      `<rect class="${f.mode[i]}" x="${i + gap / 2}" width="${1 - gap}" y="${Math.min(y(v), y(0)).toFixed(2)}" height="${Math.max(0.6, Math.abs(y(v) - y(0))).toFixed(2)}"/>`).join('')}${low < 0 ? `<line class="zero" x1="0" x2="${n}" y1="${y(0)}" y2="${y(0)}"/>` : ''}</svg>`;
    const bands = a.plan.map((b) => { const x = (new Date(b.start) - begin) / 60000 / f.minutes, w = (new Date(b.end) - new Date(b.start)) / 60000 / f.minutes; return `<rect class="band ${b.mode}" x="${x}" width="${w}" y="0" height="100"/>`; }).join('');
    this._$('.soc').innerHTML = `<svg class="soc" viewBox="0 0 ${n} 100" preserveAspectRatio="none" role="img" aria-label="${t.level}">${bands}<polyline class="level" points="${f.soc.map((v, i) => `${i},${(100 - v).toFixed(1)}`).join(' ')}"/></svg>`;

    const every = n * f.minutes > 1800 ? 6 : 4, marks = [];
    for (let i = 0; i < n; i++) {
      const [h, m] = at(i).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: this._zone }).split(':').map(Number);
      // Leave out labels that would be cut off at the edges.
      if (m === 0 && h % every === 0 && i / n > 0.04 && i / n < 0.96) marks.push(`<span style="left:${i / n * 100}%">${h === 0 ? at(i).toLocaleDateString(this._hass.language, { weekday: 'short', timeZone: this._zone }) : this._time(at(i))}</span>`);
    }
    this._$('.axis').innerHTML = marks.join('');
    this._$('.legend').innerHTML = ['charge', 'discharge', 'hold', 'self'].filter((m) => f.mode.includes(m)).map((m) => `<span><svg viewBox="0 0 10 10"><rect class="${m}" width="10" height="10" rx="3"/></svg>${t[m]}</span>`).join('');
    const saving = Object.keys(this._hass.states).find((id) => this._hass.entities?.[id]?.translation_key === 'expected_saving' && this._hass.entities[id].device_id === this._hass.entities[this._id]?.device_id);
    const amount = parseFloat(this._hass.states[saving]?.state);
    this._$('.saving').textContent = Number.isFinite(amount) ? `${t.saves} ${new Intl.NumberFormat(this._hass.language, { style: 'currency', currency: this._hass.config.currency || 'EUR' }).format(amount)}.` : '';
    this._read();
  }

  _read() {
    const f = this._f, pick = this._$('.pick');
    if (!f) return;
    pick.hidden = this._pick == null;
    if (this._pick == null) { this._$('.read').textContent = this._t.tap; return; }
    const i = Math.max(0, Math.min(f.buy.length - 1, Math.floor(this._pick * f.buy.length))), t = this._t;
    pick.style.left = `${(i + 0.5) / f.buy.length * 100}%`;
    const day = this._at(i).toLocaleDateString(this._hass.language, { weekday: 'short', timeZone: this._zone });
    this._$('.read').textContent = `${day} ${this._time(this._at(i))}–${this._time(this._at(i + 1))}: ${t[f.mode[i]].toLowerCase()} · ${t.buy} ${this._money(f.buy[i])}, ${t.sell} ${this._money(f.sell[i])} · ${Math.round(f.soc[i])}% ${t.full}`;
  }
}

if (!customElements.get(TAG)) {
  customElements.define(TAG, PlanCard);
  window.customCards = window.customCards || [];
  const t = words({ language: document.documentElement.lang });
  window.customCards.push({ type: TAG, name: t.name, description: t.about, preview: true });
}
