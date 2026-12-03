const fs=require('node:fs');
const path=require('node:path');
const html=fs.readFileSync(path.join(__dirname,'../app/src/main/assets/index.html'),'utf8');
const outline=Function(html.slice(html.indexOf('function outlineWindow('),html.indexOf('function showOutline('))+';return outlineWindow')();
function run(source,outline){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const state={notes:[]};let n={id:'n',folderId:'f',pages:Array.from({length:10000},(_,i)=>({id:'p'+i,text:'Страница '+i}))};state.notes=Array.from({length:1000},(_,i)=>({id:'n'+i,folderId:'f',title:'Лекция '+i,pages:[{}]}));state.notes[450]=n;
 const nodes=new Map();
 function el(tag,txt='',cls=''){return {tag,textContent:txt,cls,children:[],append(...x){this.children.push(...x)},replaceChildren(...x){this.children=x},setAttribute(){}}}
 function $(id){if(!nodes.has(id))nodes.set(id,el('div'));return nodes.get(id)}
 function btn(t,fn){return {...el('button',t),onclick:fn}}
 const api=Function('state','n','$','el','btn','outlineWindow',`let pi=500,drawing=null,undo=[{id:'u'}],redo=[{id:'r'}],changes=0,renders=0,remembered=0;
 const current=()=>n,curPage=()=>n.pages[pi],changed=()=>changes++,render=()=>{renders++;renderTimeline()},rememberPosition=()=>remembered++,goto=i=>{pi=i;undo=[];redo=[];render();rememberPosition()},orderedNotes=a=>a,lectureDate=()=>'',attachments=()=>[],selectNote=()=>{},setView=()=>{};
 `+source+';return {movePage,renderTimeline,inspect:()=>({pi,undo,redo,changes,renders,remembered}),setDrawing:v=>drawing=v}')(state,n,$,el,btn,outline);
 const active=n.pages[500];api.movePage(500,501);check(n.pages[501]===active&&api.inspect().pi===501,'Active page identity lost');check(api.inspect().undo.length===1&&api.inspect().redo.length===1,'History lost on reorder');
 const first=api.inspect();api.movePage(501,501);api.movePage(-1,4);api.movePage(1.5,4);api.movePage(1,10000);api.setDrawing({});api.movePage(1,2);api.setDrawing(null);check(api.inspect().changes===first.changes,'Invalid reorder modified data');
 for(let i=0;i<1000;i++){const a=i%2?501:500,b=i%2?500:501;api.movePage(a,b)}
 check(n.pages[api.inspect().pi]===active&&new Set(n.pages).size===10000,'Reorder lost or duplicated page');
 const list=$('timelineList'),pages=$('pageOrder');check(list.children.filter(x=>x.cls==='timelineitem').length===100&&pages.children.filter(x=>x.cls==='timelineitem').length===100,'Too many DOM rows');
 check(pages.children[0].children[1].textContent==='501–600 из 10000','Wrong page window');pages.children[0].children[2].onclick();check(pages.children[0].children[1].textContent==='601–700 из 10000','Next window failed');
 pages.children[0].children[0].onclick();check(pages.children[0].children[1].textContent==='501–600 из 10000','Previous window failed');
 const last=pages.children.at(-1),down=last.children[2];down.onclick();check(pages.children[0].children[1].textContent==='601–700 из 10000','Reorder across boundary failed');
 check(api.inspect().undo.length===1&&api.inspect().redo.length===1,'History lost after stress');
 return {pages:10000,lectures:1000,reorders:1002,maxRows:200};
}
console.log('Timeline regression passed',run(html.slice(html.indexOf('function movePage('),html.indexOf('// Binary attachments')),outline));
