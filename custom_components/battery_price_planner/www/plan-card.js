// Dashboard card for Battery Price Planner: prices, plan and expected state of charge.
const TAG = 'battery-price-plan-card';
const DOMAIN = 'battery_price_planner';
const TEXT = {
  en: {"title": "Battery plan", "self": "Normal use", "hold": "Hold", "charge": "Charge", "discharge": "Discharge", "until": "until", "then": "then", "price": "Electricity price", "level": "Battery level (dashed: expected)", "tap": "Tap the chart for details", "buy": "buy", "sell": "sell", "full": "full", "observe": "Observe only: this plan is not sent to your battery.", "control": "This plan controls your battery.", "saves": "Expected saving compared with normal use:", "none": "There is no plan right now.", "missing": "Choose the planned mode sensor.", "edit": "Change", "done": "Done", "hint": "Drag a block, or tap it for more options.", "addc": "+ Charge", "addd": "+ Discharge", "earlier": "Earlier", "later": "Later", "shorter": "Shorter", "longer": "Longer", "remove": "Remove", "reset": "Back to suggested plan", "changed": "You changed this plan.", "costs": "This plan costs {m} more than the suggested one.", "failed": "That did not work. Try again.", "lane": "Blocks", "about": "Prices, plan and expected battery level", "today": "Today", "tomorrow": "Tomorrow", "both": "Both", "nowl": "Now", "past": "Before now you see what the battery really did.", "own": "Your battery", "best": "Best choice today"},
  nl: {"title": "Batterijplan", "self": "Normaal gebruik", "hold": "Vasthouden", "charge": "Laden", "discharge": "Ontladen", "until": "tot", "then": "daarna", "price": "Stroomprijs", "level": "Batterijniveau (stippellijn: verwacht)", "tap": "Tik op de grafiek voor details", "buy": "kopen", "sell": "verkopen", "full": "vol", "observe": "Meekijkstand: dit plan wordt niet naar je batterij gestuurd.", "control": "Dit plan stuurt je batterij aan.", "saves": "Verwachte besparing vergeleken met normaal gebruik:", "none": "Er is nu geen plan.", "missing": "Kies de sensor met de geplande stand.", "edit": "Aanpassen", "done": "Klaar", "hint": "Sleep een blok, of tik erop voor meer opties.", "addc": "+ Laden", "addd": "+ Ontladen", "earlier": "Eerder", "later": "Later", "shorter": "Korter", "longer": "Langer", "remove": "Weghalen", "reset": "Terug naar het voorstel", "changed": "Je hebt dit plan aangepast.", "costs": "Dit plan kost {m} meer dan het voorstel.", "failed": "Dat is niet gelukt. Probeer het opnieuw.", "lane": "Blokken", "about": "Prijzen, plan en verwacht batterijniveau", "today": "Vandaag", "tomorrow": "Morgen", "both": "Beide", "nowl": "Nu", "past": "Vóór nu zie je wat de batterij echt deed.", "own": "Jouw batterij", "best": "Beste keuze vandaag"},
  de: {"title": "Batterieplan", "self": "Normalbetrieb", "hold": "Halten", "charge": "Laden", "discharge": "Entladen", "until": "bis", "then": "danach", "price": "Strompreis", "level": "Batteriestand (gestrichelt: erwartet)", "tap": "Für Details auf das Diagramm tippen", "buy": "kaufen", "sell": "verkaufen", "full": "voll", "observe": "Nur beobachten: Dieser Plan wird nicht an deine Batterie gesendet.", "control": "Dieser Plan steuert deine Batterie.", "saves": "Erwartete Ersparnis gegenüber dem Normalbetrieb:", "none": "Zurzeit gibt es keinen Plan.", "missing": "Wähle den Sensor mit dem geplanten Modus.", "edit": "Ändern", "done": "Fertig", "hint": "Ziehe einen Block oder tippe darauf für mehr Optionen.", "addc": "+ Laden", "addd": "+ Entladen", "earlier": "Früher", "later": "Später", "shorter": "Kürzer", "longer": "Länger", "remove": "Entfernen", "reset": "Zurück zum Vorschlag", "changed": "Du hast diesen Plan geändert.", "costs": "Dieser Plan kostet {m} mehr als der Vorschlag.", "failed": "Das hat nicht geklappt. Versuche es noch einmal.", "lane": "Blöcke", "about": "Preise, Plan und erwarteter Batteriestand", "today": "Heute", "tomorrow": "Morgen", "both": "Beide", "nowl": "Jetzt", "past": "Vor „Jetzt“ siehst du, was die Batterie wirklich gemacht hat.", "own": "Deine Batterie", "best": "Beste Wahl heute"},
  fr: {"title": "Plan de la batterie", "self": "Usage normal", "hold": "Maintien", "charge": "Charge", "discharge": "Décharge", "until": "jusqu’à", "then": "puis", "price": "Prix de l’électricité", "level": "Niveau de la batterie (pointillés : prévu)", "tap": "Touchez le graphique pour les détails", "buy": "achat", "sell": "vente", "full": "de charge", "observe": "Observation : ce plan n’est pas envoyé à votre batterie.", "control": "Ce plan pilote votre batterie.", "saves": "Économie prévue par rapport à l’usage normal :", "none": "Il n’y a pas de plan pour le moment.", "missing": "Choisissez le capteur du mode prévu.", "edit": "Modifier", "done": "Terminé", "hint": "Faites glisser un bloc, ou touchez-le pour plus d’options.", "addc": "+ Charge", "addd": "+ Décharge", "earlier": "Plus tôt", "later": "Plus tard", "shorter": "Plus court", "longer": "Plus long", "remove": "Supprimer", "reset": "Revenir au plan proposé", "changed": "Vous avez modifié ce plan.", "costs": "Ce plan coûte {m} de plus que celui proposé.", "failed": "Cela n’a pas fonctionné. Réessayez.", "lane": "Blocs", "about": "Prix, plan et niveau prévu de la batterie", "today": "Aujourd’hui", "tomorrow": "Demain", "both": "Les deux", "nowl": "Maint.", "past": "Avant maintenant, vous voyez ce que la batterie a réellement fait.", "own": "Votre batterie", "best": "Meilleur choix aujourd’hui"},
  es: {"title": "Plan de la batería", "self": "Uso normal", "hold": "Mantener", "charge": "Cargar", "discharge": "Descargar", "until": "hasta las", "then": "después", "price": "Precio de la electricidad", "level": "Nivel de la batería (línea discontinua: previsto)", "tap": "Toca el gráfico para ver los detalles", "buy": "compra", "sell": "venta", "full": "de carga", "observe": "Solo observar: este plan no se envía a tu batería.", "control": "Este plan controla tu batería.", "saves": "Ahorro previsto respecto al uso normal:", "none": "Ahora no hay ningún plan.", "missing": "Elige el sensor del modo previsto.", "edit": "Cambiar", "done": "Listo", "hint": "Arrastra un bloque, o tócalo para ver más opciones.", "addc": "+ Cargar", "addd": "+ Descargar", "earlier": "Antes", "later": "Después", "shorter": "Más corto", "longer": "Más largo", "remove": "Quitar", "reset": "Volver al plan propuesto", "changed": "Has cambiado este plan.", "costs": "Este plan cuesta {m} más que el propuesto.", "failed": "No ha funcionado. Inténtalo de nuevo.", "lane": "Bloques", "about": "Precios, plan y nivel previsto de la batería", "today": "Hoy", "tomorrow": "Mañana", "both": "Ambos", "nowl": "Ahora", "past": "Antes de ahora ves lo que la batería hizo de verdad.", "own": "Tu batería", "best": "Mejor opción de hoy"},
  it: {"title": "Piano della batteria", "self": "Uso normale", "hold": "Mantieni", "charge": "Carica", "discharge": "Scarica", "until": "fino alle", "then": "poi", "price": "Prezzo dell’elettricità", "level": "Livello della batteria (tratteggiato: previsto)", "tap": "Tocca il grafico per i dettagli", "buy": "acquisto", "sell": "vendita", "full": "di carica", "observe": "Solo osservazione: questo piano non viene inviato alla batteria.", "control": "Questo piano controlla la batteria.", "saves": "Risparmio previsto rispetto all’uso normale:", "none": "Al momento non c’è un piano.", "missing": "Scegli il sensore della modalità prevista.", "edit": "Modifica", "done": "Fatto", "hint": "Trascina un blocco, o toccalo per altre opzioni.", "addc": "+ Carica", "addd": "+ Scarica", "earlier": "Prima", "later": "Dopo", "shorter": "Più corto", "longer": "Più lungo", "remove": "Togli", "reset": "Torna al piano proposto", "changed": "Hai modificato questo piano.", "costs": "Questo piano costa {m} in più di quello proposto.", "failed": "Non ha funzionato. Riprova.", "lane": "Blocchi", "about": "Prezzi, piano e livello previsto della batteria", "today": "Oggi", "tomorrow": "Domani", "both": "Entrambi", "nowl": "Ora", "past": "Prima di adesso vedi che cosa ha fatto davvero la batteria.", "own": "La tua batteria", "best": "Scelta migliore di oggi"},
  pl: {"title": "Plan magazynu energii", "self": "Normalna praca", "hold": "Wstrzymanie", "charge": "Ładowanie", "discharge": "Rozładowanie", "until": "do", "then": "potem", "price": "Cena energii", "level": "Poziom naładowania (linia przerywana: prognoza)", "tap": "Dotknij wykresu, aby zobaczyć szczegóły", "buy": "zakup", "sell": "sprzedaż", "full": "naładowania", "observe": "Tylko podgląd: ten plan nie jest wysyłany do magazynu energii.", "control": "Ten plan steruje magazynem energii.", "saves": "Przewidywana oszczędność względem normalnej pracy:", "none": "Obecnie nie ma planu.", "missing": "Wybierz czujnik planowanego trybu.", "edit": "Zmień", "done": "Gotowe", "hint": "Przeciągnij blok albo dotknij go, aby zobaczyć więcej opcji.", "addc": "+ Ładowanie", "addd": "+ Rozładowanie", "earlier": "Wcześniej", "later": "Później", "shorter": "Krócej", "longer": "Dłużej", "remove": "Usuń", "reset": "Wróć do proponowanego planu", "changed": "Ten plan został przez Ciebie zmieniony.", "costs": "Ten plan kosztuje o {m} więcej niż proponowany.", "failed": "Nie udało się. Spróbuj ponownie.", "lane": "Bloki", "about": "Ceny, plan i przewidywany poziom naładowania", "today": "Dzisiaj", "tomorrow": "Jutro", "both": "Oba dni", "nowl": "Teraz", "past": "Przed chwilą obecną widać, co magazyn naprawdę robił.", "own": "Twój magazyn", "best": "Najlepszy wybór na dziś"},
  sv: {"title": "Batteriplan", "self": "Normal drift", "hold": "Håll", "charge": "Ladda", "discharge": "Ladda ur", "until": "till", "then": "sedan", "price": "Elpris", "level": "Batterinivå (streckad: förväntad)", "tap": "Tryck på diagrammet för detaljer", "buy": "köp", "sell": "sälj", "full": "laddat", "observe": "Endast visning: planen skickas inte till ditt batteri.", "control": "Planen styr ditt batteri.", "saves": "Förväntad besparing jämfört med normal drift:", "none": "Det finns ingen plan just nu.", "missing": "Välj sensorn med planerat läge.", "edit": "Ändra", "done": "Klar", "hint": "Dra ett block, eller tryck på det för fler alternativ.", "addc": "+ Ladda", "addd": "+ Ladda ur", "earlier": "Tidigare", "later": "Senare", "shorter": "Kortare", "longer": "Längre", "remove": "Ta bort", "reset": "Tillbaka till föreslagen plan", "changed": "Du har ändrat planen.", "costs": "Planen kostar {m} mer än den föreslagna.", "failed": "Det fungerade inte. Försök igen.", "lane": "Block", "about": "Priser, plan och förväntad batterinivå", "today": "I dag", "tomorrow": "I morgon", "both": "Båda", "nowl": "Nu", "past": "Före nu ser du vad batteriet faktiskt gjorde.", "own": "Ditt batteri", "best": "Bästa valet i dag"},
  da: {"title": "Batteriplan", "self": "Normal drift", "hold": "Hold", "charge": "Oplad", "discharge": "Aflad", "until": "indtil", "then": "derefter", "price": "Elpris", "level": "Batteriniveau (stiplet: forventet)", "tap": "Tryk på diagrammet for detaljer", "buy": "køb", "sell": "salg", "full": "opladet", "observe": "Kun visning: planen sendes ikke til dit batteri.", "control": "Planen styrer dit batteri.", "saves": "Forventet besparelse i forhold til normal drift:", "none": "Der er ingen plan lige nu.", "missing": "Vælg sensoren med den planlagte tilstand.", "edit": "Ændr", "done": "Færdig", "hint": "Træk i en blok, eller tryk på den for flere muligheder.", "addc": "+ Oplad", "addd": "+ Aflad", "earlier": "Tidligere", "later": "Senere", "shorter": "Kortere", "longer": "Længere", "remove": "Fjern", "reset": "Tilbage til den foreslåede plan", "changed": "Du har ændret planen.", "costs": "Planen koster {m} mere end den foreslåede.", "failed": "Det virkede ikke. Prøv igen.", "lane": "Blokke", "about": "Priser, plan og forventet batteriniveau", "today": "I dag", "tomorrow": "I morgen", "both": "Begge", "nowl": "Nu", "past": "Før nu ser du, hvad batteriet faktisk gjorde.", "own": "Dit batteri", "best": "Bedste valg i dag"},
  nb: {"title": "Batteriplan", "self": "Normal drift", "hold": "Hold", "charge": "Lad", "discharge": "Lad ut", "until": "til", "then": "deretter", "price": "Strømpris", "level": "Batterinivå (stiplet: forventet)", "tap": "Trykk på diagrammet for detaljer", "buy": "kjøp", "sell": "salg", "full": "ladet", "observe": "Bare visning: planen sendes ikke til batteriet ditt.", "control": "Planen styrer batteriet ditt.", "saves": "Forventet besparelse sammenlignet med normal drift:", "none": "Det finnes ingen plan akkurat nå.", "missing": "Velg sensoren med planlagt modus.", "edit": "Endre", "done": "Ferdig", "hint": "Dra en blokk, eller trykk på den for flere valg.", "addc": "+ Lad", "addd": "+ Lad ut", "earlier": "Tidligere", "later": "Senere", "shorter": "Kortere", "longer": "Lengre", "remove": "Fjern", "reset": "Tilbake til den foreslåtte planen", "changed": "Du har endret planen.", "costs": "Planen koster {m} mer enn den foreslåtte.", "failed": "Det virket ikke. Prøv igjen.", "lane": "Blokker", "about": "Priser, plan og forventet batterinivå", "today": "I dag", "tomorrow": "I morgen", "both": "Begge", "nowl": "Nå", "past": "Før nå ser du hva batteriet faktisk gjorde.", "own": "Batteriet ditt", "best": "Beste valg i dag"},
};
const words = (hass) => TEXT[(hass?.language || navigator.language || 'en').slice(0, 2)] || TEXT.en;
// German writes nouns with a capital.
const lower = (text) => (text === TEXT.de.self ? text : text.toLowerCase());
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
.label { position: relative; z-index: 1; width: fit-content; padding-right: 4px; background: var(--card-background-color, #fff); font-size: 12px; color: var(--soft); margin: 8px 0 4px; }
svg { display: block; width: 100%; overflow: hidden; }
.past { opacity: .5; } .none { fill: var(--line); opacity: .6; }
.days { display: flex; gap: 8px; margin-top: 12px; } .days button { min-height: 36px; }
.nowline { position: absolute; top: 0; bottom: 0; border-left: 2px solid var(--ink); margin-left: -1px; pointer-events: none; }
.nowline span { position: absolute; top: -2px; left: 5px; font-size: 12px; font-weight: 600; background: var(--card-background-color, #fff); padding: 0 3px; border-radius: 3px; }
.nowline.end span { left: auto; right: 6px; }
.price { height: 110px; } .soc { height: 72px; background: linear-gradient(var(--line), var(--line)) center / 100% 1px no-repeat; }
.self { fill: var(--line); } .hold { fill: var(--soft); opacity: .55; } .charge { fill: var(--charge); } .discharge { fill: var(--discharge); }
.band { opacity: .2; } .band.self { opacity: 0; } .band.hold { opacity: .12; }
.level { fill: none; stroke: var(--ink); stroke-width: 2.5; stroke-linejoin: round; vector-effect: non-scaling-stroke; } .level.expected { stroke-dasharray: 7 5; }
.zero { stroke: var(--soft); vector-effect: non-scaling-stroke; }
.pick { position: absolute; top: 0; bottom: 0; width: 2px; margin-left: -1px; background: var(--ink); border-radius: 1px; pointer-events: none; }
.pick[hidden] { display: none; }
[hidden] { display: none !important; }
.top { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
button { font: inherit; font-size: 14px; min-height: 40px; padding: 0 14px; border: 1px solid var(--line); border-radius: 20px; background: none; color: var(--ink); cursor: pointer; }
button:focus-visible, .block:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
button[aria-pressed=true] { background: var(--ink); color: var(--card-background-color, #fff); border-color: var(--ink); }
button:disabled { opacity: .5; cursor: default; }
/* One cell per hour, filled per quarter. */
.cells { display: flex; margin: 0 -1px 6px; }
.cell { position: relative; flex: 1 1 0; min-width: 0; height: 18px; margin: 0 1px; display: flex; overflow: hidden; border-radius: 4px; background: color-mix(in srgb, var(--line) 60%, transparent); }
.cell i { flex: 1 1 0; } .cell .charge { background: var(--charge); } .cell .discharge { background: var(--discharge); }
.cell.empty { background: none; box-shadow: inset 0 0 0 1px var(--line); }
.lane { position: relative; height: 44px; margin-top: 8px; border-radius: 8px; background: color-mix(in srgb, var(--line) 45%, transparent); }
.block { position: absolute; top: 4px; bottom: 4px; padding: 0; min-height: 0; min-width: 6px; border: 0; border-radius: 6px; background: var(--charge); touch-action: none; cursor: grab; }
.block::before { content: ''; position: absolute; inset: -4px -9px; }
.block.discharge { background: var(--discharge); } .block.hold { background: var(--soft); } .block.self { background: var(--line); }
.block.mine { box-shadow: 0 0 0 2px var(--card-background-color, #fff), 0 0 0 4px var(--ink); }
.block.on::after { content: ''; position: absolute; left: 50%; bottom: -10px; width: 6px; height: 6px; margin-left: -3px; border-radius: 50%; background: var(--ink); }
.soc, .price { transition: opacity .2s; } .busy .soc, .busy .price { opacity: .6; transition-delay: .4s; }
.panel { margin-top: 12px; font-size: 14px; } .panel p { margin: 0 0 8px; color: var(--soft); } .panel p.what { color: var(--ink); font-weight: 600; font-variant-numeric: tabular-nums; }
.row { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 8px; }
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
        <div class="top"><div><div class="title"></div><div class="now"></div><div class="sub"></div></div><button class="edit"></button></div>
        <div class="body"><div class="days" role="group" hidden></div><div class="read"></div><div class="chart"><div class="label l1"></div><div class="price"></div><div class="label l2"></div><div class="soc"></div><div class="nowline" hidden><span></span></div><div class="pick" hidden></div></div>
        <div class="hours" hidden></div><div class="lane" role="group" hidden></div><div class="axis"></div><div class="panel" hidden></div><div class="legend"></div><p class="note past-note"></p><p class="note saving"></p><p class="note changed" hidden></p><button class="reset" hidden></button></div><p class="note observe"></p></ha-card>`;
      const chart = this._$('.chart');
      const point = (e) => { const r = chart.getBoundingClientRect(); this._pick = (e.clientX - r.left) / r.width; this._read(); };
      chart.addEventListener('pointermove', point);
      chart.addEventListener('pointerdown', point);
      this._$('.days').addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) { this._view = b.dataset.view; this._pick = this._selected = null; this._draw(this._drawn.state); } });
      this._$('.edit').addEventListener('click', () => { this._editing = !this._editing; this._selected = null; this._drawEdit(); });
      this._$('.reset').addEventListener('click', () => { this._selected = null; this._jobs = (this._jobs || []).filter((j) => j.started); this._change({ reset: true }); });
      this._$('.panel').addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) this._press(b.dataset.do); });
      const lane = this._$('.lane');
      lane.addEventListener('pointerdown', (e) => this._grab(e));
      lane.addEventListener('pointermove', (e) => this._drag(e));
      lane.addEventListener('pointerup', () => this._drop(true));
      lane.addEventListener('pointercancel', () => this._drop(false));
      // Keyboard and screen readers select a block without a pointer.
      lane.addEventListener('click', (e) => { const el = e.target.closest('.block'); if (el && e.detail === 0) { this._select(this._blocks[el.dataset.i]); } });
      chart.addEventListener('pointerleave', () => { this._pick = null; this._read(); });
    }
    if (this._hass) this.hass = this._hass;
  }
  getCardSize() { return 6; }
  getGridOptions() { return { columns: 12, min_columns: 6, rows: 'auto' }; }
  _$(q) { return this.shadowRoot.querySelector(q); }

  set hass(hass) {
    this._hass = hass;
    if (this._hold) return; // Do not redraw under a finger that is dragging.
    const id = this._config?.entity || Object.keys(hass.states).find((key) => isPlan(hass, key));
    const state = hass.states[id];
    if (this._drawn && this._drawn.state === state && this._drawn.language === hass.language) return;
    this._drawn = { state, language: hass.language };
    this._id = id;
    this._draw(state);
  }

  _time(date) { return date.toLocaleTimeString(this._hass.language, { hour: '2-digit', minute: '2-digit', timeZone: this._zone, hour12: this._hour12 }); }
  _money(value) { return new Intl.NumberFormat(this._hass.language, { style: 'currency', currency: this._hass.config.currency || 'EUR', maximumFractionDigits: 3 }).format(value); }

  // Join today until now and the plan into one time line.
  _whole(a) {
    const f = a?.forecast, p = a?.past;
    this._now = p?.buy.length || 0;
    if (!f || !this._now) return f;
    return { ...f, begin: p.begin, buy: [...p.buy, ...f.buy], sell: [...p.sell, ...f.sell], mode: [...p.mode, ...f.mode], soc: [...p.soc, ...f.soc] };
  }

  _draw(state) {
    const t = this._t = words(this._hass), a = state?.attributes, f = this._whole(a);
    // Follow the time zone and clock that the user chose in Home Assistant.
    const locale = this._hass.locale || {};
    this._zone = locale.time_zone === 'local' ? undefined : this._hass.config.time_zone;
    this._hour12 = { 12: true, 24: false }[locale.time_format];
    this._$('.title').textContent = this._config.title || t.title;
    this._$('.body').style.display = f ? '' : 'none';
    this._$('.observe').textContent = f ? (a.observe_only === false ? t.control : t.observe) : '';
    this._f = f;
    this._a = a;
    this._$('.edit').hidden = !f;
    if (!f) {
      this._$('.now').textContent = state ? t.none : t.missing;
      this._$('.sub').textContent = '';
      return;
    }
    const n = f.buy.length;
    // After midnight the time line starts at another day. Forget what was not sent yet.
    if (this._begin && +this._begin !== +new Date(f.begin)) { this._jobs = (this._jobs || []).filter((j) => j.started); this._selected = null; }
    this._begin = new Date(f.begin);
    this._at = (i) => new Date(+this._begin + i * f.minutes * 60000);
    const at = this._at, now = this._now;
    const [current, next] = a.plan;
    this._$('.now').textContent = `${t[current.mode]} ${t.until} ${this._time(new Date(current.end))}`;
    this._$('.sub').textContent = next ? `${t.then} ${lower(t[next.mode])} ${t.until} ${this._time(new Date(next.end))}` : '';
    this._$('.l1').textContent = t.price;
    this._$('.l2').textContent = t.level;

    // The part of the time line that is shown: today, tomorrow or both.
    const day = (i) => at(i).toLocaleDateString('en-CA', { timeZone: this._zone }), today = day(now);
    let midnight = now;
    while (midnight < n && day(midnight) === today) midnight++;
    if (midnight === n) this._view = 'today';
    const view = this._view = this._view || 'today';
    this._range = { today: [0, midnight], tomorrow: [midnight, n], both: [0, n] }[view];
    const [from, to] = this._range, size = to - from, where = (i) => (i - from) / size * 100;
    this._$('.days').hidden = midnight === n;
    this._$('.days').innerHTML = ['today', 'tomorrow', 'both'].map((v) => `<button data-view="${v}" aria-pressed="${v === view}">${t[v]}</button>`).join('');

    const seen = f.buy.slice(from, to).filter((v) => v != null);
    const top = Math.max(...seen, 0.001), low = Math.min(0, ...seen), y = (v) => (top - v) / (top - low) * 100;
    const gap = size > 100 ? 0.12 : 0.08;
    const bar = (v, i) => (v == null || i < from || i >= to ? '' : `<rect class="${f.mode[i] || 'none'}" x="${i + gap / 2}" width="${1 - gap}" y="${Math.min(y(v), y(0)).toFixed(2)}" height="${Math.max(0.6, Math.abs(y(v) - y(0))).toFixed(2)}"/>`);
    const bars = f.buy.map(bar);
    this._$('.price').innerHTML = `<svg class="price" viewBox="${from} 0 ${size} 100" preserveAspectRatio="none" role="img" aria-label="${t.price}"><g class="past">${bars.slice(0, now).join('')}</g>${bars.slice(now).join('')}${low < 0 ? `<line class="zero" x1="${from}" x2="${to}" y1="${y(0)}" y2="${y(0)}"/>` : ''}</svg>`;
    const bands = f.mode.map((m, i) => (m ? `<rect class="band ${m}" x="${i}" width="1.02" y="0" height="100"/>` : '')).join('');
    // Solid until now, dashed for what is expected. Lift the pen where the level is not known.
    const line = (first, last) => {
      let pen = 'M', path = '';
      for (let i = first; i <= last && i < f.soc.length; i++) {
        if (f.soc[i] == null) { pen = 'M'; continue; }
        path += `${pen}${i} ${(100 - f.soc[i]).toFixed(1)}`;
        pen = 'L';
      }
      return path;
    };
    this._$('.soc').innerHTML = `<svg class="soc" viewBox="${from} 0 ${size} 100" preserveAspectRatio="none" role="img" aria-label="${t.level}">${bands}<path class="level" d="${line(0, now)}"/><path class="level expected" d="${line(now, f.soc.length - 1)}"/></svg>`;
    const mark = this._$('.nowline');
    mark.hidden = !(now > from && now < to);
    mark.style.left = `${where(now)}%`;
    mark.classList.toggle('end', where(now) > 85);
    mark.firstElementChild.textContent = t.nowl;
    this._$('.past-note').textContent = t.past;
    this._$('.past-note').hidden = mark.hidden;

    // Rows with an hour per cell: what the battery did and will do, and what was best.
    const hour = 60 / f.minutes;
    const row = (label, modes) => {
      let cells = '';
      for (let i = from; i < to; i += hour) {
        const part = modes.slice(i, i + hour);
        cells += `<span class="cell${part.every((m) => !m) ? ' empty' : ''}">${part.map((m) => `<i class="${m || ''}"></i>`).join('')}</span>`;
      }
      return `<div class="label">${label}</div><div class="cells" role="img" aria-label="${label}">${cells}</div>`;
    };
    this._$('.hours').hidden = view === 'both';
    this._$('.hours').innerHTML = view === 'both' ? '' : row(t.own, f.mode) + (view === 'today' && a.best ? row(t.best, a.best) : '');

    const every = size * f.minutes > 1800 ? 6 : 4, marks = [];
    for (let i = from; i < to; i++) {
      const [h, m] = at(i).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: this._zone }).split(':').map(Number);
      // Leave out labels that would be cut off at the edges.
      if (m === 0 && h % every === 0 && where(i) > 4 && where(i) < 96) marks.push(`<span style="left:${where(i)}%">${h === 0 ? at(i).toLocaleDateString(this._hass.language, { weekday: 'short', timeZone: this._zone }) : this._time(at(i))}</span>`);
    }
    this._$('.axis').innerHTML = marks.join('');
    this._$('.legend').innerHTML = ['charge', 'discharge', 'hold', 'self'].filter((m) => f.mode.slice(from, to).includes(m)).map((m) => `<span><svg viewBox="0 0 10 10"><rect class="${m}" width="10" height="10" rx="3"/></svg>${t[m]}</span>`).join('');
    const saving = Object.keys(this._hass.states).find((id) => this._hass.entities?.[id]?.translation_key === 'expected_saving' && this._hass.entities[id].device_id === this._hass.entities[this._id]?.device_id);
    const amount = parseFloat(this._hass.states[saving]?.state);
    this._$('.saving').textContent = Number.isFinite(amount) ? `${t.saves} ${new Intl.NumberFormat(this._hass.language, { style: 'currency', currency: this._hass.config.currency || 'EUR' }).format(amount)}.` : '';
    this._$('.changed').textContent = a.changes_cost >= 0.005 ? t.costs.replace('{m}', new Intl.NumberFormat(this._hass.language, { style: 'currency', currency: this._hass.config.currency || 'EUR' }).format(a.changes_cost)) : t.changed;
    this._$('.changed').hidden = this._$('.reset').hidden = !a.changed;
    this._$('.reset').textContent = t.reset;
    this._drawEdit();
    this._read();
  }

  // Changing the plan. Positions are counted in slots from the start of the plan.
  _drawEdit() {
    const f = this._f, t = this._t, on = !!this._editing;
    if (!f) return;
    const [from, to] = this._range, where = (i) => (Math.max(from, Math.min(to, i)) - from) / (to - from) * 100;
    this._$('.edit').textContent = on ? t.done : t.edit;
    this._$('.lane').hidden = this._$('.panel').hidden = !on;
    if (!on) return;
    this._blocks = this._known();
    // Show changes at once, before the new plan is there.
    for (const { old, b, reset } of this._jobs || []) {
      if (reset) continue;
      const covers = (x, y) => y && x.mode === y.mode && x.from < y.to && x.to > y.from;
      this._blocks = this._blocks.filter((x) => !covers(x, old) && !covers(x, b));
      if (b) this._blocks.push(b);
    }
    // Find the selected block again after a new plan.
    if (this._selected && !this._blocks.includes(this._selected)) this._selected = this._blocks.find((b) => b.mode === this._selected.mode && b.from < this._selected.to && b.to > this._selected.from) || null;
    this._$('.lane').setAttribute('aria-label', t.lane);
    this._$('.lane').innerHTML = this._blocks.map((b, i) => (b.to <= from || b.from >= to ? '' : `<button class="block ${b.mode}${b.mine ? ' mine' : ''}${b === this._selected ? ' on' : ''}" data-i="${i}" aria-label="${this._label(b)}" style="left:${where(b.from)}%;width:${where(b.to) - where(b.from)}%"></button>`)).join('');
    this._panel();
  }

  // The blocks in the plan that Home Assistant has now.
  _known() {
    const a = this._hass.states[this._id]?.attributes, slot = (iso) => Math.round((new Date(iso) - this._begin) / 60000 / this._f.minutes);
    const mine = (a?.changes || []).map((c) => ({ from: slot(c.start), to: slot(c.end), mode: c.mode }));
    return (a?.plan || []).map((b) => ({ from: slot(b.start), to: slot(b.end), mode: b.mode }))
      .map((b) => ({ ...b, mine: mine.some((c) => c.mode === b.mode && c.from < b.to && c.to > b.from) }))
      .filter((b) => b.mine || b.mode === 'charge' || b.mode === 'discharge');
  }

  _label(b) {
    const day = this._at(b.from).toLocaleDateString(this._hass.language, { weekday: 'short', timeZone: this._zone });
    return `${this._t[b.mode]} · ${day} ${this._time(this._at(b.from))}–${this._time(this._at(b.to))}`;
  }

  _panel() {
    const t = this._t, b = this._selected, n = this._f.buy.length, off = (x) => (x ? 'disabled' : '');
    const button = (action, text, disabled, extra = '') => `<button data-do="${action}" ${off(disabled)} ${extra}>${text}</button>`;
    const fresh = document.createElement('template'), panel = this._$('.panel');
    fresh.innerHTML = (this._error ? `<p role="alert">${t.failed}</p>` : '') + (b
      ? `<p class="what" aria-live="polite">${this._label(b)}</p><div class="row">${['charge', 'discharge', 'hold', 'self'].map((m) => button(m, t[m], false, `aria-pressed="${m === b.mode}"`)).join('')}</div>
        <div class="row">${button('earlier', t.earlier, b.from <= this._now)}${button('later', t.later, b.to >= n)}${button('shorter', t.shorter, b.to - b.from < 2)}${button('longer', t.longer, b.to >= n)}${button('remove', t.remove)}</div>`
      : `<p>${t.hint}</p><div class="row">${button('add_charge', t.addc)}${button('add_discharge', t.addd)}</div>`);
    // Keep the buttons that are there: a click on a button that is being replaced gets lost.
    const old = [...panel.querySelectorAll('*')], next = [...fresh.content.querySelectorAll('*')];
    if (old.length === next.length && old.every((el, i) => el.tagName === next[i].tagName && el.dataset.do === next[i].dataset.do)) {
      old.forEach((el, i) => {
        if (!el.children.length && el.textContent !== next[i].textContent) el.textContent = next[i].textContent;
        if (el.tagName === 'BUTTON') el.disabled = next[i].disabled;
        if (next[i].hasAttribute('aria-pressed')) el.setAttribute('aria-pressed', next[i].getAttribute('aria-pressed'));
      });
    } else panel.replaceChildren(fresh.content);
  }

  _select(b) { this._selected = b; this._error = false; this._drawEdit(); }

  // Changes wait in a row: { old, b } is a block before and after. No `old` adds it, no `b` removes it.
  _change(job, wait = 0) {
    const jobs = this._jobs = this._jobs || [], last = jobs[jobs.length - 1];
    this._error = false;
    if (job.b) job.b = { ...job.b, mine: true };
    const joins = last && !last.started && last.b && last.b === job.old && (!last.old || last.old.mode === last.b.mode);
    if (joins && last.old && (!job.b || job.b.mode === last.b.mode)) {
      last.b = job.b; // Several steps in a row are one change.
    } else if (joins && !last.old) {
      if (job.b) last.b = job.b; else jobs.pop(); // It was not added yet.
    } else {
      if (last) last.due = 0;
      jobs.push(job);
    }
    if (jobs.length) jobs[jobs.length - 1].due = Date.now() + wait;
    if (!job.reset) this._selected = job.b || null;
    if (job.b && (job.b.from >= this._range[1] || job.b.to <= this._range[0]) && this._view !== 'both') { this._view = 'both'; this._draw(this._drawn.state); } // Keep it in sight.
    else this._drawEdit();
    this._work();
  }

  async _work() {
    if (this._working) return;
    this._working = true;
    const card = this.shadowRoot.querySelector('ha-card');
    while (this._jobs.length) {
      const job = this._jobs[0], left = job.due - Date.now();
      if (left > 0) { await new Promise((done) => setTimeout(done, Math.min(left, 50))); continue; }
      job.started = true;
      card.classList.add('busy');
      const { old, b } = job, iso = (i) => this._at(i).toISOString(), before = this._hass.states[this._id];
      const same = old && b && old.mode === b.mode && old.from === b.from && old.to === b.to;
      try {
        if (job.reset) await this._send('reset_plan', {});
        else if (!b) await this._send('remove_block', { block: iso(old.from) });
        else if (!old || old.mode !== b.mode) await this._send('set_block', { start: iso(b.from), end: iso(b.to), mode: b.mode });
        else if (!same) await this._send('move_block', { block: iso(old.from), start: iso(b.from), end: iso(b.to) });
        // The answer can arrive before the new plan does.
        for (let i = 0; i < 40 && !same && this._hass.states[this._id] === before; i++) await new Promise((done) => setTimeout(done, 50));
      } catch { this._error = true; this._jobs = []; }
      if (this._jobs[0] === job) this._jobs.shift();
      // The block can have joined a neighbour. Continue with the block as it is now.
      const next = this._jobs[0];
      if (next && b && next.old === b) {
        const now = this._known().find((x) => x.mode === b.mode && x.from < b.to && x.to > b.from);
        if (!now) this._jobs.shift();
        else {
          if (next.b) { next.b.from += now.from - b.from; next.b.to += now.to - b.to; }
          next.old = now;
        }
      }
      this._drawEdit();
    }
    card.classList.remove('busy');
    this._working = false;
  }

  _send(service, data) { return this._hass.callService(DOMAIN, service, { entity_id: this._id, ...data }); }

  _place(old, from, to, wait) { this._change({ old, b: { ...old, from, to } }, wait); }

  _press(what) {
    const b = this._selected, n = this._f.buy.length, wait = 400;
    if (what.startsWith('add_')) {
      // Suggest the cheapest or dearest free hour.
      const mode = what.slice(4), size = Math.min(n, 60 / this._f.minutes), sign = mode === 'charge' ? 1 : -1, price = mode === 'charge' ? this._f.buy : this._f.sell;
      let best = this._now, lowest = Infinity;
      const look = (first, last) => {
        for (let i = first; i + size <= last; i++) {
          if (this._blocks.some((x) => x.from < i + size && x.to > i)) continue;
          if (this._f.mode.slice(i, i + size).some((m) => m === 'charge' || m === 'discharge')) continue;
          const sum = price.slice(i, i + size).reduce((x, y) => x + y, 0) * sign;
          if (sum < lowest) { lowest = sum; best = i; }
        }
      };
      look(Math.max(this._now, this._range[0]), this._range[1]);
      if (lowest === Infinity) { look(this._now, n); }
      this._change({ b: { from: best, to: best + size, mode } });
    } else if (!b) { return;
    } else if (what === 'earlier') this._place(b, b.from - 1, b.to - 1, wait);
    else if (what === 'later') this._place(b, b.from + 1, b.to + 1, wait);
    else if (what === 'shorter') this._place(b, b.from, b.to - 1, wait);
    else if (what === 'longer') this._place(b, b.from, b.to + 1, wait);
    else if (what === 'remove') this._change({ old: b });
    else if (what !== b.mode) this._change({ old: b, b: { ...b, mode: what } });
  }

  _grab(e) {
    const el = e.target.closest('.block');
    if (!el) { this._select(null); return; }
    e.preventDefault();
    this._select(this._blocks[el.dataset.i]);
    const box = this._$('.lane').getBoundingClientRect(), b = this._selected;
    const [from, to] = this._range, left = box.left + (b.from - from) / (to - from) * box.width, right = box.left + (b.to - from) / (to - from) * box.width;
    // Wide blocks can also be made longer or shorter at the edges.
    const edge = right - left > 48 ? (e.clientX - left < 12 ? 'from' : right - e.clientX < 12 ? 'to' : null) : null;
    this._hold = { x: e.clientX, width: box.width, b, edge, from: b.from, to: b.to };
    this._$('.lane').setPointerCapture(e.pointerId);
  }

  _drag(e) {
    const h = this._hold;
    if (!h) return;
    const [from, to] = this._range, length = h.b.to - h.b.from, by = Math.round((e.clientX - h.x) / h.width * (to - from));
    // Stay in sight and out of the past.
    const first = Math.min(h.b.from, Math.max(from, this._now)), last = Math.max(h.b.to, to);
    if (h.edge === 'from') h.from = Math.max(first, Math.min(h.b.to - 1, h.b.from + by));
    else if (h.edge === 'to') h.to = Math.min(last, Math.max(h.b.from + 1, h.b.to + by));
    else { h.from = Math.max(first, Math.min(last - length, h.b.from + by)); h.to = h.from + length; }
    const el = this._$('.block.on');
    el.style.left = `${(h.from - from) / (to - from) * 100}%`;
    el.style.width = `${(h.to - h.from) / (to - from) * 100}%`;
    this._$('.what').textContent = this._label({ ...h.b, from: h.from, to: h.to });
  }

  _drop(keep) {
    const h = this._hold;
    this._hold = null;
    if (!h) return;
    if (keep && (h.from !== h.b.from || h.to !== h.b.to)) this._place(h.b, h.from, h.to);
    else this._drawEdit();
    this.hass = this._hass; // Catch up with anything that changed while dragging.
  }

  _read() {
    const f = this._f, pick = this._$('.pick');
    if (!f) return;
    pick.hidden = this._pick == null;
    if (this._pick == null) { this._$('.read').textContent = this._t.tap; return; }
    const [from, to] = this._range, t = this._t;
    const i = Math.max(from, Math.min(to - 1, from + Math.floor(this._pick * (to - from))));
    pick.style.left = `${(i + 0.5 - from) / (to - from) * 100}%`;
    const day = this._at(i).toLocaleDateString(this._hass.language, { weekday: 'short', timeZone: this._zone });
    const parts = [
      f.mode[i] && lower(t[f.mode[i]]),
      f.buy[i] != null && `${t.buy} ${this._money(f.buy[i])}${f.sell[i] == null ? '' : `, ${t.sell} ${this._money(f.sell[i])}`}`,
      f.soc[i] != null && `${Math.round(f.soc[i])}% ${t.full}`,
    ];
    this._$('.read').textContent = `${day} ${this._time(this._at(i))}–${this._time(this._at(i + 1))}: ${parts.filter(Boolean).join(' · ')}`;
  }
}

if (!customElements.get(TAG)) {
  customElements.define(TAG, PlanCard);
  window.customCards = window.customCards || [];
  const t = words({ language: document.documentElement.lang });
  window.customCards.push({ type: TAG, name: t.title, description: t.about, preview: true });
}
