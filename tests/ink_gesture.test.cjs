const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(source){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const create=Function(source+';return createInkGesture')();
 let z=1,ink=null,hand=false,penOnly=false,replay=false,cancels=0,draws=0;
 const box={scrollLeft:100,scrollTop:100,getBoundingClientRect:()=>({left:0,top:0})},canvas={setPointerCapture(){}};
 const g=create({canvas,box,getZoom:()=>z,setZoom:v=>z=v,hand:()=>hand,penOnly:()=>penOnly,activeInk:()=>ink,cancelInk:()=>{ink=null;cancels++},redraw:()=>draws++,replay:()=>replay});
 const e=(id,x,y,type='touch')=>({pointerId:id,clientX:x,clientY:y,pointerType:type,button:0,preventDefault(){},stopImmediatePropagation(){this.stopped=true}});
 let a=e(1,100,100);g.down(a);check(!a.stopped,'Single finger writing blocked');ink={pointerType:'touch'};
 let b=e(2,200,100);g.down(b);check(b.stopped&&cancels===1&&draws===1,'Pinch did not cancel preview');
 let move=e(2,300,100);g.move(move);check(move.stopped&&z===2&&box.scrollLeft===300&&box.scrollTop===300,'Pinch anchor incorrect');
 let u=e(2,300,100);g.up(u);check(u.stopped,'Pinch end leaked');
 let remain=e(1,110,110);g.move(remain);check(remain.stopped&&box.scrollLeft===290,'Remaining finger not panning');g.up(e(1,110,110));
 a=e(3,10,10);g.down(a);check(!a.stopped,'Writing not restored');g.up(a);
 ink={pointerType:'pen'};a=e(4,10,10);g.down(a);check(a.stopped&&cancels===1,'Palm interrupted pen');g.up(a);ink=null;
 penOnly=true;a=e(5,10,10);g.down(a);check(a.stopped,'Pen-only touch cannot pan');g.up(a);penOnly=false;
 hand=true;a=e(6,10,10,'mouse');g.down(a);check(a.stopped,'Hand mouse not working');g.clear();hand=false;
 replay=true;a=e(7,10,10);g.down(a);check(!a.stopped,'Audio replay blocked');g.up(a);replay=false;
 // A resting touch before the stylus must not steal pen input.
 penOnly=true;g.clear();box.scrollLeft=100;g.down(e(8,10,10));
 let pen=e(9,20,20,'pen');g.down(pen);check(!pen.stopped,'Resting palm blocked pen-only stylus');
 let palmMove=e(8,30,30);g.move(palmMove);check(!palmMove.stopped&&box.scrollLeft===100,'Old palm continued navigation');
 ink={pointerType:'pen'};let palm=e(10,40,40);g.down(palm);check(palm.stopped,'Second palm interrupted active pen');ink=null;
 g.up(e(8,30,30));g.up(pen);g.clear();
 g.down(e(11,10,10));g.down(e(12,50,10));pen=e(13,20,20,'pen');g.down(pen);check(pen.stopped,'Intentional two-finger pinch was interrupted');
 g.clear();hand=true;g.down(e(14,10,10));pen=e(15,20,20,'pen');g.down(pen);check(pen.stopped,'Explicit hand mode was interrupted');
 g.clear();hand=false;penOnly=false;
 return {cases:15};
}
console.log('Gesture regression passed',run(html.slice(html.indexOf('function anchoredScroll('),html.indexOf('if(canvas.addEventListener)',html.indexOf('function anchoredScroll(')))));

function interruptionCases(html){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const start=html.indexOf('function anchoredScroll('),end=html.indexOf('\nfunction colName',start),src=html.slice(start,end);
 let cases=0;
 for(const initial of [null,{id:1,pointerType:'pen'},{id:2,pointerType:'touch'},{id:3,erasedStrokes:[]}]){
  let cancels=0,draws=0,blur;
  const canvas={parentElement:{addEventListener(){}},addEventListener(){}};
  const window={addEventListener(k,f){if(k==='blur')blur=f}};
  const run=Function('canvas','window','scheduleDetail','zoom','setZoom','panning','$','initial','cancel','redraw','replayMode',
   'let drawing=initial;const cancelActiveInk=()=>{drawing=null;cancel()},draw=redraw;'+src+';return ()=>drawing');
  const get=run(canvas,window,()=>{},1,()=>{},false,()=>({checked:false}),initial,()=>cancels++,()=>draws++,false);
  check(typeof blur==='function','Missing focus handler');blur();blur();
  check(get()===null,'Interrupted drawing remains active');
  check(cancels===Number(!!initial)&&draws===Number(!!initial),'Repeated blur or idle redraw');cases++;
 }
 return {cases};
}
console.log('Focus interruption regression passed',interruptionCases(html));
