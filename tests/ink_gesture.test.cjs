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
 return {cases:10};
}
console.log('Gesture regression passed',run(html.slice(html.indexOf('function anchoredScroll('),html.indexOf('if(canvas.addEventListener)',html.indexOf('function anchoredScroll(')))));
