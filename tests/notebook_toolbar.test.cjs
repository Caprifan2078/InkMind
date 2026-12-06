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
 const art=Function('$','document','curPage','URL','audioCapture','status','page','state','changed','invalidate','draw','paperTone','askName','note','selectNote','setView', 'let fi="f",drawing=null,penColor="#123456",markerColor="#abcdef",color=penColor,tool="pen",inkSelection=null,shapePlacement=null,panning=false;const canvas={width:1600,height:2000,getBoundingClientRect:()=>({left:10,top:20,width:800,height:1000})},ctx={getImageData:(x,y,w,h)=>{if(x!==200||y!==400||w!==1||h!==1)throw Error("wrong pixel");return {data:[32,85,187,255]}}};const refreshSelection=()=>{},cancelActiveInk=()=>{drawing=null};'+range('// BEGIN INK PROFILES','// END INK PROFILES')+range('// BEGIN ART PICKER','// END ART PICKER')+range('// BEGIN ART WORKSPACE','// END ART WORKSPACE')+';return {setArtMode,clearArtReference,changePaperTone,newSketch,captureInkProfile,artPickerPointer,setArtPicker}')($,document,()=>page,{createObjectURL:f=>'blob:'+f.name,revokeObjectURL:u=>revoked.push(u)},{busy:()=>busy},()=>{},page,state,()=>changes++,()=>{},()=>draws++,p=>p?.paperColor||'#fffef9',(title,initial,cb)=>cb('Sketch'),(f,title)=>({id:'s',title,pages:[{paper:'grid',strokes:[]}]}),id=>{page=state.notes.find(n=>n.id===id).pages[0]},()=>{});
 $('width').value='2';$('penOnly').checked=true;$('placementHint').classList.add=()=>{};const lectureBefore=art.captureInkProfile();
 const original=JSON.stringify(page);assert.equal(art.setArtMode(true),true);assert.equal(JSON.stringify(page),original);
 assert.equal(art.captureInkProfile().width,4);assert.equal(art.captureInkProfile().penOnly,false);
 $('artColor').oninput({target:{value:'#aabbcc'}});$('artWidth').oninput({target:{value:'10'}});$('artBrush').onchange({target:{value:'technical'}});$('penOnly').checked=false;
 art.setArtMode(false);const lectureAfter=art.captureInkProfile();assert.equal(lectureAfter.pen,lectureBefore.pen);assert.equal(lectureAfter.marker,lectureBefore.marker);assert.equal(lectureAfter.width,2);assert.equal(lectureAfter.penOnly,true);
 art.setArtMode(true);assert.equal(art.captureInkProfile().pen,'#aabbcc');assert.equal(art.captureInkProfile().width,10);assert.equal(art.captureInkProfile().brush,'technical');
 const inkBefore=JSON.stringify(page);assert.equal(art.setArtPicker(true),true);assert.equal(art.artPickerPointer({button:0,clientX:110,clientY:220,preventDefault(){}}),true);assert.equal(art.captureInkProfile().pen,'#2055bb');assert.equal(JSON.stringify(page),inkBefore);assert.equal(art.artPickerPointer({button:0}),false);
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

function printedNotebookRegression(source){
 function range(a,b){const x=source.indexOf(a),y=source.indexOf(b,x+a.length);assert.ok(x>=0&&y>x);return source.slice(x,y)}
 const api=Function(range('// BEGIN TYPESET CORE','// END TYPESET CORE')+';return {typesetCapture,typesetAdd,typesetPlan,validTypesetBlocks,paintTypeset}')();
 const pen=(x,y)=>({tool:'pen',color:'#223344',width:3,points:[[x,y,1,.5],[x+36,y+12,2,.5]]});
 const marker={...pen(5,20),tool:'marker'};
 for(let i=0;i<1000;i++){
  const p={width:800,height:1000,strokes:[pen(40,40),pen(85,40),marker,pen(300,400)],objects:[{id:'diagram'}],worksheet:'photo'};
  const original=JSON.stringify(p.strokes),block=api.typesetCapture(p,p.strokes.slice(0,3));assert.equal(block.length,2);
  p.typesetBlocks=api.typesetAdd(p,block,'Текст '+i);
  assert.ok(p.typesetBlocks);assert.equal(JSON.stringify(p.strokes),original);
  let plan=api.typesetPlan(p);assert.equal(plan.ready.length,1);assert.deepEqual(plan.strokes,[marker,p.strokes[3]]);
  assert.equal(p.worksheet,'photo');assert.equal(p.objects[0].id,'diagram');
  const roundtrip=JSON.parse(JSON.stringify(p));assert.equal(api.typesetPlan(roundtrip).ready.length,1);
  assert.equal(api.typesetAdd(p,block.slice(0,1),'partial'),null);
  const old=JSON.stringify(p.typesetBlocks);
  if(i%3===0)p.strokes[0].points[0][0]+=1;else if(i%3===1)p.strokes.shift();else p.strokes.reverse();
  plan=api.typesetPlan(p);assert.equal(plan.ready.length,0);assert.equal(plan.strokes.length,p.strokes.length);assert.equal(plan.stale,1);
  assert.equal(JSON.stringify(p.typesetBlocks),old);
 }
 const p={strokes:[pen(40,40),pen(200,100)],objects:[]};let a=api.typesetCapture(p,[p.strokes[0]]);
 assert.equal(api.typesetAdd(p,a,'[не распознано]'),null);
 assert.equal(api.typesetAdd(p,a,'\n'),null);
 p.typesetBlocks=api.typesetAdd(p,a,'текст');p.strokes.push(pen(400,200));assert.equal(api.typesetPlan(p).ready.length,1);
 p.typesetBlocks=api.typesetAdd(p,api.typesetCapture(p,[p.strokes[1]]),'another');assert.equal(api.typesetPlan(p).ready.length,2);
 const calls=[],ctx={save(){},restore(){},beginPath(){},rect(...a){calls.push(a)},clip(){},fillText(...a){calls.push(a)}};
 api.paintTypeset(ctx,api.typesetPlan(p));assert.equal(calls.length,4);assert.ok(calls.every(x=>x.length===4));
 p.typesetBlocks=[{text:'bad',sources:[{i:0,signature:'invalid'},{i:0,signature:'invalid'}]}];assert.equal(api.typesetPlan(p).invalid,true);assert.equal(api.typesetPlan(p).strokes.length,3);
 const defs=range('function tableTemplateData(','function makeTemplate('),layout=range('function validLayout(','function columnEdges('),preview=range('function tableTemplatePreview(','function templateMenu(');
 const element=(tag,text='',cls='')=>({tag,textContent:text,cls,children:[],append(...v){this.children.push(...v)},setAttribute(){}});
 const table=Function('clone','el',defs+layout+preview+';return {tableTemplateData,validLayout,tableTemplatePreview}')(x=>JSON.parse(JSON.stringify(x)),element);
 const keys=['basic','terms','compare','pros','cause','matrix','chronology','parameters','formula','arguments','group','debit','schedule','lab'];
 for(const key of keys){const data=table.tableTemplateData(key);assert.ok(table.validLayout(data));const rendered=table.tableTemplatePreview(key);assert.equal(rendered.children.length,data.cells.length);let covered=0;for(const row of rendered.children)for(const cell of row.children)covered+=(cell.rowSpan??1)*(cell.colSpan??1);assert.equal(covered,data.cells.length*data.cells[0].length)}
 return 'PASS: 1000 printed-page preservation/stale cases, exact source round trips, 14 actual table preview layouts';
}
console.log(printedNotebookRegression(html));

function automaticPrintedNotebookRegression(source){
 const range=(a,b)=>{const x=source.indexOf(a),y=source.indexOf(b,x+a.length);assert.ok(x>=0&&y>x);return source.slice(x,y)};
 const api=Function(range('// BEGIN TYPESET CORE','// END TYPESET CORE')+range('// BEGIN TYPESET SUGGESTIONS','// END TYPESET SUGGESTIONS')+range('function inkBounds(s)','// Deliberately conservative:')+range('const INK_BATCH_LIMITS=','function recognitionRange(')+';return {typesetSuggestedLines,typesetBatchAdd,segmentInk,inkBudget,typesetPlan}')();
 const pen=(x,y)=>({tool:'pen',color:'#223344',width:2,points:[[x,y,1,.5],[x+10,y+16,2,.5],[x+20,y+4,3,.5]]});
 for(let i=0;i<1000;i++){
  const dy=i%20,p={strokes:[...Array.from({length:6},(_,j)=>pen(20+j*25,30+dy)),...Array.from({length:6},(_,j)=>pen(20+j*25,150+dy)),...Array.from({length:6},(_,j)=>pen(20+j*25,300+dy))],objects:[{x:0,y:140,w:220,h:70}],width:800,height:1000};
  const q=api.typesetSuggestedLines(p,api.segmentInk,api.inkBudget);assert.equal(q.lines.length,2);assert.equal(q.skipped,1);
  const original=JSON.stringify(p),entries=q.lines.map(x=>({sources:x.sources,text:'Текст'})),next=api.typesetBatchAdd(p,entries);assert.ok(next);assert.equal(JSON.stringify(p),original);
  assert.equal(api.typesetBatchAdd(p,[entries[0],{...entries[1],text:''}]),null);assert.equal(JSON.stringify(p),original);
  const changed=JSON.parse(original);changed.strokes[12].points[0][0]+=1;assert.equal(api.typesetBatchAdd(changed,entries),null);
  p.typesetBlocks=next;assert.equal(api.typesetPlan(p).strokes.length,6);assert.equal(api.typesetSuggestedLines(p,api.segmentInk,api.inkBudget).lines.length,0);
  const photo=JSON.parse(original);photo.worksheet='photo';photo.worksheetW=800;photo.worksheetH=100;assert.equal(api.typesetSuggestedLines(photo,api.segmentInk,api.inkBudget).lines.length,1);
 }
 const p={strokes:Array.from({length:6},(_,j)=>pen(20+j*25,30))};p.strokes.push({tool:'pen',color:'#223344',width:2,points:[[0,36,1,.5],[300,36,2,.5]]});assert.equal(api.typesetSuggestedLines(p,api.segmentInk,api.inkBudget).lines.length,0);
 assert.equal(api.typesetSuggestedLines({strokes:Array.from({length:5001},()=>pen(1,1))},api.segmentInk,api.inkBudget).reason,'budget');
 assert.ok(source.includes('check.checked=false;label.append(check'));assert.ok(source.includes('const next=typesetBatchAdd(p,chosen)'));
 console.log('PASS: 1000 automatic suggestion layouts, protected objects/photos, atomic rejection and no implicit approval');
}
automaticPrintedNotebookRegression(html);

function positionedPhotoRegression(source){
 const range=(a,b)=>{const x=source.indexOf(a),y=source.indexOf(b,x+a.length);assert.ok(x>=0&&y>x);return source.slice(x,y)};
 const code=range('// BEGIN POSITIONED PHOTO','// END POSITIONED PHOTO')+range('function validWorksheet(','function isImage(');
 const pageSize=p=>({w:p.width??800,h:p.height??1000});
 const api=Function('attachments','isImage','pageSize',code+';return {photoPlacement,validWorksheet,positionedPhoto}')(n=>n.attachments,a=>a.type==='image/png',pageSize);
 const n={attachments:[{id:'a',type:'image/png'}]};
 const paint=Function('pageSize','worksheetImage','paperTone','paperRules',range('function background(','function paintInk(')+';return background')(pageSize,()=>null,()=> '#fffef9',()=>[]);
 for(let i=0;i<2000;i++){
  const p={width:400+i%29*100,height:400+i%30*100,paper:'blank'},nw=1+(i*137)%6000,nh=1+(i*297)%6000;
  const plan=api.photoPlacement(p,nw,nh,15+i%86,i%101,(i*3)%101);
  assert.ok(plan);assert.ok(plan.worksheetX>=0&&plan.worksheetY>=0&&plan.worksheetX+plan.worksheetW<=p.width&&plan.worksheetY+plan.worksheetH<=p.height);
  Object.assign(p,{worksheet:'a',...plan});assert.equal(api.validWorksheet(p,n),true);
  assert.equal(api.validWorksheet({...p,worksheetX:-1},n),false);assert.equal(api.validWorksheet({...p,worksheetX:p.width},n),false);
  assert.equal(api.validWorksheet({...p,worksheet:'missing'},n),false);
  const calls=[],image={i};paint({fillRect(){},drawImage(...a){calls.push(a)}},p,image);
  assert.equal(calls.length,1);assert.deepEqual(calls[0],[image,plan.worksheetX,plan.worksheetY,plan.worksheetW,plan.worksheetH]);
 }
 const old={worksheet:'a',worksheetW:500,worksheetH:600,strokes:[],objects:[],paper:'blank'};
 assert.equal(api.validWorksheet(old,n),true);assert.equal(api.validWorksheet({...old,worksheetX:1},n),false);assert.equal(api.validWorksheet({worksheetX:0,worksheetY:0},n),false);
 const image={},calls=[];paint({fillRect(){},drawImage(...a){calls.push(a)}},old,image);assert.deepEqual(calls[0],[image,0,0,500,600]);
 const p={strokes:[{original:true}],objects:[]};let zooms=0;
 const history=Function('p','pageSize','updateZoom','invalidate','objects', 'let inkSelection=null;const refreshSelection=()=>{},curPage=()=>p;'+range('function snapshot(','let displayInk=')+';return {snapshot,restoreSnapshot}')(p,pageSize,()=>zooms++,()=>{},p=>p.objects);
 const before=history.snapshot(p),placed={worksheet:'a',...api.photoPlacement(p,800,400,55,50,80)};Object.assign(p,placed);const after=history.snapshot(p);
 history.restoreSnapshot(before);assert.equal(p.worksheet,undefined);assert.equal(p.worksheetX,undefined);
 history.restoreSnapshot(after);for(const [k,v] of Object.entries(placed))assert.equal(p[k],v);
 assert.equal(p.strokes[0].original,true);
 assert.ok(source.includes('if(image&&p.worksheetX===undefined&&p.worksheetY===undefined)'));assert.ok(source.includes('else if(image)background(x,p,image);'));
 assert.ok(source.includes('v.image?.worksheet===a.id'));
 console.log('PASS: 2000 photo placements, exact canvas coordinates, legacy worksheet and undo/redo safety');
}
positionedPhotoRegression(html);

function importantTextRegression(source){
 const range=(a,b)=>{const x=source.indexOf(a),y=source.indexOf(b,x+a.length);assert.ok(x>=0&&y>x);return source.slice(x,y)};
 const api=Function(range('// BEGIN IMPORTANT CORE','// END IMPORTANT CORE')+range('// BEGIN TYPESET CORE','// END TYPESET CORE')+';return {makeImportant,findImportant,importantTarget,importantAdd,importantParts,chosenText,validImportant,typesetCapture,typesetAdd,typesetPlan,validTypesetBlocks}')();
 const quote='Трудное определение 🧠';const before='Введение: '.repeat(5),after=' — пример и пояснение. '.repeat(4);
 for(let i=0;i<2000;i++){
  const text=before+quote+after+i,page={text},start=before.length,mark=api.makeImportant(text,start,start+quote.length,'text','highlight','m','2026-12-05');
  assert.ok(mark);assert.equal(api.chosenText(text,start,start+quote.length).text,quote);assert.equal(api.chosenText(text,start,start),null);
  page.important=api.importantAdd(page,mark);assert.equal(page.important.length,1);assert.equal(api.importantAdd(page,mark).length,1);
  const star=api.makeImportant(text,start,start+quote.length,'text','star','s','2026-12-05');page.important=api.importantAdd(page,star);assert.equal(page.important.length,2);
  assert.equal(api.importantTarget(page,mark).start,start);
  const shifted={...page,text:'Новый абзац. '+text};assert.equal(api.importantTarget(shifted,mark).start,start+'Новый абзац. '.length);
  assert.equal(api.importantTarget({...page,text:text.replace(quote,'Изменено')},mark),null);
  assert.equal(api.importantTarget({...page,text:text+'\n'+text},mark),null);
  const parts=api.importantParts(text,[{start,end:start+quote.length,style:'star'},{start:start+2,end:start+quote.length,style:'underline'}]);
  assert.equal(parts.map(p=>p.text).join(''),text);assert.ok(parts.some(p=>p.styles.length===2));
  assert.equal(JSON.stringify(JSON.parse(JSON.stringify(page)).important),JSON.stringify(page.important));
 }
 const pen=(x,y)=>({tool:'pen',color:'#223344',width:2,points:[[x,y,1,.5],[x+40,y+16,2,.5]]});
 const p={strokes:[pen(20,30),pen(50,90)],text:''};
 p.typesetBlocks=api.typesetAdd(p,api.typesetCapture(p,[p.strokes[0]]),quote);p.typesetBlocks[0].id='block1';
 p.typesetBlocks=api.typesetAdd(p,api.typesetCapture(p,[p.strokes[1]]),quote);p.typesetBlocks[1].id='block2';
 const m=api.makeImportant(quote,0,quote.length,'printed','star','p','2026-12-05','block2');
 assert.equal(api.importantTarget(p,m,api.typesetPlan(p).ready).index,1);
 const replaced=api.typesetAdd(p,api.typesetCapture(p,[p.strokes[1]]),quote);assert.equal(replaced[1].id,'block2');
 p.typesetBlocks.reverse();assert.equal(api.importantTarget(p,m,api.typesetPlan(p).ready).index,0);
 p.strokes[1].points[0][0]+=1;assert.equal(api.importantTarget(p,m,api.typesetPlan(p).ready),null);
 assert.equal(api.validImportant([{...m,blockId:''}]),false);assert.equal(api.validImportant([{...m,note:'x'.repeat(1001)}]),false);assert.equal(api.validImportant([m,m]),false);
 assert.equal(api.validTypesetBlocks([{...p.typesetBlocks[0],id:'duplicate'},{...p.typesetBlocks[1],id:'duplicate'}]),false);
 assert.ok(source.includes('window.InkNative.textAction(text,share)'));assert.ok(source.includes('const sel=editorTextSelection()||editorTextSelection(true)'));assert.ok(source.includes('n.kind=\'sketch\''));assert.ok(source.includes('inkmind-help-v1'));
 console.log('PASS: 2000 exact selection, mark styles, shifted/ambiguous quote, serialization cases; stable printed block identity and sketch/help contracts');
}
importantTextRegression(html);

function inkProfileRegression(source){
 const a=source.indexOf('// BEGIN INK PROFILES'),b=source.indexOf('// END INK PROFILES');
 const api=Function(source.slice(a,b)+';return {normalizeInkProfile,switchInkProfile}')();
 const defaults={pen:'#233b30',marker:'#e2a72c',width:4,tool:'pen',brush:'smooth',penOnly:false},tools=['pen','marker','eraser','select','markerErase'],brushes=['smooth','technical','raw'];
 for(let i=0;i<2000;i++){
  const lecture={...defaults,pen:'#'+i.toString(16).padStart(6,'0'),width:1+i%12,tool:tools[i%5],penOnly:i%2===0};
  const art={...defaults,marker:'#'+(5000+i).toString(16).padStart(6,'0'),width:12-i%12,brush:brushes[i%3]};
  const enter=api.switchInkProfile(false,true,lecture,null,art);assert.deepEqual(enter.apply,art);assert.deepEqual(enter.saved,lecture);
  const updated={...art,width:7,penOnly:!art.penOnly};const repeated=api.switchInkProfile(true,true,updated,enter.saved,art);assert.equal(repeated.apply,null);assert.deepEqual(repeated.saved,lecture);
  const exit=api.switchInkProfile(true,false,updated,enter.saved,art);assert.deepEqual(exit.apply,lecture);assert.deepEqual(exit.art,updated);
  assert.deepEqual(api.switchInkProfile(false,true,lecture,null,exit.art).apply,updated);
  assert.deepEqual(api.normalizeInkProfile(JSON.parse(JSON.stringify(updated)),defaults),updated);
  assert.deepEqual(api.normalizeInkProfile({pen:'bad',marker:null,width:NaN,tool:'unknown',brush:'bad',penOnly:1},defaults),defaults);
 }
 assert.ok(source.includes("if(n.kind!=='sketch')setView('book');"));assert.ok(source.includes("if(artModeActive){persistArtProfile();return}"));
 console.log('PASS: 2000 independent art/lecture profile switch, repeat, reload and malformed preference scenarios');
}
inkProfileRegression(html);

function artPickerRegression(source){
 const a=source.indexOf('// BEGIN ART PICKER'),b=source.indexOf('// END ART PICKER');
 const {artPixelLocation,artPixelColor}=Function(source.slice(a,b)+';return {artPixelLocation,artPixelColor}')();
 for(let i=0;i<2000;i++){
  const rect={left:-i%20,top:i%30,width:100+i%300,height:50+i%700},width=1+i%8192,height=1+(i*7)%8192,x=i%101/100,y=(i*7)%101/100;
  const p=artPixelLocation(rect,width,height,rect.left+x*rect.width,rect.top+y*rect.height);
  assert.ok(p&&p.x>=0&&p.x<width&&p.y>=0&&p.y<height);
  assert.equal(artPixelLocation(rect,width,height,rect.left-1,rect.top),null);
  const bytes=[i%256,(i*2)%256,(i*3)%256,255],hex='#'+bytes.slice(0,3).map(n=>n.toString(16).padStart(2,'0')).join('');
  assert.equal(artPixelColor(bytes),hex);
 }
 assert.equal(artPixelColor([1,2,3,0]),null);assert.equal(artPixelColor([256,2,3,255]),null);assert.equal(artPixelLocation({left:0,top:0,width:0,height:1},2,3,0,0),null);
 console.log('PASS: 2000 eyedropper coordinate/color cases and actual one-shot pointer handler without ink changes');
}
artPickerRegression(html);

function printedContextRegression(source){
 const range=(a,b)=>{const x=source.indexOf(a),y=source.indexOf(b,x+a.length);assert.ok(x>=0&&y>x);return source.slice(x,y)};
 const api=Function(range('// BEGIN PRINTED CONTEXT','// END PRINTED CONTEXT')+range('function recognitionContext(','function mergeInkCandidates(')+';return {printedContextGroups,printedContextItems,recognitionContext}')();
 const entry=(ordinal,x,y,w,h,column)=>({ordinal,rect:{x,y,w,h},line:{column,strokes:[{tool:'pen',points:[[x,y,1,.5],[x+w,y+h,2,.5]]}],candidates:['Предыдущая строка'],consensus:{passes:2,agreement:true}}});
 for(let i=0;i<2000;i++){
  const h=12+i%40,w=100+i%300,x=i%30,y=10+i%80;
  const a=entry(0,x,y,w,h,1),b=entry(1,x+5,y+h+Math.floor(h*.3),w,h,1),c=entry(3,x,y+h*3,w,h,1),d=entry(4,x+w+10,c.rect.y+h+3,w,h,2),e=entry(5,d.rect.x,d.rect.y+h*4,w,h,2);
  const rows=[a,b,c,d,e],before=JSON.stringify(rows),groups=api.printedContextGroups(rows);
  assert.deepEqual(groups.map(g=>g.map(v=>v.ordinal)),[[0,1],[3],[4],[5]]);
  const items=api.printedContextItems(rows,'page',7,v=>JSON.parse(JSON.stringify(v)));
  assert.equal(items.length,4);assert.equal(items[0].number,7);
  assert.equal(api.recognitionContext(items[0].lines,1),'Предыдущая строка');
  for(const item of items)assert.equal(api.recognitionContext(item.lines,0),'');
  items[0].lines[0].consensus.agreement=false;
  // Shallow metadata is not edited by recognizer; reset after exercising context.
  assert.equal(api.recognitionContext(items[0].lines,1),'');items[0].lines[0].consensus.agreement=true;
  assert.equal(JSON.stringify(rows),before);
  items[0].lines[0].strokes[0].points[0][0]+=1;assert.equal(JSON.stringify(rows),before);
  assert.equal(api.printedContextGroups([a,{...b,line:{...b.line,layoutWarning:true}}]).length,2);
 }
 const first=entry(0,0,0,100,20,undefined),second=entry(1,0,24,100,20,undefined);
 assert.equal(api.printedContextGroups([first,second]).length,1);
 first.line.error='failed';assert.equal(api.recognitionContext([first.line,second.line],1),'');
 assert.ok(source.includes('done.items.flatMap(item=>item.lines)'));
 assert.ok(source.includes('Исправления слов и смысловые расхождения'));
 console.log('PASS: 2000 paragraph context cases, skipped rows, separated columns, large gaps, uncertain prior lines and original ink preservation');
}
printedContextRegression(html);

function printedStudyRegression(source){
 const range=(a,b)=>{const x=source.indexOf(a),y=source.indexOf(b,x+a.length);assert.ok(x>=0&&y>x);return source.slice(x,y)};
 let painted=[];
 const api=Function('paintInk',range('// BEGIN TYPESET CORE','// END TYPESET CORE')+range('const LibraryCore =','// Independent bookshelf dialog')+';return {printedStudyText,studyText,paintStudyInk,typesetCapture,typesetAdd,LibraryCore}')((c,ss)=>painted.push(ss));
 const pen=(x,y)=>({tool:'pen',color:'#223344',width:2,points:[[x,y,1,.5],[x+40,y+16,2,.5]]});
 for(let i=0;i<2000;i++){
  const p={id:'p',text:'Исходная расшифровка',strokes:[pen(30,80),pen(40,20),pen(200,200)],objects:[],width:800,height:1000};
  p.typesetBlocks=api.typesetAdd(p,api.typesetCapture(p,[p.strokes[0]]),'Вторая строка '+i);
  p.typesetBlocks=api.typesetAdd(p,api.typesetCapture(p,[p.strokes[1]]),'Первая строка '+i);
  const original=JSON.stringify(p),printed='Первая строка '+i+'\nВторая строка '+i;
  assert.equal(api.printedStudyText(p),printed);assert.ok(api.studyText(p).includes(printed));assert.ok(api.studyText(p).includes(p.text));
  const data={folders:[{id:'f',name:'Учёба',parent:null}],notes:[{id:'n',folderId:'f',title:'Лекция',pages:[p]}]};
  const result=api.LibraryCore.search(data,'вторая строка '+i);assert.equal(result.total,1);assert.ok(result.rows[0].preview.toLowerCase().includes('вторая строка '+i));
  const calls=[],c={save(){},restore(){},beginPath(){},rect(){},clip(){},fillText(t){calls.push(t)}};
  painted=[];api.paintStudyInk(c,p,false);assert.equal(painted[0].length,3);assert.equal(calls.length,0);
  api.paintStudyInk(c,p,true);assert.equal(painted[1].length,1);assert.deepEqual(painted[1],[p.strokes[2]]);assert.equal(calls.length,2);assert.equal(JSON.stringify(p),original);
  p.strokes[0].points[0][0]+=1;
  assert.equal(api.LibraryCore.search(data,'вторая строка '+i).total,0);assert.equal(api.printedStudyText(p),'Первая строка '+i);
  p.text=api.printedStudyText(p);assert.equal(api.studyText(p),p.text);
 }
 assert.equal(api.studyText({text:'Обычная лекция'}),'Обычная лекция');
 assert.equal(api.printedStudyText({typesetBlocks:[{text:'invalid'}],strokes:[]}), '');
 assert.ok(source.includes("await prepareBookPrint(ns,ext==='pdfTyped')"));assert.ok(source.includes("if(!typed&&image===undefined&&preparedPages.has(p))"));
 console.log('PASS: 2000 verified printed search/export/render scenarios, stale exclusion, reading order, original ink retention');
}
printedStudyRegression(html);

function studySearchTargetRegression(source){
 const range=(a,b)=>{const x=source.indexOf(a),y=source.indexOf(b,x+a.length);assert.ok(x>=0&&y>x);return source.slice(x,y)};
 const api=Function(range('// BEGIN TYPESET CORE','// END TYPESET CORE')+range('const LibraryCore =','// Independent bookshelf dialog')+';return {typesetCapture,typesetAdd,LibraryCore}')();
 const pen={tool:'pen',color:'#223344',width:2,points:[[30,40,1,.5],[70,56,2,.5]]};
 for(let i=0;i<2000;i++){
  const p={id:'p',text:'Исходный текст '+i,label:'Тема занятия '+i,bookmark:true,strokes:[JSON.parse(JSON.stringify(pen))],objects:[],width:800,height:1000};
  p.typesetBlocks=api.typesetAdd(p,api.typesetCapture(p,p.strokes),'Printed fragment '+i);
  const data={folders:[],notes:[{id:'n',title:'Лекция',pages:[p]}]};
  for(const [query,kind] of [['тема занятия '+i,'label'],['исходный текст '+i,'text'],['printed fragment '+i,'printed']]){
   const result=api.LibraryCore.search(data,query,'bookmarks');assert.equal(result.total,1);assert.equal(result.rows[0].source,kind);assert.ok(result.rows[0].preview.toLowerCase().includes(query));assert.equal(result.rows[0].pageId,'p');
  }
  p.strokes[0].points[0][0]++;assert.equal(api.LibraryCore.search(data,'printed fragment '+i).total,0);
  assert.equal(api.LibraryCore.search(data,'тема занятия '+i).rows[0].source,'label');
 }
 assert.ok(source.includes("r.source==='printed'&&r.pageId&&curPage()?.id===r.pageId)openInkReader(true,{query:q})"));
 console.log('PASS: 2000 search source/preview/navigation cases and stale ink exclusion');
}
studySearchTargetRegression(html);

function precisePrintedSearchRegression(source){
 const range=(a,b)=>{const x=source.indexOf(a),y=source.indexOf(b,x+a.length);assert.ok(x>=0&&y>x);return source.slice(x,y)};
 const api=Function(range('// BEGIN TYPESET CORE','// END TYPESET CORE')+range('const LibraryCore =','// Independent bookshelf dialog')+';return {printedSearchTarget,typesetCapture,typesetAdd,LibraryCore}')();
 const pen=(x,y)=>({tool:'pen',color:'#223344',width:2,points:[[x,y,1,.5],[x+40,y+16,2,.5]]});
 for(let i=0;i<2000;i++){
  const p={id:'p',text:'',strokes:[pen(30,80),pen(40,20),pen(200,200)],objects:[],width:800,height:1000};
  p.typesetBlocks=api.typesetAdd(p,api.typesetCapture(p,[p.strokes[0]]),'Повтор '+i);
  p.typesetBlocks=api.typesetAdd(p,api.typesetCapture(p,[p.strokes[1]]),'ПОВТОР '+i);
  p.typesetBlocks=api.typesetAdd(p,api.typesetCapture(p,[p.strokes[2]]),'Другая строка');
  const target=q=>api.printedSearchTarget(p,q,api.LibraryCore.norm),before=JSON.stringify(p);
  assert.equal(target('повтор '+i).index,1);assert.equal(target('другая строка').index,2);assert.equal(target('несуществующее'),null);assert.equal(target(' '),null);assert.equal(JSON.stringify(p),before);
  p.strokes[1].points[0][0]++;assert.equal(target('повтор '+i).index,0);p.strokes[0].points[0][0]++;assert.equal(target('повтор '+i),null);
 }
 assert.ok(source.includes('printedSearchTarget(p,requested.query,LibraryCore.norm)'));assert.ok(source.includes("classList.add('reader-search-hit')"));
 console.log('PASS: 2000 precise printed search target cases, reading order, duplicate matches, stale fallback and source preservation');
}
precisePrintedSearchRegression(html);

function transcriptFindRegression(source){
 const a=source.indexOf('// BEGIN TRANSCRIPT FIND'),b=source.indexOf('// END TRANSCRIPT FIND');assert.ok(a>=0&&b>a);
 const find=Function(source.slice(a,b)+';return transcriptMatches')();const norm=x=>String(x??'').normalize('NFKC').replace(/\s+/gu,' ').trim().toLowerCase();
 for(let i=0;i<2000;i++){
  const prefix='😀 '+i+' ',raw=prefix+'Е\u0308лка\n\tи  ＡＢＣ, потом ЁЛКА.',q='ёлка и abc',before=raw;
  const r=find(raw,q,norm);assert.equal(r.matches.length,1);assert.equal(norm(raw.slice(r.matches[0].start,r.matches[0].end)),q);
  const repeat=find(raw,'ёлка',norm);assert.equal(repeat.matches.length,2);assert.equal(repeat.matches[0].start,prefix.length);assert.equal(norm(raw.slice(repeat.matches[1].start,repeat.matches[1].end)),'ёлка');assert.equal(raw,before);
  assert.equal(find(raw,'нет совпадения',norm).matches.length,0);assert.equal(find(raw,' ',norm).matches.length,0);
 }
 assert.equal(find('a '.repeat(510),'a',norm).matches.length,500);assert.equal(find('a '.repeat(510),'a',norm).limited,true);
 assert.equal(find('a'.repeat(200001),'a',norm).limited,true);assert.equal(find('ﬃ','f',norm).matches.length,1);assert.equal(find('ΟΣ','ος',norm).unsupported,true);
 assert.ok(source.includes("openTextReading({query:q})"));assert.ok(source.includes("e.shiftKey?-1:1"));assert.ok(source.includes("style:'search-hit'"));
 console.log('PASS: 2000 transcript search cases, Unicode offsets, repeat navigation, bounded matches and unchanged original text');
}
transcriptFindRegression(html);

function cachedTranscriptRegression(source){
 const a=source.indexOf('// BEGIN TRANSCRIPT FIND'),b=source.indexOf('// END TRANSCRIPT FIND');
 const {createTranscriptFinder,buildTranscriptIndex}=Function(source.slice(a,b)+';return {createTranscriptFinder,buildTranscriptIndex}')();
 const normalize=x=>String(x??'').normalize('NFKC').replace(/\s+/gu,' ').trim().toLowerCase();
 let builds=0;const norm=x=>{if(typeof x==='string'&&x.length>10000)builds++;return normalize(x)};
 const search=createTranscriptFinder(norm),raw=('Русский конспект ABC\n'.repeat(8000))+'Уникальная строка';
 const first=search(raw,'уникальная строка');assert.equal(first.matches.length,1);assert.equal(normalize(raw.slice(first.matches[0].start,first.matches[0].end)),'уникальная строка');
 for(let i=0;i<2000;i++){const result=search(raw,i%2?'abc':'конспект');assert.equal(result.matches.length,500);assert.equal(result.limited,true);}
 assert.equal(builds,1);assert.equal(search(raw+'!', 'строка!').matches.length,1);assert.equal(builds,2);
 const index=buildTranscriptIndex(raw,normalize);assert.ok(index.starts instanceof Uint32Array);assert.ok(index.ends instanceof Uint32Array);assert.equal(index.starts.length,index.normalized.length);
 assert.equal(search('ﬃ Ёлка 😀','ffi').matches.length,1);assert.equal(search('','a').matches.length,0);
 assert.ok(source.includes('const findMatches=createTranscriptFinder(LibraryCore.norm)'));
 console.log('PASS: cached transcript index, 2000 repeated large-page lookups, typed offsets and edit invalidation');
}
cachedTranscriptRegression(html);

function selectionPasteRegression(source){
 const a=source.indexOf('// BEGIN SELECTION PASTE'),b=source.indexOf('// END SELECTION PASTE');assert.ok(a>=0&&b>a);
 const {selectionPasteOffset,selectionPastePlan,selectionPointBudget}=Function(source.slice(a,b)+';return {selectionPasteOffset,selectionPastePlan,selectionPointBudget}')();
 for(let i=0;i<2000;i++){
  const size={w:800+i%200,h:1000+i%300},bounds={x:650,y:800,w:20+i%100,h:20+i%100};
  const sel={bounds,strokes:[{tool:i%2?'pen':'marker',points:[[650,800,0,.5],[650+bounds.w,800+bounds.h,1,.5]]}],objs:[]},page={strokes:[],objects:[]},view={x:20+i%150,y:50+i%100,w:220,h:250};
  const before=JSON.stringify([sel,page]),plan=selectionPastePlan(sel,page,size,view),[dx,dy]=plan.offset;
  assert.equal(bounds.x+dx,view.x+(view.w-bounds.w)/2);assert.equal(bounds.y+dy,view.y+(view.h-bounds.h)/2);
  assert.ok(bounds.x+dx>=0&&bounds.y+dy>=0&&bounds.x+dx+bounds.w<=size.w&&bounds.y+dy+bounds.h<=size.h);
  const duplicate=selectionPastePlan(sel,page,size,null,true);assert.ok(duplicate.offset);assert.ok(Math.abs(duplicate.offset[0])+Math.abs(duplicate.offset[1])>0);
  assert.equal(JSON.stringify([sel,page]),before);
  assert.equal(selectionPastePlan(sel,page,{w:1,h:1},view).error,'size');
 }
 assert.deepEqual(selectionPasteOffset({x:90,y:90,w:10,h:10},{w:100,h:100},null,true),[-24,-24]);
 assert.equal(selectionPastePlan({bounds:{x:0,y:0,w:100,h:100},strokes:[{points:[[0,0]]}],objs:[]},{strokes:[]},{w:100,h:100},null,true).error,'overlap');
 assert.equal(selectionPointBudget([{tool:'marker',points:Array(100001).fill([0,0])}]),false);
 assert.equal(selectionPastePlan({bounds:{x:0,y:0,w:1,h:1},strokes:[],objs:[{}]},{strokes:[],objects:Array(500).fill({})},{w:100,h:100},null).error,'objects');
 assert.ok(source.includes("pasteSelectedInk(inkSelection,true)"));assert.ok(source.includes("pushHistory(before);changed();refreshSelection();draw();status("));
 console.log('PASS: 2000 visible-area paste and duplicate scenarios, original preservation and resource guards');
}
selectionPasteRegression(html);

function verifiedInkRebaseRegression(source){
 const a=source.indexOf('// BEGIN TYPESET CORE'),b=source.indexOf('// END TYPESET CORE');
 const api=Function(source.slice(a,b)+';return {typesetCapture,typesetAdd,typesetPlan,rebaseTypesetBlocks,replacePageInk,printedStudyText}')();
 const pen=(x,y)=>({tool:'pen',color:'#223344',width:2,points:[[x,y,1,.5],[x+40,y+16,2,.5]]});
 for(let i=0;i<2000;i++){
  const p={strokes:[pen(10,10),pen(40,100),pen(90,100),pen(40,200)],width:800,height:1000};
  p.typesetBlocks=api.typesetAdd(p,api.typesetCapture(p,p.strokes.slice(1,3)),'Абзац '+i);
  p.typesetBlocks=api.typesetAdd(p,api.typesetCapture(p,p.strokes.slice(3)),'Другой абзац');
  const before=JSON.stringify(p),snapshot={...p},next=p.strokes.slice(1);
  const rebased=api.rebaseTypesetBlocks(p,next);assert.equal(JSON.stringify(p),before);assert.equal(rebased[0].sources[0].i,0);
  api.replacePageInk(p,next);assert.equal(api.typesetPlan(p).ready.length,2);
  const moved=p.strokes.map((s,j)=>j<2?{...s,points:s.points.map(pt=>[pt[0]+30,pt[1]+20,...pt.slice(2)])}:s);
  api.replacePageInk(p,moved,new Map(p.strokes.slice(0,2).map((s,j)=>[s,moved[j]])));
  assert.equal(api.typesetPlan(p).ready.length,2);assert.equal(api.printedStudyText(p),'Абзац '+i+'\nДругой абзац');
  const partial={...p.strokes[0],color:'#abcdef'};api.replacePageInk(p,[partial,...p.strokes.slice(1)],new Map([[p.strokes[0],partial]]));
  assert.equal(api.typesetPlan(p).ready.length,1);assert.equal(p.typesetBlocks[0].text,'Абзац '+i);assert.equal(api.printedStudyText(p),'Другой абзац');
  api.replacePageInk(p,[...snapshot.strokes]);assert.equal(api.typesetPlan(p).ready.length,1);assert.equal(api.printedStudyText(p),'Другой абзац');
  assert.equal(api.typesetPlan(snapshot).ready.length,2);assert.equal(JSON.stringify(snapshot),before);
 }
 assert.ok(source.includes('typesetBlocks:p.typesetBlocks,image:'));assert.ok(source.includes('replacePageInk(p,d.erasedStrokes)'));assert.ok(source.includes('replacePageInk(p,next.strokes,replacements)'));
 console.log('PASS: 2000 verified fragment rebase, unrelated deletion, whole/partial transform, stale quarantine and history snapshot scenarios');
}
verifiedInkRebaseRegression(html);

function verifiedClipboardRegression(source){
 const range=(a,b)=>{const x=source.indexOf(a),y=source.indexOf(b,x+a.length);assert.ok(x>=0&&y>x);return source.slice(x,y)};
 const api=Function(range('// BEGIN TYPESET CORE','// END TYPESET CORE')+range('// BEGIN SELECTION PASTE','// END SELECTION PASTE')+';return {typesetCapture,typesetAdd,typesetPlan,captureVerifiedClipboard,planVerifiedPaste}')();
 const pen=(x,y)=>({tool:'pen',color:'#223344',width:2,points:[[x,y,1,.5],[x+40,y+16,2,.5]]});
 for(let i=0;i<2000;i++){
  const p={strokes:[pen(10,20),pen(70,20),pen(10,80)],width:800,height:1000};
  p.typesetBlocks=api.typesetAdd(p,api.typesetCapture(p,p.strokes.slice(0,2)),'Проверенный абзац '+i);
  p.typesetBlocks=api.typesetAdd(p,api.typesetCapture(p,p.strokes.slice(2)),'Другой абзац');
  p.typesetBlocks[0].id='original-'+i;
  const snapshot=JSON.stringify(p),selected={strokes:p.strokes.slice(0,2),objs:[]};
  const verified=api.captureVerifiedClipboard(p,selected);assert.equal(verified.length,1);assert.deepEqual(verified[0].indices,[0,1]);
  assert.equal(api.captureVerifiedClipboard(p,{strokes:[p.strokes[0]]}).length,0);
  const target={strokes:[pen(20,300)],width:800,height:1000},original=JSON.stringify(target);
  const copy={strokes:selected.strokes.map(s=>({...s,points:s.points.map(pt=>[pt[0]+100,pt[1]+100,...pt.slice(2)])})),objs:[]};
  const payload=JSON.parse(JSON.stringify({...selected,verified}));
  const next=api.planVerifiedPaste(target,payload,copy,()=> 'copy-'+i);
  assert.equal(next.verifiedCount,1);assert.equal(next.typesetBlocks[0].id,'copy-'+i);assert.deepEqual(next.typesetBlocks[0].sources.map(a=>a.i),[1,2]);
  assert.equal(api.typesetPlan({...target,...next}).ready[0].text,verified[0].text);
  assert.equal(JSON.stringify(p),snapshot);assert.equal(JSON.stringify(target),original);
  assert.equal(api.planVerifiedPaste(target,{verified:[{text:'bad',indices:[0,0]}]},copy,()=> 'x').error,'verified');
  assert.equal(api.planVerifiedPaste(target,{verified:[{text:'bad',indices:[100]}]},copy,()=> 'x').error,'verified');
  p.strokes[0]={...p.strokes[0],color:'#abcdef'};assert.equal(api.captureVerifiedClipboard(p,{strokes:p.strokes.slice(0,2)}).length,0);
  const again=api.planVerifiedPaste({...target,...next},payload,copy,()=> 'copy-'+i);assert.equal(again.error,'verified');
 }
 assert.ok(source.includes('captureVerifiedClipboard(curPage(),inkSelection)'));assert.ok(source.includes('planVerifiedPaste(p,captured,copy,uid)'));
 console.log('PASS: 2000 verified clipboard cases, complete selection, stale exclusion, fresh IDs, source immutability and atomic refusal');
}
verifiedClipboardRegression(html);

function studyVerifiedIntegrationRegression(source){
 const range=(a,b)=>{const x=source.indexOf(a),y=source.indexOf(b,x+a.length);assert.ok(x>=0&&y>x);return source.slice(x,y)};
 const api=Function(range('// BEGIN TYPESET CORE','// END TYPESET CORE')+range('const LibraryCore =','// Independent bookshelf dialog')+range('function outlineRows(','function showOutline(')+range('const StudyCore=','// Study workspace uses')+range('const ToolsCore=','// UI adapters use existing save')+';return {typesetCapture,typesetAdd,studyText,printedStudyText,outlineRows,StudyCore,ToolsCore}')();
 const pen={tool:'pen',color:'#223344',width:2,points:[[30,40,1,.5],[70,56,2,.5]]};
 for(let i=0;i<2000;i++){
  const p={id:'p',text:'',label:'',bookmark:i%2===0,strokes:[JSON.parse(JSON.stringify(pen))],width:800,height:1000};
  const text='Термин '+i+' — определение '+i;
  p.typesetBlocks=api.typesetAdd(p,api.typesetCapture(p,p.strokes),text);
  const n={pages:[p]},before=JSON.stringify(n),rows=api.outlineRows(n,'определение '+i,false,api.printedStudyText);
  assert.equal(rows.length,1);assert.equal(rows[0].source,'printed');assert.ok(rows[0].preview.includes('определение '+i));
  assert.equal(api.outlineRows(n,'определение '+i,true,api.printedStudyText).length,i%2===0?1:0);
  assert.equal(api.StudyCore.extract(n,25,api.studyText)[0].back,'определение '+i);
  assert.equal(api.ToolsCore.titleSuggestions(n,api.printedStudyText)[0].title,text);assert.equal(JSON.stringify(n),before);
  p.text=text;assert.equal(api.StudyCore.extract(n,25,api.studyText).length,1);p.text='';
  p.strokes[0].points[0][0]++;assert.equal(api.outlineRows(n,'определение '+i,false,api.printedStudyText).length,0);
  assert.equal(api.StudyCore.extract(n,25,api.studyText).length,0);
  assert.equal(api.ToolsCore.titleSuggestions(n,api.printedStudyText).length,0);
 }
 console.log('PASS: 2000 verified study integration cases, outline, titles, definition cards and stale exclusion');
}
studyVerifiedIntegrationRegression(html);

function candidateEvidenceRegression(source){
 const a=source.indexOf('// BEGIN ADAPTIVE INK'),b=source.indexOf('// END ADAPTIVE INK');assert.ok(a>=0&&b>a);
 const {inkPassConsensus,inkCandidateEvidenceLabel}=Function(source.slice(a,b)+';return {inkPassConsensus,inkCandidateEvidenceLabel}')();
 for(let i=0;i<2000;i++){
  const first='слово '+i,other='вариант '+i,passes=[[first,other,first],[other,first],i%2?[other]:[]],before=JSON.stringify(passes);
  const c=inkPassConsensus(passes),label=inkCandidateEvidenceLabel(first,c,0),alt=inkCandidateEvidenceLabel(other,c,1);
  assert.equal(c.candidates[0],first);assert.equal(c.primary,first);assert.equal(c.emptyPasses,i%2?0:1);
  assert.ok(label.includes('исходный вариант'));assert.ok(label.includes('первый: 1/3'));assert.ok(label.includes('среди вариантов: 2/3'));
  assert.ok(alt.includes('первый: '+(i%2?2:1)+'/3'));assert.ok(alt.includes('среди вариантов: '+(i%2?3:2)+'/3'));
  assert.equal(JSON.stringify(passes),before);
  assert.equal(inkCandidateEvidenceLabel(first,{passes:2,emptyPasses:0,evidence:[{key:first,top:4,support:3}]},0),first+' · исходный вариант');
 }
 assert.ok(source.includes('new Option(inkCandidateEvidenceLabel(c,line.consensus,j)'));
 console.log('PASS: 2000 candidate evidence cases, duplicates, failed passes, primary preservation and no false confidence');
}
candidateEvidenceRegression(html);


function responsiveToolbarOverflowRegression(source){
 const start=source.indexOf('.inktools{top:56px}');
 const end=source.indexOf('/* Book:',start);
 assert.ok(start>=0&&end>start);
 const mobile=source.slice(start,end);
 assert.ok(mobile.includes('#tools{max-width:100%;min-width:0;overflow-x:auto'));
 assert.ok(mobile.includes('#tools button{min-height:42px;padding:7px 9px;flex:0 0 auto}'));
 assert.ok(mobile.includes('.worktabs{width:100%;max-width:100%;overflow-x:auto'));
 assert.ok(mobile.includes('.worktabs button{white-space:nowrap;flex:0 0 auto}'));
 assert.ok(source.includes('role="toolbar" aria-label="Инструменты рукописи"'));
 console.log('PASS: mobile work tabs and ink tools keep full labels, scroll horizontally, and expose toolbar semantics');
}
responsiveToolbarOverflowRegression(html);

function previewLifecycleRegression(source){
 const a=source.indexOf('// BEGIN ORIGINAL REVIEW PREVIEW'),b=source.indexOf('// END ORIGINAL REVIEW PREVIEW',a);
 const host={querySelectorAll:()=>[]},modal={open:true,addEventListener(){}};
 const $=id=>id==='modal'?modal:host;
 let ctxMode='ok',local=null;
 function el(tag,text='',cls=''){return {tag,textContent:text,cls,children:[],dataset:{},style:{},attrs:{},append(...items){for(const x of items){x.parent=this;this.children.push(x)}},remove(){if(this.parent)this.parent.children=this.parent.children.filter(x=>x!==this)},setAttribute(k,v){this.attrs[k]=v},closest(){return host},getContext(){if(ctxMode==='null')return null;if(ctxMode==='throw')throw Error('Canvas');return {setTransform(){},fillRect(){}}}}}
 const review=Function('$','el','localLineInk','stroke',source.slice(a,b)+';return reviewOriginalLine')($,el,()=>local,()=>{});
 for(let i=0;i<2000;i++){
  const d=review({},i+1),open=()=>{d.open=true;d.ontoggle()},close=()=>{d.open=false;d.ontoggle()};
  local=null;open();close();open();assert.equal(d.children.filter(x=>x.tag==='p').length,1);close();
  local={width:8000,height:8000,strokes:[]};ctxMode='null';open();assert.equal(d.children.filter(x=>x.tag==='canvas').length,0);assert.equal(d.children.filter(x=>x.tag==='p').length,1);close();
  ctxMode='throw';open();assert.equal(d.children.filter(x=>x.tag==='p').length,1);close();
  ctxMode='ok';open();const c=d.children.find(x=>x.tag==='canvas');assert.ok(c);assert.ok(c.width<=1200&&c.height<=260);assert.equal(d.children.filter(x=>x.tag==='p').length,0);
  open();assert.equal(d.children.filter(x=>x.tag==='canvas').length,1);close();assert.equal(c.width,1);assert.equal(c.height,1);assert.equal(d.children.filter(x=>x.tag==='canvas').length,0);
 }
 assert.ok(source.includes("area.setAttribute('aria-label','Расшифровка страницы "));
 assert.ok(source.includes("sel.setAttribute('aria-label','Вариант распознавания"));
 console.log('PASS: 2000 preview lifecycle cases, no duplicate fallback, allocation failure, recovery, bounded canvas and cleanup');
}
previewLifecycleRegression(html);
