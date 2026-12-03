const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(html){
 const a=html.indexOf('function insertDictation('),b=html.indexOf('// BEGIN AUDIO MODULES',a);
 const notes=[],p={text:'Привет мир'},q={text:'другая'},n={pages:[p,q]};notes.push(n);
 const controls=new Map(),area={value:p.text,selectionStart:7,setSelectionRange(){}};controls.set('transcript',area);
 let active=p,saves=0,marks=0;
 const get=id=>{if(!controls.has(id))controls.set(id,{setAttribute(){},classList:{toggle(){}}});return controls.get(id)};
 const src=html.slice(a,b);
 const api=Function('$','window','document','state','curPage','markNoteChanged','save','counts',src+';return {commitVoice,voiceAnchor}')(get,{}, {activeElement:null,body:{classList:{contains:v=>v==='view-text'}}},{notes},()=>active,()=>marks++,()=>saves++,()=>{});
 const check=(v,m)=>{if(!v)throw Error(m)};
 const anchor=api.voiceAnchor(p);check(anchor.start===7,'Cursor lost after toolbar focus');
 const t={n,p,anchor};check(api.commitVoice(t,'дорогой')&&p.text==='Привет дорогой мир','Insertion failed');
 active=q;check(api.commitVoice(t,'мой')&&p.text==='Привет дорогой мой мир'&&q.text==='другая','Wrong page modified');
 p.text='Ручная правка';check(api.commitVoice(t,'новая')&&p.text==='Ручная правка новая','Concurrent edits lost');
 n.pages=[q];check(!api.commitVoice(t,'лишнее')&&saves===3&&marks===3,'Deleted target accepted');
 return {cases:5};
}
console.log('Dictation target regression passed',run(html));
