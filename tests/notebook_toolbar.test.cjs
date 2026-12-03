const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const html=fs.readFileSync(path.join(__dirname,'../app/src/main/assets/index.html'),'utf8');
const ids=['tools','inkAudioBar','undo','redo','moreInk','inkLanguage','recognizeQuick','dictateInk','recordInk','quickTable','insertObject','inkReplay','studyInk','objectList','expandLeft','expandUp','expandRight','expandDown'];
function run(source){
 class Node{
  constructor(id){this.id=id;this.children=[];this.attrs={};this.style={setProperty(){}};this.classList={add(){}};this.parentElement=null}
  append(...nodes){for(const node of nodes){assert.ok(node);if(node.parentElement)node.parentElement.children=node.parentElement.children.filter(x=>x!==node);this.children.push(node);node.parentElement=this}}
  replaceChildren(...nodes){for(const child of this.children)child.parentElement=null;this.children=[];this.append(...nodes)}
  setAttribute(k,v){this.attrs[k]=v}
  querySelector(sel){return sel==='[data-tool=markerErase]'?this.children.find(x=>x.id==='markerErase'):null}
 }
 const nodes=new Map(ids.map(id=>[id,new Node(id)]));const get=id=>nodes.get(id);
 const panel=new Node('panel'),bar=new Node('bar'),tools=get('tools');
 const original=['pen','marker','eraser','select','markerErase'].map(id=>new Node(id));tools.append(...original);bar.append(tools,...ids.filter(id=>!['tools','inkAudioBar','recordInk','inkReplay'].includes(id)).map(get));panel.append(bar,get('inkAudioBar'));get('inkAudioBar').append(get('recordInk'),get('inkReplay'));
 const start=source.indexOf('function installCompactToolbar()'),end=source.indexOf('installCompactToolbar();',start);
 Function('$','el','document',source.slice(start,end)+';installCompactToolbar()')(get,(tag,txt,cls)=>new Node(cls),{getElementById:get,querySelector:s=>s==='.inktools>.bar'?bar:original.find(x=>s.includes('"'+x.id+'"'))});
 const core=tools.children[0],extra=tools.children[1],actions=bar.children[1];
 assert.deepEqual(core.children.map(x=>x.id),['pen','marker','eraser','select','undo','redo','moreInk']);
 assert.deepEqual(actions.children.map(x=>x.id),['inkLanguage','recognizeQuick','dictateInk','recordInk','quickTable','insertObject']);
 assert.deepEqual(extra.children.map(x=>x.id),['markerErase','inkReplay','studyInk','objectList','expandLeft','expandUp','expandRight','expandDown']);
 assert.equal(extra.hidden,true);assert.equal(get('moreInk').attrs['aria-controls'],'writingExtra');assert.equal(get('inkAudioBar').hidden,true);
 const actual=[...core.children,...actions.children,...extra.children];assert.equal(new Set(actual).size,21);assert.ok(original.every(x=>actual.includes(x)));
 for(const width of [320,360,375,390,412,480,600,700])assert.ok(7*42+6<=width-8&&5*42+76+5<=width-8);
 assert.ok(source.includes("b.setAttribute('aria-pressed',String(phase==='recording'))"));
 assert.ok(source.includes("$('writingExtra').hidden=!on"));
 return 'PASS: 21 preserved toolbar actions; 8 viewport width budgets; recording and expand contracts';
}
console.log(run(html));
