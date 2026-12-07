import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import test from 'node:test';
const source=readFileSync(new URL('../frontend/western-australia-bushfire-cards.js',import.meta.url),'utf8');
class Element {
 constructor(tag=''){this.tag=tag;this.children=[];this.nodes=new Map();this.handlers={};}
 attachShadow(){this.shadowRoot=new Element();return this.shadowRoot;}
 set innerHTML(value){this.html=value;}
 querySelector(selector){return this.children.find(x=>x.tag===selector)||this.nodes.get(selector)||null;}
 append(el){this.children.push(el);}
 replaceChildren(){this.children=[];}
 addEventListener(event,fn){this.handlers[event]=fn;}
 dispatchEvent(event){this.lastEvent=event;}
 setAttribute(k,v){this[k]=v;}
}
class Shadow extends Element {
 querySelector(selector){let el=super.querySelector(selector);if(!el){el=new Element();this.nodes.set(selector,el);}return el;}
}
class Host extends Element {attachShadow(){this.shadowRoot=new Shadow();return this.shadowRoot;}}
const registry=new Map();
const context=vm.createContext({HTMLElement:Host,customElements:{get:k=>registry.get(k),define:(k,v)=>registry.set(k,v)},window:{},document:{createElement:tag=>registry.has(tag)?new (registry.get(tag))():new Element(tag)},CustomEvent:class{constructor(type,options){this.type=type;Object.assign(this,options);}}});
vm.runInContext(source.replace('  class BushfireCard extends HTMLElement {','  globalThis.describeForTest=describe;globalThis.forecastRowsForTest=forecastRows;\n  class BushfireCard extends HTMLElement {'),context);
const describe=context.describeForTest;
const state=(value,unit)=>({state:value,attributes:{unit_of_measurement:unit}});
test('six independent picker cards register once and accept empty previews',()=>{
 assert.equal(context.window.customCards.length,6);
 for(const entry of context.window.customCards){const C=registry.get(entry.type);const card=new C();card.setConfig(C.getStubConfig());card.hass={states:{}};assert.equal(card.shadowRoot.querySelector('.value').textContent,'No data yet');}
 vm.runInContext(source,context);assert.equal(context.window.customCards.length,6);
});
test('missing readings never become zero, off or a rating',()=>{
 for(const kind of ['fire-danger','fire-ban','bushfire-warning','nearby-incidents','nearest-incident','feed-health'])
  for(const s of ['unknown','unavailable','',null])assert.equal(describe(kind,state(s)).tone,'unknown');
});
test('rating categories have labelled severity and unexpected values are not trusted',()=>{
 for(const [s,tone] of Object.entries({'No Rating':'neutral',Moderate:'moderate',High:'high',Extreme:'extreme',Catastrophic:'catastrophic'}))assert.equal(describe('fire-danger',state(s)).tone,tone);
 assert.equal(describe('fire-danger',state('0')).tone,'unknown');
});
test('ban off never claims no ban; warnings distinguish no listed warning',()=>{
 assert.equal(describe('fire-ban',state('on')).label,'Declared');
 assert.equal(describe('fire-ban',state('off')).label,'Not confirmed');
 assert.equal(describe('bushfire-warning',state('No listed warning')).label,'None listed');
 assert.equal(describe('bushfire-warning',state('Emergency Warning')).tone,'extreme');
});
test('counts preserve zero and reject malformed numbers; distances require km',()=>{
 assert.equal(describe('nearby-incidents',state('0')).label,'0');
 for(const s of ['-1','NaN','Infinity','1.5','  '])assert.equal(describe('nearby-incidents',state(s)).tone,'unknown');
 assert.equal(describe('nearest-incident',state('2.14','km')).label,'2.1 km');
 assert.equal(describe('nearest-incident',state('5','mi')).tone,'unknown');
});
test('card follows entity state changes and passes text as text, with accessible details action',()=>{
 const C=registry.get('western-australia-fire-danger');const card=new C();
 card.setConfig({entity:'sensor.district',name:'<img src=x>',show_details:true});
 card.hass={states:{'sensor.district':state('High')}};
 assert.equal(card.shadowRoot.querySelector('.value').textContent,'High');
 assert.equal(card.shadowRoot.querySelector('.title').textContent,'<img src=x>');
 card.hass={states:{'sensor.district':state('unavailable')}};
 assert.equal(card.shadowRoot.querySelector('.value').textContent,'Unavailable');
 card.shadowRoot.querySelector('button').handlers.click();
 assert.equal(card.lastEvent.type,'hass-more-info');assert.equal(card.lastEvent.detail.entityId,'sensor.district');
 assert.throws(()=>card.setConfig({entity:'light.test'}));
});
test('visual editor exposes sensor selection and preserves card type when edited',()=>{
 const C=registry.get('western-australia-fire-danger');const editor=C.getConfigElement();editor.shadowRoot=new Element();
 editor.setConfig({type:'custom:western-australia-fire-danger',show_details:true});editor.hass={states:{}};
 const form=editor.shadowRoot.querySelector('ha-form');
 assert.equal(form.schema[0].selector.select.mode,'dropdown');
 form.handlers['value-changed']({stopPropagation(){},detail:{value:{entity:'sensor.real_district',name:'Today'}}});
 assert.equal(editor.lastEvent.type,'config-changed');
 assert.equal(editor.lastEvent.detail.config.type,'custom:western-australia-fire-danger');
 assert.equal(editor.lastEvent.detail.config.entity,'sensor.real_district');
 editor.hass={states:{}};assert.equal(editor.shadowRoot.children.length,2);
});

const forecast=(district,period,value='High')=>({state:value,attributes:{friendly_name:`Western Australia Bushfire Monitor ${district} fire danger ${period}`,requested_district:district,matched_district_name:district,forecast_target_date:'2026-12-07',rating_extraction_status:'ok'}});
test('single district defaults to today, excludes legacy duplicate and unrelated high readings',()=>{
 const C=registry.get('western-australia-fire-danger');
 const hass={states:{'sensor.one_today':forecast('Swan Inland North','today'),'sensor.one_tomorrow':forecast('Swan Inland North','tomorrow'),'sensor.legacy_today_single_district':{...forecast('Swan Inland North','today'),attributes:{...forecast('Swan Inland North','today').attributes,friendly_name:'Fire danger today (single district)'}},'sensor.other':state('High')}};
 assert.equal(C.getStubConfig(hass).entity,'sensor.one_today');
 const card=new C();card.setConfig(C.getStubConfig(hass));card.hass=hass;
 assert.equal(card.shadowRoot.querySelector('.source').textContent,'Swan Inland North');
 assert.equal(card.shadowRoot.querySelector('.period').textContent,'Today');
 assert.ok(!card.shadowRoot.html.includes('class="detail"'));
 const editor=C.getConfigElement();editor.shadowRoot=new Element();editor.setConfig(C.getStubConfig(hass));editor.hass=hass;
 const options=editor.shadowRoot.querySelector('ha-form').schema[0].selector.select.options;
 assert.equal(options.length,2);assert.equal(options[0].label,'Swan Inland North · Today');
});
test('multiple districts require a choice; saved entities never switch automatically',()=>{
 const C=registry.get('western-australia-fire-danger');
 const hass={states:{'sensor.north_today':forecast('Swan Inland North','today'),'sensor.south_today':forecast('Swan Inland South','today')}};
 assert.equal(C.getStubConfig(hass).entity,undefined);
 const card=new C();card.setConfig({entity:'sensor.north_today'});card.hass=hass;
 card.hass={states:{'sensor.south_today':hass.states['sensor.south_today']}};
 assert.equal(card.shadowRoot.querySelector('.value').textContent,'Unavailable');
 assert.equal(card._entityId,'sensor.north_today');
});
test('automatic fallback stays pinned, and explicit tomorrow survives compact redesign',()=>{
 const C=registry.get('western-australia-fire-danger');const card=new C();
 card.setConfig({});card.hass={states:{'sensor.north_today':forecast('Swan Inland North','today')}};
 assert.equal(card._entityId,'sensor.north_today');
 card.hass={states:{'sensor.south_today':forecast('Swan Inland South','today')}};
 assert.equal(card._entityId,'sensor.north_today');assert.equal(card.shadowRoot.querySelector('.value').textContent,'Unavailable');
 card.setConfig({entity:'sensor.north_tomorrow',show_details:true});card.hass={states:{'sensor.north_tomorrow':forecast('Swan Inland North','tomorrow','No Rating')}};
 assert.equal(card.shadowRoot.querySelector('.value').textContent,'No Rating');
 assert.equal(card.shadowRoot.querySelector('.period').textContent,'Tomorrow');assert.ok(!card.shadowRoot.html.includes('class="detail"'));
});
test('duplicate district labels across installations remain separate choices',()=>{
 const C=registry.get('western-australia-fire-danger');const hass={states:{'sensor.a_today':forecast('North','today'),'sensor.b_today':forecast('North','today')}};
 assert.equal(C.getStubConfig(hass).entity,undefined);
 const editor=C.getConfigElement();editor.shadowRoot=new Element();editor.setConfig({});editor.hass=hass;
 const options=editor.shadowRoot.querySelector('ha-form').schema[0].selector.select.options;
 assert.equal(options.length,2);assert.notEqual(options[0].label,options[1].label);
});
test('all card types offer readable choices and select a single suitable source',()=>{
 for(const kind of ['fire-danger','fire-ban','bushfire-warning','nearby-incidents','nearest-incident','feed-health']){
  const C=registry.get('western-australia-'+kind), id=(kind==='fire-ban'?'binary_sensor.':'sensor.')+'renamed';
  const meta={kind,label:kind==='fire-danger'?'Swan Inland North':'Readable choice',period:kind==='fire-danger'?'Today':'',instance:'a',location:'Theatre'};
  const hass={states:{[id]:{state:'unavailable',attributes:{bushfire_card:meta}}}};
  assert.equal(C.getStubConfig(hass).entity,id);
  const editor=C.getConfigElement();editor.shadowRoot=new Element();editor.setConfig(C.getStubConfig(hass));editor.hass=hass;
  const form=editor.shadowRoot.querySelector('ha-form');assert.equal(form.schema.length,kind==='fire-danger'?3:2);
  assert.equal(form.schema[0].selector.select.options[0].label,meta.label+(meta.period?' · Today':''));
 }
});
test('health defaults to overall source and council choices omit combined duplicate',()=>{
 const health=registry.get('western-australia-feed-health'), ban=registry.get('western-australia-fire-ban');
 const entity=(kind,label,extra={})=>({state:'unavailable',attributes:{bushfire_card:{kind,label,instance:'a',...extra}}});
 const hass={states:{'sensor.all':entity('feed-health','All feeds',{preferred:'yes'}),'sensor.incidents':entity('feed-health','Incidents'),'binary_sensor.combined':entity('fire-ban','Selected councils',{legacy:'yes'}),'binary_sensor.council':entity('fire-ban','Shire of Mundaring')}};
 assert.equal(health.getStubConfig(hass).entity,'sensor.all');assert.equal(ban.getStubConfig(hass).entity,'binary_sensor.council');
});
test('all cards are compact and expose keyboard details without explanation paragraphs',()=>{
 for(const entry of context.window.customCards){const C=registry.get(entry.type);const card=new C();card.setConfig({show_details:true});card.hass={states:{}};
  assert.equal(card.getCardSize(),3);assert.ok(!card.shadowRoot.html.includes('<p'));
  assert.ok(card.shadowRoot.html.includes('class="reading" type="button"'));
  assert.ok(card.shadowRoot.html.includes('aria-label="Open Emergency WA"'));
 }
});

test('wide forecast preserves not-issued versus unavailable and never replays stale attributes',()=>{
 const rows=context.forecastRowsForTest;
 const entity={state:'High',attributes:{upcoming_forecasts:[{date:'2026-12-07',rating:'High',status:'ok'},{date:'2026-12-08',rating:'No Rating',status:'ok'},...['09','10','11'].map(day=>({date:'2026-12-'+day,rating:null,status:'not_issued'}))]}};
 const data=rows(entity,5,'2026-12-07');
 assert.equal(data.length,5);assert.equal(data[0].label,'High');assert.equal(data[1].label,'No Rating');assert.equal(data[2].label,'Not issued');
 assert.ok(rows({...entity,state:'unavailable'},5,'2026-12-07').every(x=>x.label==='Unavailable'));
 const C=registry.get('western-australia-fire-danger'),card=new C();card.setConfig({entity:'sensor.forecast',view:'forecast',forecast_days:5});card.hass={states:{'sensor.forecast':entity}};
 assert.equal(card.getGridOptions().columns,12);assert.equal(card.shadowRoot.querySelector('.forecast').children.length,5);
 assert.equal(card.shadowRoot.querySelector('.value').hidden,true);
 assert.throws(()=>card.setConfig({view:'forecast',forecast_days:7}));
});
test('wide mode editor changes width and keeps entity selection',()=>{
 const C=registry.get('western-australia-fire-danger');const editor=C.getConfigElement();editor.shadowRoot=new Element();editor.setConfig({type:'custom:western-australia-fire-danger',entity:'sensor.mine'});editor.hass={states:{}};
 const form=editor.shadowRoot.querySelector('ha-form');form.handlers['value-changed']({stopPropagation(){},detail:{value:{entity:'sensor.mine',view:'forecast'}}});
 assert.equal(editor.lastEvent.detail.config.grid_options.columns,12);assert.equal(editor.lastEvent.detail.config.entity,'sensor.mine');
});
