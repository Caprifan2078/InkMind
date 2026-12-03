/* Test the actual embedded core and UI with a minimal storage/DOM adapter.
 * Does not substitute for Android/WebView instrumentation. */
'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync('app/src/main/assets/index.html','utf8');
const core=fs.readFileSync('tests/ink_exemplar.cjs','utf8');
function range(s,a,b){const x=s.indexOf(a),y=s.indexOf(b,x+a.length);assert.ok(x>=0&&y>x);return s.slice(x,y)}
const pure=range(core,'const POINTS=','function selftest(){');
const embedded=range(source,'// BEGIN PERSONAL INK CORE','// END PERSONAL INK CORE');
assert.ok(embedded.includes(pure),'Research and embedded core must match byte for byte');
const ui=range(source,"const personalInkKey=",'function openTrainingExport(){');
const storage=new Map(),nodes=new Map(),messages=[];
let confirmed=true,dialog=null,closed=0;
function element(tag,text='',cls=''){return {tag,textContent:text,cls,children:[],attrs:{},append(...items){if(this.tag==='select'&&!this.children.length&&items.length)this.value=items[0].value;this.children.push(...items)},replaceChildren(...items){this.children=[];this.append(...items)},setAttribute(k,v){this.attrs[k]=v},focus(){this.focused=true},select(){this.selected=true}}}
function button(text,fn){return {...element('button',text),onclick:fn}}
const context={
 batch:null,drawing:null,Option:function(text,value){this.text=text;this.value=value},el:element,btn:button,$:id=>{if(id==='modal')return {close(){closed++}};if(!nodes.has(id))nodes.set(id,{...element('button'),value:id==='lang'?'en-US':''});return nodes.get(id)},
 ask:(title,body,ok,label)=>{dialog={title,body,ok,label}},
 localStorage:{getItem:k=>storage.get(k)??null,setItem:(k,v)=>storage.set(k,String(v)),removeItem:k=>storage.delete(k)},
 confirm:()=>confirmed,status:m=>messages.push(m),
};
const api=vm.runInNewContext(embedded+'\n'+ui+'\n({InkExemplarCore,loadPersonalInk,openPersonalInk,personalInkReview,personalInkKey})',context);
const key=api.personalInkKey;
assert.equal(api.loadPersonalInk().items.length,0);
storage.set(key,'{broken');
assert.equal(api.loadPersonalInk().items.length,0);
storage.set(key,'x'.repeat(1500001));
assert.equal(api.loadPersonalInk().items.length,0);
storage.set(key,JSON.stringify({version:2,items:[]}));
assert.equal(api.loadPersonalInk().items.length,0);
const line={strokes:[{tool:'pen',points:[[0,0,0],[12,0,100],[12,12,200]]}],candidates:['word']};
const snapshot=JSON.stringify(line);
assert.equal(api.personalInkReview({...line,candidates:['two words']},'en-US').children.length,0);
assert.equal(api.personalInkReview(line,'fr').children.length,0);
const review=api.personalInkReview(line,'en-US');
assert.equal(review.children.length,2);
review.children[0].onclick();
assert.ok(review.children[1].textContent.includes('Нужно больше'));
assert.equal(JSON.stringify(line),snapshot);
const learned=api.InkExemplarCore.learnPersonal(null,[{text:'word',strokes:line.strokes}],'en');
assert.equal(learned.added,1);
storage.set(key,JSON.stringify(learned.profile));
assert.equal(api.loadPersonalInk().items.length,1);
assert.equal(api.loadPersonalInk(),api.loadPersonalInk());
const cached=api.loadPersonalInk();storage.set(key,JSON.stringify({version:1,items:[]}));
assert.equal(api.loadPersonalInk().items.length,0);
assert.ok(api.loadPersonalInk()!==cached);
storage.set(key,JSON.stringify(learned.profile));
assert.equal(api.loadPersonalInk().items.length,1);
nodes.get('personalInk').onclick();
assert.equal(dialog.title,'Личная модель почерка');
assert.ok(dialog.body.children.some(e=>e.textContent.includes('English: 1 / 96')));
assert.ok(dialog.body.children.some(e=>e.textContent.includes('без шифрования')));
const practice=dialog.body.children.find(e=>e.tag==='button'&&e.textContent==='Открыть задания для тренировки');
assert.ok(practice);
practice.onclick();
assert.equal(dialog.title,'Тренировка почерка');
const selects=dialog.body.children.filter(e=>e.tag==='select'), preview=dialog.body.children.find(e=>e.tag==='textarea');
assert.equal(selects.length,3);assert.equal(preview.readOnly,true);
assert.equal(selects[0].value,'en');assert.equal(preview.value.split('\n').length,6);
selects[0].value='ru';selects[0].onchange();assert.ok(/[а-яё]/u.test(preview.value));
selects[1].value='phrases';selects[1].onchange();assert.equal(selects[2].children.length,3);
selects[2].value='1';selects[2].onchange();assert.ok(preview.value.includes('150'));
assert.equal(JSON.stringify(line),snapshot);assert.ok(storage.has(key));
nodes.get('personalInk').onclick();
const remove=dialog.body.children.find(e=>e.tag==='button'&&e.textContent==='Удалить все личные образцы');
assert.ok(remove);
confirmed=false;remove.onclick();
assert.ok(storage.has(key));
confirmed=true;remove.onclick();
assert.equal(storage.has(key),false);
assert.equal(closed,2);
assert.ok(messages.at(-1).includes('удалены'));
assert.ok(source.includes('id="personalInk"'));
assert.ok(source.includes('Обучить личную модель'));
assert.ok(source.includes("if(!consent.checked)throw Error('Подтвердите проверку текста.')"));
assert.ok(source.includes('personalInkReview(line,done.lang,word=>'));
assert.equal(JSON.stringify(line),snapshot);
// An old untagged calibration cannot be silently reused.
const oldProfile=JSON.parse(JSON.stringify(learned.profile));
oldProfile.calibration.en={threshold:.02,margin:.001,knownCorrect:8,knownAccepted:8,unknownQueries:8,unknownAccepted:0,itemCount:1};
assert.equal(api.InkExemplarCore.cleanPersonal(oldProfile).calibration.en,null);
assert.equal(api.InkExemplarCore.cleanPersonal(oldProfile).items.length,1);
console.log('PASS: personal memory core parity, invalid storage, explicit deletion and non-mutating review checks');
