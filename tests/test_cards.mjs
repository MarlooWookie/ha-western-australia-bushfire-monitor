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
vm.runInContext(source.replace('  class BushfireCard extends HTMLElement {','  globalThis.describeForTest=describe;\n  class BushfireCard extends HTMLElement {'),context);
const describe=context.describeForTest;
const state=(value,unit)=>({state:value,attributes:{unit_of_measurement:unit}});
test('six independent picker cards register once and accept empty previews',()=>{
 assert.equal(context.window.customCards.length,6);
 for(const entry of context.window.customCards){const C=registry.get(entry.type);const card=new C();card.setConfig(C.getStubConfig());card.hass={states:{}};assert.equal(card.shadowRoot.querySelector('.value').textContent,'Sensor not available');}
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
 assert.equal(describe('fire-ban',state('on')).label,'Ban declared');
 assert.equal(describe('fire-ban',state('off')).label,'Ban not confirmed');
 assert.match(describe('bushfire-warning',state('No listed warning')).detail,/not an all-clear/);
 assert.equal(describe('bushfire-warning',state('Emergency Warning')).tone,'extreme');
});
test('counts preserve zero and reject malformed numbers; distances require km',()=>{
 assert.equal(describe('nearby-incidents',state('0')).label,'0 listed');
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
 assert.equal(card.shadowRoot.querySelector('.value').textContent,'Data unavailable');
 card.shadowRoot.querySelector('button').handlers.click();
 assert.equal(card.lastEvent.type,'hass-more-info');assert.equal(card.lastEvent.detail.entityId,'sensor.district');
 assert.throws(()=>card.setConfig({entity:'light.test'}));
});
test('visual editor exposes sensor selection and preserves card type when edited',()=>{
 const C=registry.get('western-australia-fire-danger');const editor=C.getConfigElement();editor.shadowRoot=new Element();
 editor.setConfig({type:'custom:western-australia-fire-danger',show_details:true});editor.hass={states:{}};
 const form=editor.shadowRoot.querySelector('ha-form');
 assert.equal(form.schema[0].selector.entity.domain,'sensor');
 form.handlers['value-changed']({stopPropagation(){},detail:{value:{entity:'sensor.real_district',name:'Today'}}});
 assert.equal(editor.lastEvent.type,'config-changed');
 assert.equal(editor.lastEvent.detail.config.type,'custom:western-australia-fire-danger');
 assert.equal(editor.lastEvent.detail.config.entity,'sensor.real_district');
 editor.hass={states:{}};assert.equal(editor.shadowRoot.children.length,2);
});
