/* Western Australia Bushfire Cards 0.5.1 — MIT. No network requests or dependencies. */
(() => {
  const definitions = {
    'fire-danger': ['Fire danger', 'fire', 'sensor', 'District and day'],
    'fire-ban': ['Total Fire Ban', 'fire-off', 'binary_sensor', 'Council'],
    'bushfire-warning': ['Bushfire warning', 'alert-outline', 'sensor', 'Location'],
    'nearby-incidents': ['Incidents', 'map-marker-radius', 'sensor', 'Radius'],
    'nearest-incident': ['Nearest incident', 'map-marker-distance', 'sensor', 'Location'],
    'feed-health': ['Monitoring', 'database-clock', 'sensor', 'Feed'],
  };
  const result = (label, tone, detail='') => ({label, tone, detail});
  function fbiNumber(value) {
    if (value===null || value===undefined || value==='') return null;
    const number=Number(value);
    return Number.isFinite(number) && number>=0 ? number : null;
  }
  function fireLabel(display,fbi,mode='category') {
    if (display.tone==='unknown' || display.label==='Not issued') return display;
    const number=fbiNumber(fbi),fbiLabel=number===null?'FBI unavailable':`FBI ${number.toLocaleString(undefined,{maximumFractionDigits:1})}`;
    if (mode==='fbi') return result(fbiLabel,display.tone);
    if (mode==='both' && number!==null) return result(`${display.label} · ${fbiLabel}`,display.tone);
    return display;
  }
  function describe(kind, entity) {
    if (!entity) return result('Unavailable', 'unknown');
    const value=String(entity.state ?? '').trim();
    if (['unknown','unavailable','none',''].includes(value.toLowerCase())) return result('Unavailable','unknown');
    if (kind==='fire-danger') {
      const tones={'No Rating':'neutral',Moderate:'moderate',High:'high',Extreme:'extreme',Catastrophic:'catastrophic'};
      return Object.hasOwn(tones,value) ? result(value,tones[value]) : result('Unavailable','unknown');
    }
    if (kind==='fire-ban') return value==='on' ? result('Declared','extreme') : result('Not confirmed','unknown');
    if (kind==='bushfire-warning') {
      const tones={Advice:'neutral','Watch and Act':'high','Emergency Warning':'extreme','No listed warning':'neutral'};
      return Object.hasOwn(tones,value) ? result(value==='No listed warning'?'None listed':value,tones[value]) : result('Unavailable','unknown');
    }
    if (kind==='nearby-incidents' || kind==='nearest-incident') {
      const n=Number(value), unit=entity.attributes?.unit_of_measurement;
      if (!Number.isFinite(n) || n<0 || (kind==='nearby-incidents' && !Number.isInteger(n)) ||
          (kind==='nearest-incident' && unit!=='km')) return result('Unavailable','unknown');
      return kind==='nearby-incidents' ? result(`${n}`,n?'high':'neutral')
        : result(`${n.toLocaleString(undefined,{maximumFractionDigits:1})} km`,'neutral');
    }
    const labels={ok:'Up to date',degraded:'Needs attention',stale:'Stale',failed:'Failed',missing:'No data',
      empty_feed:'No data',district_unmatched:'District not found',forecast_incomplete:'Forecast missing',
      clock_error:'Check clock',missing_timestamp:'Missing date'};
    return result(labels[value] || 'Needs attention',value==='ok'?'healthy':'unknown');
  }
  function forecastContext(entity,id) {
    const a=entity?.attributes || {}, meta=a.bushfire_card;
    if (meta?.kind==='fire-danger') return {district:meta.label,period:meta.period || ''};
    const name=a.friendly_name || id || '';
    return {
      district:a.matched_district_name || a.requested_district || name.replace(/^Western Australia Bushfire Monitor\s*/i,'').replace(/\s*fire danger (today|tomorrow).*$/i,'').trim(),
      period:/tomorrow/i.test(name+' '+id)?'Tomorrow':/today/i.test(name+' '+id)?'Today':a.forecast_target_date || '',
    };
  }
  function candidates(hass,kind) {
    const found=Object.entries(hass?.states || {}).flatMap(([id,state])=>{
      if (!id.startsWith(definitions[kind][2]+'.')) return [];
      const a=state.attributes || {}, meta=a.bushfire_card;
      if (meta?.kind===kind && typeof meta.label==='string') return [{value:id,label:meta.label,period:meta.period || '',
        instance:meta.instance || '',location:meta.location || '',legacy:meta.legacy==='yes',preferred:meta.preferred==='yes'}];
      // Compatibility with 0.4.1 rating attributes; never choose by a matching state value.
      if (!meta && kind==='fire-danger' && a.forecast_target_date && a.rating_extraction_status && (a.requested_district || a.matched_district_name)) {
        const context=forecastContext(state,id);
        return [{value:id,label:context.district,period:context.period,instance:'',location:'',legacy:/single[ _]district/i.test((a.friendly_name || '')+' '+id)}];
      }
      return [];
    });
    const choices=found.filter(x=>!x.legacy || !found.some(y=>!y.legacy && y.instance===x.instance &&
      (kind==='fire-ban' || y.label===x.label && y.period===x.period)));
    const display=x=>`${x.label}${x.period?' · '+x.period:''}`;
    return choices.map(x=>{
      const duplicates=choices.filter(y=>display(x)===display(y));
      const distinguish=duplicates.length>1 ? (x.location && duplicates.filter(y=>y.location===x.location).length===1 ? x.location : x.instance || x.value) : '';
      return {...x,label:display(x)+(distinguish?' — '+distinguish:'')};
    }).sort((a,b)=>a.label.localeCompare(b.label));
  }
  function automaticEntity(hass,kind) {
    let choices=candidates(hass,kind);
    if (kind==='fire-danger') choices=choices.filter(x=>x.period==='Today');
    if (kind==='feed-health' && choices.some(x=>x.preferred)) choices=choices.filter(x=>x.preferred);
    return choices.length===1 ? choices[0].value : undefined;
  }
  function dashboardSources(hass,config={}) {
    const all=Object.entries(hass?.states || {}).flatMap(([id,state])=>{
      const meta=state.attributes?.bushfire_card;
      return meta?.kind ? [{id,state,meta}] : [];
    });
    const instances=[...new Map(all.map(x=>[x.meta.instance || 'default',{value:x.meta.instance || 'default',label:x.meta.location || x.meta.instance || 'Bushfire monitor'}])).values()];
    const instance=config.instance || (instances.length===1?instances[0].value:'');
    const selected=all.filter(x=>(x.meta.instance || 'default')===instance);
    const districts=[...new Set(selected.filter(x=>x.meta.kind==='fire-danger' && x.meta.period==='Today' && !x.meta.legacy).map(x=>x.meta.label))].sort();
    const district=config.district || (districts.length===1?districts[0]:'');
    const find=(kind,predicate=()=>true)=>selected.find(x=>x.meta.kind===kind && predicate(x));
    const danger=find('fire-danger',x=>x.meta.period==='Today' && !x.meta.legacy && (!district || x.meta.label===district)) ||
      find('fire-danger',x=>x.meta.period==='Today' && (!district || x.meta.label===district));
    const incidents=selected.filter(x=>x.meta.kind==='nearby-incidents').sort((a,b)=>{
      const radius=x=>Number(x.meta.label.match(/[\d.]+/)?.[0] || 0);return radius(a)-radius(b);
    });
    return {instances,instance,districts,district,danger,warning:find('bushfire-warning'),
      ban:find('fire-ban',x=>x.meta.legacy) || find('fire-ban'),incidents,nearest:find('nearest-incident'),
      health:find('feed-health',x=>x.meta.preferred==='yes') || find('feed-health')};
  }
  function historySeries(rows,entityId) {
    const list=Array.isArray(rows?.[0])?rows.find(group=>group?.[0]?.entity_id===entityId) || []:[];
    return list.flatMap(row=>{
      const value=Number(row.state),time=Date.parse(row.last_changed || row.last_updated || '');
      return Number.isFinite(value) && Number.isFinite(time) && value>=0 ? [{value,time}] : [];
    }).sort((a,b)=>a.time-b.time);
  }
  function sparklinePoints(series,width=300,height=54) {
    if (!series.length) return '';
    const minTime=series[0].time,maxTime=series.at(-1).time,min=Math.min(...series.map(x=>x.value)),max=Math.max(...series.map(x=>x.value));
    return series.map((point,index)=>{
      const x=maxTime===minTime?width/2:(point.time-minTime)/(maxTime-minTime)*width;
      const y=max===min?height/2:height-(point.value-min)/(max-min)*height;
      return `${index?'L':'M'}${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(' ');
  }
  function contextLabel(kind,entity,id) {
    const a=entity?.attributes || {};
    if (kind==='fire-danger') return forecastContext(entity,id).district;
    if (kind==='feed-health' && a.bushfire_card?.preferred==='yes' && entity?.state!=='ok') {
      if (a.diagnostics?.location_missing) return 'Location not set';
      const bad=Object.entries(a.sources || {}).find(([,source])=>source.health && source.health!=='ok');
      const names={warnings:'Warnings',incidents:'Incidents',fire_danger_ratings:'Fire danger',total_fire_bans:'Fire bans',capau:'CAP warnings'};
      if (bad) return `${names[bad[0]] || 'Feed'}: ${bad[1].health.replaceAll('_',' ')}`;
      if (a.diagnostics?.missing_fire_danger_ratings) return 'Forecast missing';
      if (a.diagnostics?.incidents_without_location) return 'Incident locations incomplete';
      if (a.diagnostics?.unrecognised_incident_types) return 'New incident type';
    }
    if (a.bushfire_card?.label) return a.bushfire_card.label;
    const name=(a.friendly_name || '').replace(/^Western Australia Bushfire Monitor\s*/i,'');
    if (kind==='nearby-incidents') return name.match(/within\s+[\d.]+\s*km/i)?.[0].replace(/^w/,'W') || 'Selected radius';
    if (kind==='fire-ban') return name.replace(/\s*total fire ban.*$/i,'') || 'Selected councils';
    if (kind==='nearest-incident') return 'Reported incident';
    if (kind==='bushfire-warning') return 'At your location';
    return name.replace(/ feed health$/i,'').replace(/^Collector health$/i,'All feeds') || 'Selected feed';
  }
  function forecastRows(entity,days,today,valueDisplay='category') {
    if (!today) {
      const parts=new Intl.DateTimeFormat('en-AU',{timeZone:'Australia/Perth',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());
      const date=Object.fromEntries(parts.map(p=>[p.type,p.value]));today=`${date.year}-${date.month}-${date.day}`;
    }
    const available=describe('fire-danger',entity).tone!=='unknown';
    const series=Array.isArray(entity?.attributes?.upcoming_forecasts)?entity.attributes.upcoming_forecasts:[];
    return Array.from({length:days},(_,i)=>{
      const date=new Date(today+'T12:00:00Z');date.setUTCDate(date.getUTCDate()+i);
      const key=date.toISOString().slice(0,10),match=series.find(row=>row.date===key);
      const caption=i===0?'Today':i===1?'Tomorrow':new Intl.DateTimeFormat('en-AU',{weekday:'short',day:'numeric',month:'short',timeZone:'UTC'}).format(date);
      let display=result('Unavailable','unknown');
      if (available && match?.status==='ok') display=fireLabel(describe('fire-danger',{state:match.rating}),match.fbi,valueDisplay);
      else if (available && match?.status==='not_issued') display=result('Not issued','unknown');
      else if (available && !series.length && entity.attributes?.forecast_target_date===key) display=fireLabel(describe('fire-danger',entity),entity.attributes?.fire_behaviour_index ?? entity.attributes?.fbi,valueDisplay);
      return {date:key,caption,...display};
    });
  }
  const style=`
    :host{display:block;height:100%;--accent:var(--primary-color,#1685a5)}
    ha-card{container-type:inline-size;display:block;height:100%;overflow:hidden;box-sizing:border-box;border-radius:var(--ha-card-border-radius,16px)}
    .body{position:relative;min-height:128px;height:100%;box-sizing:border-box;border-left:4px solid var(--accent)}
    .reading{display:flex;flex-direction:column;align-items:stretch;justify-content:flex-start;width:100%;height:100%;min-height:128px;padding:14px 14px 16px;border:0;background:none;color:var(--primary-text-color,#212121);text-align:left;font:inherit;cursor:pointer;box-sizing:border-box}
    .reading:disabled{cursor:default}.reading:focus-visible{outline:2px solid var(--primary-color);outline-offset:-4px;border-radius:12px}
    .heading{display:flex;align-items:center;gap:7px;font-size:12px;line-height:1.3;color:var(--secondary-text-color,#666);padding-right:20px}
    .heading ha-icon{--mdc-icon-size:18px;color:var(--accent);flex:none}.title{font-weight:600}
    .source{display:block;font-size:13px;line-height:1.35;margin-top:9px;overflow-wrap:anywhere}
    .period{display:inline;font-size:12px;color:var(--secondary-text-color,#666)}
    .value{display:block;font-size:clamp(22px,16cqw,28px);font-weight:700;line-height:1.15;letter-spacing:-.025em;margin-top:5px;overflow-wrap:normal}
    .long .value{font-size:clamp(17px,12cqw,22px)}.official{position:absolute;right:0;top:0;display:flex;align-items:center;justify-content:center;width:44px;height:44px;color:var(--secondary-text-color,#666);border-radius:50%}
    .official ha-icon{--mdc-icon-size:16px}.official:focus-visible{outline:2px solid var(--primary-color);outline-offset:-5px}
    .unknown{--accent:var(--disabled-text-color,#888)}.neutral{--accent:var(--primary-color,#1685a5)}
    .moderate{--accent:#59a14f}.high{--accent:#d9a200}.extreme{--accent:#e46d28}.catastrophic{--accent:#cf3038}.healthy{--accent:#59a14f}
    .forecast{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin-top:12px;width:100%}
    .forecast.five{grid-template-columns:repeat(auto-fit,minmax(105px,1fr))}
    .day{container-type:inline-size;box-sizing:border-box;border-top:3px solid var(--accent);border-radius:5px;background:var(--secondary-background-color,rgba(127,127,127,.06));padding:9px 10px 11px;min-width:0}
    .day-caption{display:block;font-size:12px;color:var(--secondary-text-color,#666);margin-bottom:5px}
    .day-value{display:block;font-weight:700;font-size:clamp(14px,16cqw,22px);line-height:1.2;overflow-wrap:normal}
    .wide .source{margin-top:6px}.wide .reading{min-height:0}
    [hidden]{display:none!important}
  `;
  class BushfireCard extends HTMLElement {
    constructor() {
      super();this.attachShadow({mode:'open'});
      this.shadowRoot.innerHTML=`<style>${style}</style><ha-card><div class="body"><button class="reading" type="button"><span class="heading"><ha-icon></ha-icon><span class="title"></span></span><span class="source"></span><span class="period" hidden></span><span class="value" role="status" aria-live="polite"></span><span class="forecast" hidden></span></button><a class="official" href="https://www.emergency.wa.gov.au/" target="_blank" rel="noopener noreferrer" aria-label="Open Emergency WA" title="Emergency WA"><ha-icon icon="mdi:open-in-new"></ha-icon></a></div></ha-card>`;
      this.shadowRoot.querySelector('button').addEventListener('click',()=>{
        if (this._entityId) this.dispatchEvent(new CustomEvent('hass-more-info',{detail:{entityId:this._entityId},bubbles:true,composed:true}));
      });
    }
    setConfig(config) {
      if (config.entity && (typeof config.entity!=='string' || !config.entity.startsWith(definitions[this.constructor.kind][2]+'.'))) throw new Error('Choose the correct sensor type for this card.');
      if (config.name!=null && typeof config.name!=='string') throw new Error('Card title must be text.');
      if (config.view!=null && !['compact','forecast'].includes(config.view)) throw new Error('Choose compact or forecast view.');
      if (config.forecast_days!=null && ![2,5].includes(Number(config.forecast_days))) throw new Error('Choose 2 or 5 forecast days.');
      if (config.value_display!=null && !['category','fbi','both'].includes(config.value_display)) throw new Error('Choose category, FBI or both.');
      this._config={...config};this._autoEntity=undefined;this.render();
    }
    set hass(hass) {this._hass=hass;this.render();}
    getCardSize() {return 3;}
    getGridOptions() {const wide=this.constructor.kind==='fire-danger' && this._config?.view==='forecast';return {columns:wide?12:6,min_columns:wide?12:6,rows:'auto'};}
    static getStubConfig(hass) {const entity=automaticEntity(hass,this.kind);return entity?{entity}:{};}
    static getConfigElement() {const editor=document.createElement('western-australia-bushfire-card-editor');editor.kind=this.kind;return editor;}
    render() {
      if (!this._config) return;
      const kind=this.constructor.kind,def=definitions[kind],root=this.shadowRoot;
      if (!this._config.entity && !this._autoEntity) this._autoEntity=automaticEntity(this._hass,kind);
      this._entityId=this._config.entity || this._autoEntity;
      const entity=this._hass?.states?.[this._entityId],display=describe(kind,entity);
      const title=this._config.name?.trim() || def[0];
      let label=display.label,context=contextLabel(kind,entity,this._entityId);
      if (kind==='fire-danger' && entity) {
        label=fireLabel(display,entity.attributes?.fire_behaviour_index ?? entity.attributes?.fbi,this._config.value_display).label;
      }
      if (!entity && !this._entityId) {
        const choices=candidates(this._hass,kind);
        label=choices.length?'Choose '+(kind==='fire-danger'?'a district':kind==='nearby-incidents'?'a radius':kind==='fire-ban'?'a council':'a source'):'No sensor found';
        context=choices.length?'Select in card settings':'Check the MQTT device';
      } else if (!entity) context='Selected sensor missing';
      root.querySelector('.body').className=`body ${display.tone}${label.length>9?' long':''}`;
      root.querySelector('ha-icon').setAttribute('icon',`mdi:${def[1]}`);
      root.querySelector('.title').textContent=title;
      root.querySelector('.source').textContent=context;
      root.querySelector('.value').textContent=label;
      const period=kind==='fire-danger' && entity ? forecastContext(entity,this._entityId).period : '';
      root.querySelector('.period').textContent=period;root.querySelector('.period').hidden=!period;
      root.querySelector('button').disabled=!entity;
      root.querySelector('button').setAttribute('aria-label',`${title}, ${context}${period?', '+period:''}: ${label}. Open details`);
      root.querySelector('a').hidden=!['fire-danger','fire-ban','bushfire-warning'].includes(kind);
      const wide=kind==='fire-danger' && this._config.view==='forecast';
      const forecast=root.querySelector('.forecast');forecast.hidden=!wide;
      root.querySelector('.value').hidden=wide;root.querySelector('.period').hidden=wide || !period;
      if (wide) {
        root.querySelector('.body').className='body neutral wide';
        const rows=forecastRows(entity,Number(this._config.forecast_days || 2),undefined,this._config.value_display || 'category');
        forecast.className='forecast'+(rows.length===5?' five':'');
        forecast.replaceChildren();
        for (const row of rows) {
          const cell=document.createElement('span');cell.className='day '+row.tone;
          const caption=document.createElement('span');caption.className='day-caption';caption.textContent=row.caption;
          const value=document.createElement('span');value.className='day-value';value.textContent=row.label;
          cell.append(caption);cell.append(value);forecast.append(cell);
        }
        root.querySelector('button').setAttribute('aria-label',`${title}, ${context}: ${rows.map(r=>r.caption+' '+r.label).join(', ')}. Open details`);
      }
    }
  }
  class BushfireEditor extends HTMLElement {
    constructor(){super();this.attachShadow({mode:'open'});}
    setConfig(config){this._config={...config};this.update();}
    set hass(hass){this._hass=hass;this.update();}
    update(){
      if (!this._config || !this._hass) return;
      const kind=this.kind || this._config.type?.replace('custom:western-australia-',''),def=definitions[kind];
      if (!def) return;
      let form=this.shadowRoot.querySelector('ha-form');
      if (!form){
        const help=document.createElement('p');this.shadowRoot.append(help);
        form=document.createElement('ha-form');
        form.addEventListener('value-changed',event=>{
          event.stopPropagation();
          const previousView=this._config.view || 'compact';
          this._config={...this._config,...event.detail.value};
          if (kind==='fire-danger' && this._config.view && this._config.view!==previousView) {
            this._config.grid_options={...this._config.grid_options,columns:this._config.view==='forecast'?12:6,rows:'auto'};
          }
          this.dispatchEvent(new CustomEvent('config-changed',{detail:{config:this._config},bubbles:true,composed:true}));
        });this.shadowRoot.append(form);
      }
      const options=candidates(this._hass,kind).map(({value,label})=>({value,label}));
      if (this._config.entity && !options.some(x=>x.value===this._config.entity)) options.push({value:this._config.entity,label:contextLabel(kind,this._hass.states?.[this._config.entity],this._config.entity) || 'Previously selected source'});
      form.schema=[{name:'entity',required:true,selector:{select:{options,mode:'dropdown'}}},{name:'name',selector:{text:{}}}];
      if (kind==='fire-danger') {
        form.schema.push({name:'view',selector:{select:{options:[{value:'compact',label:'Compact — one day'},{value:'forecast',label:'Wide forecast'}],mode:'dropdown'}}});
        form.schema.push({name:'value_display',selector:{select:{options:[{value:'category',label:'Category only'},{value:'fbi',label:'FBI number'},{value:'both',label:'Category and FBI'}],mode:'dropdown'}}});
        if (this._config.view==='forecast') form.schema.push({name:'forecast_days',selector:{select:{options:[{value:'2',label:'Today and tomorrow'},{value:'5',label:'Five days — when published'}],mode:'dropdown'}}});
      }
      form.computeLabel=s=>({entity:def[3],name:'Title (optional)',view:'Layout',value_display:'Show',forecast_days:'Forecast days'})[s.name];
      this.shadowRoot.querySelector('p').textContent=options.length?'':'No compatible sensor found. Check the add-on is running and its MQTT device entities are available, then reopen this editor.';
      this.shadowRoot.querySelector('p').hidden=options.length>0;
      form.hass=this._hass;form.data={...this._config,...(kind==='fire-danger'?{view:this._config.view || 'compact',value_display:this._config.value_display || 'category',forecast_days:String(this._config.forecast_days || 2)}:{})};
    }
  }
  const dashboardStyle=`
    button.panel,button.metric{font:inherit;color:inherit;text-align:left;cursor:pointer}
    button.panel{border-inline:0;border-bottom:0}
    button.metric{background:transparent}
    button.panel:disabled{cursor:default}
    button.panel:focus-visible,button.metric:focus-visible{outline:2px solid var(--primary-color,#1685a5);outline-offset:2px}
    :host{display:block}ha-card{overflow:hidden;border-radius:var(--ha-card-border-radius,16px)}
    .dashboard{padding:18px;color:var(--primary-text-color,#212121)}.dashboard-head{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:14px}
    .dashboard-title{font-size:20px;font-weight:700}.location{font-size:13px;color:var(--secondary-text-color,#666)}
    .status{display:grid;grid-template-columns:2fr repeat(3,minmax(0,1fr));gap:10px}.panel{min-width:0;padding:12px;border-radius:12px;background:var(--secondary-background-color,rgba(127,127,127,.08));border-top:3px solid var(--accent,var(--primary-color,#1685a5))}
    .panel-title{display:flex;align-items:center;gap:6px;font-size:12px;color:var(--secondary-text-color,#666)}.panel-title ha-icon{--mdc-icon-size:18px;color:var(--accent)}
    .panel-value{display:block;margin-top:6px;font-size:20px;font-weight:700;line-height:1.15}.panel-context{display:block;margin-top:4px;font-size:12px;color:var(--secondary-text-color,#666);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .moderate{--accent:#59a14f}.high{--accent:#d9a200}.extreme{--accent:#e46d28}.catastrophic{--accent:#cf3038}.healthy{--accent:#59a14f}.unknown{--accent:var(--disabled-text-color,#888)}
    .forecast-strip{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:6px;margin-top:10px}.forecast-day{padding:7px;border-radius:8px;background:var(--card-background-color,#fff);border-left:3px solid var(--accent)}
    .forecast-day small{display:block;color:var(--secondary-text-color,#666)}.forecast-day strong{font-size:13px;line-height:1.2}
    .section-title{font-size:13px;font-weight:700;margin:18px 0 9px}.incident-row{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:8px}.metric{display:flex;align-items:center;gap:9px;padding:10px 12px;border:1px solid var(--divider-color,rgba(127,127,127,.2));border-radius:10px}
    .metric ha-icon{color:var(--primary-color);--mdc-icon-size:20px}.metric strong{display:block;font-size:18px}.metric small{display:block;color:var(--secondary-text-color,#666)}
    .trends{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.trend{border:1px solid var(--divider-color,rgba(127,127,127,.2));border-radius:10px;padding:10px 12px;min-width:0}.trend-head{display:flex;justify-content:space-between;gap:8px;font-size:12px}.trend-head span:last-child{color:var(--secondary-text-color,#666)}
    svg{display:block;width:100%;height:58px;margin-top:7px;overflow:visible}.spark{fill:none;stroke:var(--primary-color,#1685a5);stroke-width:2;vector-effect:non-scaling-stroke}.empty{font-size:12px;color:var(--secondary-text-color,#666);padding:18px 0 8px}.monitor{display:flex;align-items:center;gap:7px;margin-top:14px;font-size:12px;color:var(--secondary-text-color,#666)}.monitor ha-icon{--mdc-icon-size:16px}
    @media(max-width:700px){.dashboard{padding:14px}.status{grid-template-columns:repeat(2,minmax(0,1fr))}.status .danger{grid-column:1/-1}.trends{grid-template-columns:1fr}.forecast-strip{grid-template-columns:repeat(2,minmax(0,1fr))}}
  `;
  class BushfireDashboard extends HTMLElement {
    constructor(){super();this.attachShadow({mode:'open'});this._history={};this._historyKey='';}
    setConfig(config){
      if(config.history_hours!=null && ![24,168,720].includes(Number(config.history_hours))) throw new Error('Choose 24 hours, 7 days or 30 days.');
      this._config={...config};this._history={};this._historyKey='';this.render();
    }
    set hass(hass){this._hass=hass;this.render();this.loadHistory();}
    getCardSize(){return 8;}getGridOptions(){return {columns:12,min_columns:6,rows:'auto'};}
    static getStubConfig(){return {history_hours:24};}
    static getConfigElement(){return document.createElement('western-australia-bushfire-dashboard-editor');}
    bindDetails(button, item) {
      button.disabled = !item;
      if (!item) return;
      button.title = 'Open entity details and history';
      button.addEventListener('click', () => {
        this.dispatchEvent(new CustomEvent('hass-more-info', {
          detail: {entityId: item.id}, bubbles: true, composed: true
        }));
      });
    }
    tile(kind,item,title,icon){
      const display=describe(kind,item?.state);
      return `<button type="button" class="panel ${kind==='fire-danger'?'danger ':''}${display.tone}"><span class="panel-title"><ha-icon icon="mdi:${icon}"></ha-icon>${title}</span><span class="panel-value"></span><span class="panel-context"></span>${kind==='fire-danger'?'<span class="forecast-strip"></span>':''}</button>`;
    }
    render(){
      if(!this._config || !this._hass)return;const sources=dashboardSources(this._hass,this._config),hours=Number(this._config.history_hours||24);
      const location=sources.instances.find(x=>x.value===sources.instance)?.label || 'Choose an installation';
      this.shadowRoot.innerHTML=`<style>${dashboardStyle}</style><ha-card><div class="dashboard"><div class="dashboard-head"><span><span class="dashboard-title"></span><span class="location"></span></span></div><div class="status">${this.tile('fire-danger',sources.danger,'Fire danger','fire')}${this.tile('bushfire-warning',sources.warning,'Warning','alert-outline')}${this.tile('fire-ban',sources.ban,'Fire ban','fire-off')}${this.tile('nearest-incident',sources.nearest,'Nearest incident','map-marker-distance')}</div><div class="section-title">Nearby incidents</div><div class="incident-row"></div><div class="section-title">History · ${hours===24?'24 hours':hours===168?'7 days':'30 days'}</div><div class="trends"></div><div class="monitor"><ha-icon icon="mdi:database-clock"></ha-icon><span></span></div></div></ha-card>`;
      this.shadowRoot.querySelector('.dashboard-title').textContent=this._config.name?.trim()||'Bushfire overview';
      this.shadowRoot.querySelector('.location').textContent=location;
      const panels=this.shadowRoot.querySelector('.status').children || [];
      [[sources.danger,'fire-danger'],[sources.warning,'bushfire-warning'],[sources.ban,'fire-ban'],[sources.nearest,'nearest-incident']].forEach(([item,kind],i)=>{
        const display=describe(kind,item?.state),panel=panels[i];if(!panel)return;
        this.bindDetails(panel, item);
        panel.querySelector('.panel-value').textContent=display.label;panel.querySelector('.panel-context').textContent=item?contextLabel(kind,item.state,item.id):'No sensor found';
        if(kind==='fire-danger'){const strip=panel.querySelector('.forecast-strip');for(const row of forecastRows(item?.state,5,undefined,this._config.value_display||'category')){const day=document.createElement('span');day.className='forecast-day '+row.tone;const small=document.createElement('small');small.textContent=row.caption;const strong=document.createElement('strong');strong.textContent=row.label;day.append(small);day.append(strong);strip.append(day);}}
      });
      const incidentRow=this.shadowRoot.querySelector('.incident-row');
      for(const item of sources.incidents){
        const display=describe('nearby-incidents',item.state),metric=document.createElement('button');
        metric.type='button';
        metric.className='metric';
        metric.innerHTML='<ha-icon icon="mdi:map-marker-radius"></ha-icon><span><strong></strong><small></small></span>';
        metric.querySelector('strong').textContent=display.label;
        metric.querySelector('small').textContent=item.meta.label;
        this.bindDetails(metric, item);
        incidentRow.append(metric);
      }
      if(!sources.incidents.length){const empty=document.createElement('span');empty.className='empty';empty.textContent='No incident-radius sensors found';incidentRow.append(empty);}
      this.renderTrends(sources);
      const health=describe('feed-health',sources.health?.state);this.shadowRoot.querySelector('.monitor span').textContent=`Monitoring: ${health.label}`;
    }
    renderTrends(sources){
      const trends=this.shadowRoot.querySelector('.trends');if(!trends)return;trends.replaceChildren();const items=[...sources.incidents.slice(-1),...(sources.nearest?[sources.nearest]:[])];
      for(const item of items){const series=this._history[item.id]||[],trend=document.createElement('div');trend.className='trend';trend.innerHTML='<div class="trend-head"><span></span><span></span></div><svg viewBox="0 0 300 58" preserveAspectRatio="none" role="img"><path class="spark"></path></svg><div class="empty" hidden></div>';trend.querySelector('.trend-head span').textContent=item.meta.kind==='nearby-incidents'?'Incident count':'Nearest incident';trend.querySelector('.trend-head span:last-child').textContent=item.meta.label;trend.querySelector('.spark').setAttribute('d',sparklinePoints(series,300,54));trend.querySelector('svg').hidden=series.length<2;trend.querySelector('.empty').hidden=series.length>=2;trend.querySelector('.empty').textContent=series.length?'More history needed':'No recorded history yet';trends.append(trend);}
      if(!items.length){const empty=document.createElement('div');empty.className='empty';empty.textContent='History appears when incident sensors are available.';trends.append(empty);}
    }
    async loadHistory(){
      if(!this._hass?.callApi || !this._config)return;const sources=dashboardSources(this._hass,this._config),ids=[...sources.incidents.slice(-1),...(sources.nearest?[sources.nearest]:[])].map(x=>x.id),hours=Number(this._config.history_hours||24),key=ids.join(',')+'|'+hours;if(!ids.length||key===this._historyKey)return;this._historyKey=key;
      const start=new Date(Date.now()-hours*3600000).toISOString();try{const rows=await this._hass.callApi('GET',`history/period/${start}?filter_entity_id=${encodeURIComponent(ids.join(','))}&minimal_response&no_attributes`);this._history=Object.fromEntries(ids.map(id=>[id,historySeries(rows,id)]));this.renderTrends(sources);}catch(_error){this._history={};this.renderTrends(sources);}
    }
  }
  class BushfireDashboardEditor extends HTMLElement {
    constructor(){super();this.attachShadow({mode:'open'});}
    setConfig(config){this._config={...config};this.update();}set hass(hass){this._hass=hass;this.update();}
    update(){if(!this._config||!this._hass)return;const sources=dashboardSources(this._hass,this._config);let form=this.shadowRoot.querySelector('ha-form');if(!form){form=document.createElement('ha-form');form.addEventListener('value-changed',event=>{event.stopPropagation();this._config={...this._config,...event.detail.value};this.dispatchEvent(new CustomEvent('config-changed',{detail:{config:this._config},bubbles:true,composed:true}));});this.shadowRoot.append(form);}form.schema=[{name:'instance',selector:{select:{options:sources.instances,mode:'dropdown'}}},{name:'district',selector:{select:{options:sources.districts.map(value=>({value,label:value})),mode:'dropdown'}}},{name:'history_hours',selector:{select:{options:[{value:'24',label:'24 hours'},{value:'168',label:'7 days'},{value:'720',label:'30 days'}],mode:'dropdown'}}},{name:'value_display',selector:{select:{options:[{value:'category',label:'Category only'},{value:'fbi',label:'FBI number'},{value:'both',label:'Category and FBI'}],mode:'dropdown'}}},{name:'name',selector:{text:{}}}];form.computeLabel=s=>({instance:'Installation',district:'Fire weather district',history_hours:'History range',value_display:'Fire danger display',name:'Title (optional)'})[s.name];form.hass=this._hass;form.data={...this._config,instance:sources.instance,district:sources.district,history_hours:String(this._config.history_hours||24),value_display:this._config.value_display||'category'};}
  }
  if (!customElements.get('western-australia-bushfire-card-editor')) customElements.define('western-australia-bushfire-card-editor',BushfireEditor);
  if (!customElements.get('western-australia-bushfire-dashboard-editor')) customElements.define('western-australia-bushfire-dashboard-editor',BushfireDashboardEditor);
  if (!customElements.get('western-australia-bushfire-dashboard')) customElements.define('western-australia-bushfire-dashboard',BushfireDashboard);
  window.customCards=window.customCards || [];
  for(const [kind,def] of Object.entries(definitions)){
    const tag=`western-australia-${kind}`;if(customElements.get(tag)) continue;
    class Card extends BushfireCard {static kind=kind;}
    customElements.define(tag,Card);
    window.customCards.push({type:tag,name:`Western Australia · ${def[0]}`,description:`${def[3]}. Tap for details.`,preview:true,documentationURL:'https://github.com/MarlooWookie/ha-western-australia-bushfire-monitor/blob/main/docs/CARDS.md'});
  }
  if(!window.customCards.some(x=>x.type==='western-australia-bushfire-dashboard')) window.customCards.unshift({type:'western-australia-bushfire-dashboard',name:'Western Australia · Bushfire dashboard',description:'Current conditions and useful incident history. No entity IDs required.',preview:true,documentationURL:'https://github.com/MarlooWookie/ha-western-australia-bushfire-monitor/blob/main/docs/CARDS.md'});
})();
