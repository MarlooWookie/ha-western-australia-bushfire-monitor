/* Western Australia Bushfire Cards 0.1.0 — MIT. No network requests or dependencies. */
(() => {
  const definitions = {
    'fire-danger': ['Fire danger', 'fire', 'sensor', 'Select the today or tomorrow rating for one district.'],
    'fire-ban': ['Total Fire Ban', 'fire-off', 'binary_sensor', 'Select a council ban sensor or the combined selected-councils indicator.'],
    'bushfire-warning': ['Bushfire warning', 'alert-outline', 'sensor', 'Select the listed bushfire warning level sensor.'],
    'nearby-incidents': ['Nearby incidents', 'map-marker-radius', 'sensor', 'Select the incident count for your chosen radius.'],
    'nearest-incident': ['Nearest incident', 'map-marker-distance', 'sensor', 'Select the nearest listed incident distance sensor.'],
    'feed-health': ['Monitoring health', 'database-clock', 'sensor', 'Select collector health or an individual feed-health sensor.'],
  };
  const result = (label, tone, detail) => ({label, tone, detail});
  function describe(kind, entity) {
    if (!entity) return result('Sensor not available', 'unknown', 'Choose a sensor in the card editor. If already selected, check the MQTT integration.');
    const value = String(entity.state ?? '');
    if (['unknown', 'unavailable', 'none', ''].includes(value.toLowerCase()))
      return result('Data unavailable', 'unknown', 'A current reading is not available. Check monitoring health and Emergency WA; missing data is not an all-clear.');
    if (kind === 'fire-danger') {
      const tones = {'No Rating':'neutral', Moderate:'moderate', High:'high', Extreme:'extreme', Catastrophic:'catastrophic'};
      if (!Object.hasOwn(tones, value)) return result('Rating not recognised', 'unknown', 'Check the selected sensor and the official district forecast.');
      return result(value, tones[value], value === 'No Rating' ? 'The provider published No Rating. This is not a safety assessment.' : 'District forecast, not the severity of a nearby incident. Check official guidance for this rating.');
    }
    if (kind === 'fire-ban') return value === 'on'
      ? result('Ban declared', 'extreme', 'A current declaration matches this council or at least one selected council. Read the official restrictions.')
      : result('Ban not confirmed', 'unknown', 'This monitor cannot confirm that no ban applies. Check Emergency WA before carrying out restricted activities.');
    if (kind === 'bushfire-warning') {
      const tones = {Advice:'neutral', 'Watch and Act':'high', 'Emergency Warning':'extreme', 'No listed warning':'neutral'};
      if (!Object.hasOwn(tones, value)) return result('Warning not recognised', 'unknown', 'Select the warning level sensor and check Emergency WA.');
      return result(value, tones[value], value === 'No listed warning' ? 'No published bushfire warning boundary covers the configured point. This is not an all-clear.' : 'A published bushfire warning covers the configured point. Read the official warning for instructions.');
    }
    if (kind === 'nearby-incidents' || kind === 'nearest-incident') {
      const n = value.trim() === '' ? NaN : Number(value);
      const unit = entity.attributes?.unit_of_measurement;
      if (!Number.isFinite(n) || n < 0 || (kind === 'nearby-incidents' && !Number.isInteger(n)))
        return result('Reading not valid', 'unknown', 'Check that this card uses the correct incident sensor.');
      if (kind === 'nearest-incident' && unit !== 'km') return result('Check distance sensor', 'unknown', 'Choose the monitor distance sensor measured in kilometres.');
      return kind === 'nearby-incidents'
        ? result(`${n} listed`, n ? 'high' : 'neutral', n ? 'Reported incident points within the radius named below. Includes your selected incident types.' : 'No matching incidents are listed within this radius in the current feed. This is not an all-clear.')
        : result(`${n.toLocaleString(undefined, {maximumFractionDigits:1})} km`, 'neutral', 'Distance to a reported incident point, not the fire edge or a safe separation distance.');
    }
    return value === 'ok' ? result('Checks passing', 'healthy', 'This describes data collection, not fire safety. Individual area readings may still be unavailable.')
      : result('Check monitoring', 'unknown', `Reported status: ${value}. Check the feed details and use Emergency WA directly.`);
  }
  const style = `
    :host{display:block;height:100%;--accent:var(--primary-color,#287a62)}
    ha-card{height:100%;box-sizing:border-box;overflow:hidden;border-radius:var(--ha-card-border-radius,16px)}
    .body{padding:20px;border-top:5px solid var(--accent)}
    .heading{display:flex;align-items:center;gap:10px;color:var(--secondary-text-color);font-size:14px;font-weight:600}
    ha-icon{color:var(--accent);flex:none}.value{font-size:clamp(24px,4vw,34px);font-weight:750;line-height:1.2;letter-spacing:-.02em;margin:18px 0 8px;overflow-wrap:anywhere}
    .source{color:var(--secondary-text-color);font-size:13px;overflow-wrap:anywhere;margin-bottom:14px}
    .detail{font-size:14px;line-height:1.5;margin:0 0 18px;color:var(--primary-text-color)}
    .actions{display:flex;gap:18px;align-items:center;flex-wrap:wrap}button,a{font:inherit;font-size:13px;color:var(--primary-color);font-weight:600}button{padding:7px 0;border:0;background:none;cursor:pointer}a{text-decoration:none;padding:7px 0}button:disabled{opacity:.5;cursor:default}button:focus-visible,a:focus-visible{outline:2px solid var(--primary-color);outline-offset:3px}
    .unknown{--accent:#b58018}.neutral{--accent:var(--primary-color,#287a62)}.moderate{--accent:#59a14f}.high{--accent:#d9a200}.extreme{--accent:#e46d28}.catastrophic{--accent:#cf3038}.healthy{--accent:#59a14f}
    [hidden]{display:none!important}
  `;
  class BushfireCard extends HTMLElement {
    constructor() {
      super(); this.attachShadow({mode:'open'});
      this.shadowRoot.innerHTML = `<style>${style}</style><ha-card><div class="body"><div class="heading"><ha-icon></ha-icon><span class="title"></span></div><div class="value" role="status" aria-live="polite"></div><div class="source"></div><p class="detail"></p><div class="actions"><button type="button">Sensor details</button><a href="https://www.emergency.wa.gov.au/" target="_blank" rel="noopener noreferrer">Emergency WA ↗</a></div></div></ha-card>`;
      this.shadowRoot.querySelector('button').addEventListener('click', () => {
        if (this._config?.entity) this.dispatchEvent(new CustomEvent('hass-more-info', {detail:{entityId:this._config.entity}, bubbles:true, composed:true}));
      });
    }
    setConfig(config) {
      if (config.entity && (typeof config.entity !== 'string' || !config.entity.startsWith(definitions[this.constructor.kind][2]+'.'))) throw new Error('Choose the correct sensor type for this card.');
      if (config.name != null && typeof config.name !== 'string') throw new Error('Card title must be text.');
      if (config.show_details != null && typeof config.show_details !== 'boolean') throw new Error('show_details must be true or false.');
      this._config = {...config}; this.render();
    }
    set hass(hass) { this._hass=hass; this.render(); }
    getCardSize() { return this._config?.show_details === false ? 3 : 4; }
    getGridOptions() { return {columns:6, min_columns:6, rows:'auto'}; }
    static getStubConfig() { return {show_details:true}; }
    static getConfigElement() { const editor=document.createElement('western-australia-bushfire-card-editor'); editor.kind=this.kind; return editor; }
    render() {
      if (!this._config) return;
      const kind=this.constructor.kind, def=definitions[kind];
      const entity=this._hass?.states?.[this._config.entity];
      const display=describe(kind,entity), root=this.shadowRoot;
      root.querySelector('.body').className=`body ${display.tone}`;
      root.querySelector('ha-icon').setAttribute('icon',`mdi:${def[1]}`);
      root.querySelector('.title').textContent=this._config.name?.trim() || def[0];
      root.querySelector('.value').textContent=display.label;
      root.querySelector('.source').textContent=entity?.attributes?.friendly_name || this._config.entity || def[3];
      root.querySelector('.detail').textContent=display.detail;
      root.querySelector('.detail').hidden=this._config.show_details === false;
      root.querySelector('button').disabled=!entity;
    }
  }
  class BushfireEditor extends HTMLElement {
    constructor() { super(); this.attachShadow({mode:'open'}); }
    setConfig(config) { this._config={...config}; this.update(); }
    set hass(hass) { this._hass=hass; this.update(); }
    update() {
      if (!this._config || !this._hass) return;
      const kind=this.kind || this._config.type?.replace('custom:western-australia-','');
      const def=definitions[kind]; if (!def) return;
      let form=this.shadowRoot.querySelector('ha-form');
      if (!form) {
        const help=document.createElement('p'); help.textContent=def[3]; this.shadowRoot.append(help);
        form=document.createElement('ha-form');
        form.schema=[{name:'entity',required:true,selector:{entity:{domain:def[2]}}},{name:'name',selector:{text:{}}},{name:'show_details',selector:{boolean:{}}}];
        form.computeLabel=s=>({entity:'Sensor',name:'Card title (optional)',show_details:'Show explanation'})[s.name];
        form.addEventListener('value-changed',event=>{
          event.stopPropagation();
          this._config={...this._config,...event.detail.value};
          this.dispatchEvent(new CustomEvent('config-changed',{detail:{config:this._config},bubbles:true,composed:true}));
        });
        this.shadowRoot.append(form);
      }
      form.hass=this._hass; form.data={show_details:true,...this._config};
    }
  }
  if (!customElements.get('western-australia-bushfire-card-editor')) customElements.define('western-australia-bushfire-card-editor',BushfireEditor);
  window.customCards=window.customCards || [];
  for (const [kind,def] of Object.entries(definitions)) {
    const tag=`western-australia-${kind}`;
    if (customElements.get(tag)) continue;
    class Card extends BushfireCard { static kind=kind; }
    customElements.define(tag,Card);
    window.customCards.push({type:tag,name:`Western Australia · ${def[0]}`,description:def[3],preview:true,documentationURL:'https://github.com/MarlooWookie/ha-western-australia-bushfire-monitor/blob/main/docs/CARDS.md'});
  }
})();
