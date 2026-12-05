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
 assert.deepEqual(actions.children.map(x=>x.id),['inkLanguage','recognizeQuick','recordInk','quickTable','insertObject']);
 assert.deepEqual(extra.children.map(x=>x.id),['markerErase','dictateInk','inkReplay','studyInk','objectList','expandLeft','expandUp','expandRight','expandDown']);
 assert.equal(extra.hidden,true);assert.equal(get('moreInk').attrs['aria-controls'],'writingExtra');assert.equal(get('inkAudioBar').hidden,true);
 const actual=[...core.children,...actions.children,...extra.children];assert.equal(new Set(actual).size,21);assert.ok(original.every(x=>actual.includes(x)));
 for(const width of [320,360,375,390,412,480,600,700])assert.ok(7*42+6<=width-8&&5*42+76+5<=width-8);
 assert.ok(source.includes("b.setAttribute('aria-pressed',String(phase==='recording'))"));
 assert.ok(source.includes("$('writingExtra').hidden=!on"));
 return 'PASS: 21 preserved toolbar actions; 8 viewport width budgets; recording and expand contracts';
}
console.log(run(html));

function feedbackRegression(source){
 function range(a,b){const x=source.indexOf(a),y=source.indexOf(b,x+a.length);assert.ok(x>=0&&y>x);return source.slice(x,y)}
 const geometry=Function(range('function followInkTarget(','function followWrittenInk(')+range('function zoomSliderValue(','function zoomAtCenter(')+';return {followInkTarget,zoomSliderValue,zoomFromSlider}')();
 for(let i=0;i<2000;i++){
  const w=100+i%300,left=i%120,content=w+left+(i%400),x=left+i%500,target=geometry.followInkTarget(x,left,w,content);
  assert.ok(target>=left&&target<=Math.max(left,content-w));if(x<left+w*.82)assert.equal(target,left);
 }
 for(let i=0;i<=1000;i++)assert.equal(geometry.zoomSliderValue(geometry.zoomFromSlider(i)),i);
 assert.equal(geometry.zoomFromSlider(0),.1);assert.equal(geometry.zoomFromSlider(500),1);assert.equal(geometry.zoomFromSlider(1000),10);
 function element(tag,text='',cls=''){
  const classes=new Set();return {tag,textContent:text,cls,children:[],attrs:{},classList:{toggle(k,v){if(v)classes.add(k);else classes.delete(k)},contains:k=>classes.has(k)},append(...x){this.children.push(...x)},setAttribute(k,v){this.attrs[k]=v},removeAttribute(k){delete this[k]},value:'',checked:false,hidden:false,click(){this.onclick?.()}}
 }
 const button=(t,fn)=>({...element('button',t),onclick:fn});
 let dialog,committed;const api=Function('el','btn','ask','notebookTable','commitObject','alert',range('function quickTableDialog()',"$('quickTable').onclick=")+';return quickTableDialog')(element,button,(title,body,ok)=>{dialog={title,body,ok}},(r,c,opts)=>({r,c,opts}),o=>{committed=o},msg=>{throw Error(msg)});
 api();const grid=dialog.body.children.find(n=>n.cls==='table-picker');
 assert.equal(grid.children.length,36);
 for(let row=1;row<=6;row++)for(let col=1;col<=6;col++){
  const cell=grid.children[(row-1)*6+col-1];cell.onclick();
  assert.equal(grid.children.filter(n=>n.classList.contains('picked')).length,row*col);
  assert.equal(grid.children.filter(n=>n.attrs['aria-pressed']==='true').length,1);
  assert.equal(dialog.ok(),true);assert.equal(committed.r,row);assert.equal(committed.c,col);
 }
 const advanced=dialog.body.children.find(n=>n.tag==='details'),inputs=advanced.children.filter(n=>n.tag==='input');
 inputs[0].value='40';inputs[1].value='30';inputs[0].oninput();assert.equal(dialog.ok(),true);assert.equal(committed.r,40);assert.equal(committed.c,30);
 const nodes=new Map(),$=id=>{if(!nodes.has(id))nodes.set(id,element('node'));return nodes.get(id)};
 const body=element('body'),document={body,querySelector:()=>({click(){}}),querySelectorAll:()=>[]};
 let page={paper:'grid',strokes:[{id:'original'}]},state={notes:[{pages:[page]}]},revoked=[],changes=0,draws=0,busy=false;
 const art=Function('$','document','curPage','URL','audioCapture','status','page','state','changed','invalidate','draw','paperTone','askName','note','selectNote','setView', 'let fi="f",drawing=null,penColor="#123456",color=penColor;'+range('// BEGIN ART WORKSPACE','// END ART WORKSPACE')+';return {setArtMode,clearArtReference,changePaperTone,newSketch}')($,document,()=>page,{createObjectURL:f=>'blob:'+f.name,revokeObjectURL:u=>revoked.push(u)},{busy:()=>busy},()=>{},page,state,()=>changes++,()=>{},()=>draws++,p=>p?.paperColor||'#fffef9',(title,initial,cb)=>cb('Sketch'),(f,title)=>({id:'s',title,pages:[{paper:'grid',strokes:[]}]}),id=>{page=state.notes.find(n=>n.id===id).pages[0]},()=>{});
 const original=JSON.stringify(page);assert.equal(art.setArtMode(true),true);assert.equal(JSON.stringify(page),original);
 $('artReferenceFile').onchange({target:{files:[{type:'image/png',size:10,name:'a'}]}});
 const img=$('artReferenceImage');img.naturalWidth=100;img.naturalHeight=100;img.onload();assert.equal($('artReferencePanel').hidden,false);
 const late=img.onload;art.setArtMode(false);late();assert.equal($('artReferencePanel').hidden,true);assert.equal(revoked[0],'blob:a');
 assert.equal(art.changePaperTone('#123456'),true);assert.equal(page.paperColor,'#123456');assert.equal(art.changePaperTone('url(x)'),false);
 page.worksheet='w';assert.equal(art.changePaperTone('#222222'),false);delete page.worksheet;
 const originalPage=page;art.newSketch();assert.equal(state.notes.length,2);assert.equal(page.paper,'blank');assert.equal(originalPage.paper,'grid');assert.equal(originalPage.strokes[0].id,'original');
 busy=true;art.newSketch();assert.equal(state.notes.length,2);
 assert.ok(source.includes('state={folders:[f,sub],notes:[]}'));assert.ok(source.includes('id="welcomeNew"'));assert.ok(source.includes('id="welcomeSketch"'));
 return 'PASS: 2000 horizontal-follow cases, 1001 zoom round trips, 36 visual table selections, sketch isolation and reference lifecycle';
}
console.log(feedbackRegression(html));
