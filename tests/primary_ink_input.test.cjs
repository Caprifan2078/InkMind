const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(html){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const slice=(a,b)=>{const i=html.indexOf(a);return i<0?'':html.slice(i,html.indexOf(b,i+a.length))};
 const code=slice('function localLineInk(','// BEGIN ADAPTIVE INK')+slice('function primaryInkInput(','function nextRecognition(');
 const api=Function(code+';return {primary:typeof primaryInkInput==="function"?primaryInkInput:l=>l,input:typeof recognitionInput==="function"?recognitionInput:l=>l}')();
 const strokes=[{tool:'pen',points:[[100,240,1000,.4],[140,260,1020,.6]]},{tool:'pen',points:[[120,232,1030,.5]]}],line={width:800,height:50,strokes};
 const original=JSON.stringify(line);
 for(const mode of ['lines','careful','columns']){
 const v=api.primary(line,mode);check(v.width===44&&v.height===50,'Incorrect writing area '+mode);
 check(v.strokes[0].points[0].join(',')==='2,10,1000,0.4','Coordinates or timestamps changed incorrectly');
 }
 check(api.primary(line,'page').strokes===strokes,'Whole-page behavior changed');
 const variant={strokes:[],width:20,height:30};check(api.input({...line,retryWithoutContext:true,variant},'lines')===variant,'Alternate pass ignored');
 check(JSON.stringify(line)===original,'Manuscript mutated');
 let count=0;for(let i=0;i<2000;i++){
 const x=i%301*10,y=i%389*10,shifted={...line,strokes:strokes.map(s=>({...s,points:s.points.map(p=>[p[0]+x,p[1]+y,...p.slice(2)])}))};
 const a=api.primary(line,'lines'),b=api.primary(shifted,'lines');check(JSON.stringify(a)===JSON.stringify(b),'Position-dependent recognition input');count++;
 }
 const wide={width:3200,height:20,strokes:[{points:[[100,100,0],[1200,300,1]]}]};const result=api.primary(wide,'lines');
 check(result.height>=200&&result.width>=1100,'Ink outside declared area');
 check(html.includes('const input=recognitionInput(line,batch.mode);window.InkNative.recognizeV2'),'Bridge not connected');
 return {translatedLines:count,cases:12};
}
console.log('Primary recognition input regression passed',run(html));
