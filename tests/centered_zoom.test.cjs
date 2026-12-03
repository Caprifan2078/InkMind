const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(html){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const slice=(a,b)=>{const i=html.indexOf(a);return i<0?'':html.slice(i,html.indexOf(b,i+a.length))};
 const code=slice('function anchoredScroll(','// Keep one-finger writing')+slice('function zoomPlan(','function zoomAtCenter(');
 const fn=Function(code+';return typeof zoomPlan==="function"?zoomPlan:()=>null')();
 const v={left:300,top:400,width:320,height:640};
 const p=fn(1,1.25,v);check(p&&p.z===1.25&&p.left===415&&p.top===580,'Incorrect viewport anchor');
 const roundtrip=fn(p.z,1,{...v,left:p.left,top:p.top});check(roundtrip.left===300&&roundtrip.top===400,'Round-trip drift');
 let count=0;for(let i=0;i<2400;i++){
 const current=.1+(i%97)*.1,w=320+(i%5)*90,h=400+(i%7)*60,requested=current*(i%2?1.25:.8);
 const v={left:1200+i,top:1800+i,width:w,height:h},p=fn(current,requested,v);
 check(p&&p.z>=.1&&p.z<=10&&p.left>=0&&p.top>=0,'Invalid zoom plan');
 check(Math.abs((p.left+w/2)/p.z-(v.left+w/2)/current)<1e-8,'Horizontal logical point drift');
 check(Math.abs((p.top+h/2)/p.z-(v.top+h/2)/current)<1e-8,'Vertical logical point drift');count++;
 }
 check(!fn(0,2,v)&&!fn(1,NaN,v)&&!fn(1,2,{...v,width:0}),'Invalid input accepted');
 check(html.includes('zoomAtCenter(zoom*1.25)')&&html.includes('zoomAtCenter(zoom/1.25)'),'Buttons disconnected');
 check(html.includes('omitted.hidden=omitted.disabled')&&html.includes('omitted.disabled=true;omitted.hidden=true'),'Review omission visibility disconnected');
 return {anchorCases:count,otherChecks:6};
}
console.log('Centered zoom regression passed',run(html));
